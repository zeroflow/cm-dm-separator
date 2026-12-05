#!/usr/bin/env python3
"""Generate schematic, PCB, simplified 3D models and fab data of the CM/DM separator.

Run with the Python that ships KiCad's `pcbnew` module (KiCad 9):

    python3 tools/generate.py            # writes kicad/, models/, fab/ (via tools/fab.sh)

Everything that defines the design lives in this file: parts, nets, placement, routing. The KiCad files
are build outputs; edit this script, not the files, and re-run it.
"""

from __future__ import annotations

import math
import re
import sys
import uuid
from pathlib import Path

import pcbnew

ROOT = Path(__file__).resolve().parent.parent
KICAD = ROOT / "kicad"
MODELS = ROOT / "models"
NAME = "cm-dm-separator"
VERSION = "v1.0"
SYMLIB = Path("/usr/share/kicad/symbols")
FPLIB = Path("/usr/share/kicad/footprints")
NS = uuid.UUID("6f1d3c2e-8a4b-4f0e-9c1a-5e2b7d9f0a11")


def uid(*key: object) -> str:
    """Deterministic UUID, so regenerating gives the same files."""
    return str(uuid.uuid5(NS, "/".join(map(str, key))))


# --------------------------------------------------------------------------------------------- parts
# ref: (lib symbol, value, footprint, LCSC, description)
PARTS = {
    "T1": ("Transformer:ADT1-6T", "ADT1-6T+", "RF_Mini-Circuits:Mini-Circuits_CD637_H5.23mm", "C3304884",
           "RF transformer 1:1, centre-tapped secondary, 30 kHz-125 MHz"),
    # 1206 0.75 W: at 0.5 W per input, pure DM puts 0.5 W into R1, pure CM 0.25 W into R2 and R3 each
    "R1": ("Device:R", "49.9", "Resistor_SMD:R_1206_3216Metric", "C4014562",
           "DM series matching, 1 % 0.75 W (0 R: plain)"),
    "R2": ("Device:R", "100", "Resistor_SMD:R_1206_3216Metric", "C844642", "CM shunt matching, 1 % 0.75 W (DNP: plain)"),
    "R3": ("Device:R", "100", "Resistor_SMD:R_1206_3216Metric", "C844642", "CM shunt matching, 1 % 0.75 W (DNP: plain)"),
    "J1": ("Connector:Conn_Coaxial", "IN+", "Connector_Coaxial:SMA_Wurth_60312002114503_Vertical", "C6823889",
           "SMA jack vertical, from LISN line +"),
    "J2": ("Connector:Conn_Coaxial", "IN-", "Connector_Coaxial:SMA_Wurth_60312002114503_Vertical", "C6823889",
           "SMA jack vertical, from LISN line -"),
    "J3": ("Connector:Conn_Coaxial", "CM", "Connector_Coaxial:SMA_Wurth_60312002114503_Vertical", "C6823889",
           "SMA jack vertical, CM = (U1+U2)/2"),
    "J4": ("Connector:Conn_Coaxial", "DM", "Connector_Coaxial:SMA_Wurth_60312002114503_Vertical", "C6823889",
           "SMA jack vertical, DM = (U1-U2)/2"),
}
# (ref, pad) -> net
PINS = {
    ("J1", "1"): "IN1", ("J2", "1"): "IN2", ("J3", "1"): "CM", ("J4", "1"): "DM",
    ("J1", "2"): "GND", ("J2", "2"): "GND", ("J3", "2"): "GND", ("J4", "2"): "GND",
    ("T1", "6"): "IN1", ("T1", "4"): "IN2", ("T1", "5"): "CM",
    ("T1", "1"): "DM_T", ("T1", "3"): "GND",
    ("R1", "1"): "DM_T", ("R1", "2"): "DM",
    ("R2", "1"): "CM", ("R2", "2"): "GND",
    ("R3", "1"): "CM", ("R3", "2"): "GND",
}

# ------------------------------------------------------------------------------------- schematic
# ref: (x, y, rotation, mirror_y); the transformer is turned by 180 deg so the secondary faces the inputs
SCH_POS = {
    "J1": (101.6, 68.58, 0, True), "J3": (101.6, 88.9, 0, True), "J2": (101.6, 109.22, 0, True),
    "T1": (152.4, 88.9, 180, False), "R2": (121.92, 96.52, 0, False), "R3": (129.54, 96.52, 0, False),
    "R1": (172.72, 83.82, 90, False), "J4": (196.85, 83.82, 0, False),
}


def sexpr_block(text: str, start: int) -> str:
    depth = 0
    for i in range(start, len(text)):
        if text[i] == "(":
            depth += 1
        elif text[i] == ")":
            depth -= 1
            if depth == 0:
                return text[start:i + 1]
    raise ValueError("unbalanced")


def lib_symbol(lib_id: str) -> tuple[str, dict[str, tuple[float, float, float]]]:
    lib, name = lib_id.split(":")
    text = (SYMLIB / f"{lib}.kicad_sym").read_text()
    blk = sexpr_block(text, text.index(f'(symbol "{name}"\n'))
    if "(extends" in blk:
        raise SystemExit(f"{lib_id}: derived symbols not supported")
    pins = {}
    for m in re.finditer(r'\(pin \w+ \w+\s*\(at ([-\d.]+) ([-\d.]+) ([-\d.]+)\).*?\(number "([^"]+)"', blk, re.S):
        pins[m.group(4)] = (float(m.group(1)), float(m.group(2)), float(m.group(3)))
    return blk.replace(f'(symbol "{name}"', f'(symbol "{lib_id}"', 1), pins


def to_sheet(sx, sy, rot, mirror, px, py):
    x, y = (-px if mirror else px), -py  # symbol y is up, sheet y is down
    a = math.radians(rot)
    return (round(sx + x * math.cos(a) + y * math.sin(a), 2), round(sy - x * math.sin(a) + y * math.cos(a), 2))


class Sheet:
    def __init__(self, root):
        self.root, self.items, self.n = root, [], 0

    def _id(self, *k):
        self.n += 1
        return uid("sch", self.n, *k)

    def wire(self, *pts):
        for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
            self.items.append(f'  (wire (pts (xy {x1} {y1}) (xy {x2} {y2})) (stroke (width 0) (type default)) (uuid "{self._id()}"))')

    def junction(self, x, y):
        self.items.append(f'  (junction (at {x} {y}) (diameter 0) (color 0 0 0 0) (uuid "{self._id()}"))')

    def label(self, net, x, y, angle=0, just="left"):
        self.items.append(f'  (label "{net}" (at {x} {y} {angle}) (effects (font (size 1.27 1.27)) (justify {just} bottom)) (uuid "{self._id()}"))')

    def text(self, txt, x, y, size=1.27):
        txt = txt.replace("\n", "\\n")
        self.items.append(f'  (text "{txt}" (exclude_from_sim no) (at {x} {y} 0) (effects (font (size {size} {size})) (justify left top))'
                          f' (uuid "{self._id()}"))')

    def symbol(self, lib_id, ref, value, x, y, rot=0, mirror=False, fields=None, props_at=None, pins=("1",)):
        su = uid("sym", ref)
        power = ref.startswith("#")
        out = [f'  (symbol (lib_id "{lib_id}") (at {x} {y} {rot}){" (mirror y)" if mirror else ""} (unit 1)'
               f' (exclude_from_sim no) (in_bom {"no" if power else "yes"}) (on_board {"no" if power else "yes"}) (dnp no) (uuid "{su}")']
        (rx, ry, rj), (vx, vy, vj) = props_at or ((x, y - 6.35, "center"), (x, y + 6.35, "center"))
        props = [("Reference", ref, rx, ry, rj, power), ("Value", value, vx, vy, vj, lib_id == "power:PWR_FLAG")]
        props += [(k, v, x, y, "center", True) for k, v in (fields or {}).items()]
        for k, v, px, py, pj, hide in props:
            j = "" if pj == "center" else f" (justify {pj})"
            out.append(f'    (property "{k}" "{v}" (at {px} {py} {rot if rot in (90, 270) else 0}) (effects (font (size 1.27 1.27)){j}{" (hide yes)" if hide else ""}))')
        out += [f'    (pin "{p}" (uuid "{uid("pin", ref, p)}"))' for p in pins]
        out.append(f'    (instances (project "{NAME}" (path "/{self.root}" (reference "{ref}") (unit 1)))))')
        self.items.append("\n".join(out))
        return su


def write_schematic() -> dict[str, str]:
    root = uid("sheet")
    libs, pins_of = {}, {}
    for lib_id in sorted({p[0] for p in PARTS.values()} | {"power:GND", "power:PWR_FLAG"}):
        libs[lib_id], pins_of[lib_id] = lib_symbol(lib_id)
    sh = Sheet(root)
    sym_uuid = {}

    def pin(ref, num):
        x, y, rot, mir = SCH_POS[ref]
        px, py, _ = pins_of[PARTS[ref][0]][num]
        return to_sheet(x, y, rot, mir, px, py)

    for ref, (lib_id, value, fp, lcsc, desc) in PARTS.items():
        x, y, rot, mir = SCH_POS[ref]
        if lib_id == "Device:R" and rot == 0:
            at = ((x + 2.54, y - 1.27, "left"), (x + 2.54, y + 1.27, "left"))
        elif lib_id == "Device:R":
            at = ((x, y - 3.81, "center"), (x, y + 3.81, "center"))
        elif lib_id == "Transformer:ADT1-6T":
            at = ((x, y - 10.16, "center"), (x, y + 10.16, "center"))
        else:
            at = ((x, y - 5.08, "center"), ((x - 7.62 if mir else x + 7.62), y + 3.81, "center"))
        sym_uuid[ref] = sh.symbol(lib_id, ref, value, x, y, rot, mir,
                                  {"Footprint": fp, "Datasheet": "", "Description": desc, "LCSC": lcsc}, at,
                                  tuple(pins_of[lib_id]))
    gnd_n = 0

    def gnd(x, y, stub=2.54):
        nonlocal gnd_n
        gnd_n += 1
        sh.wire((x, y), (x, y + stub))
        sh.symbol("power:GND", f"#PWR0{gnd_n:02d}", "GND", x, y + stub,
                  props_at=((x, y + stub + 6.35, "center"), (x, y + stub + 3.81, "center")), fields={"Footprint": "", "Datasheet": ""})

    # inputs to the secondary (mirror images), CM from the centre tap
    t6, t5, t4, t1, t3 = (pin("T1", n) for n in ("6", "5", "4", "1", "3"))
    xk = t6[0] - 7.62
    sh.wire(pin("J1", "1"), (xk, pin("J1", "1")[1]), (xk, t6[1]), t6)
    sh.wire(pin("J2", "1"), (xk, pin("J2", "1")[1]), (xk, t4[1]), t4)
    # wires are split at the T-junctions: KiCad joins wire ends, not a wire end to the middle of a wire
    sh.wire(pin("J3", "1"), (pin("R2", "1")[0], t5[1]), (pin("R3", "1")[0], t5[1]), t5)
    for r in ("R2", "R3"):
        top = pin(r, "1")
        sh.wire(top, (top[0], t5[1]))
        sh.junction(top[0], t5[1])
        gnd(*pin(r, "2"))
    for j in ("J1", "J2", "J3", "J4"):
        gnd(*pin(j, "2"))
    # primary: pin 1 -> R1 -> DM, pin 3 -> GND (+ PWR_FLAG)
    sh.wire(t1, pin("R1", "1"))
    sh.wire(pin("R1", "2"), pin("J4", "1"))
    corner = (t3[0] + 5.08, t3[1])
    sh.wire(t3, corner)
    gnd(*corner)
    sh.symbol("power:PWR_FLAG", "#FLG01", "PWR_FLAG", corner[0], corner[1],
              props_at=((corner[0], corner[1] - 5.08, "center"), (corner[0], corner[1] - 3.81, "center")),
              fields={"Footprint": "", "Datasheet": ""})
    sh.junction(*corner)
    # net names (match the PCB: /IN1 ...)
    sh.label("IN1", pin("J1", "1")[0] + 2.54, pin("J1", "1")[1])
    sh.label("IN2", pin("J2", "1")[0] + 2.54, pin("J2", "1")[1])
    sh.label("CM", pin("J3", "1")[0] + 2.54, pin("J3", "1")[1])
    sh.label("DM_T", t1[0] + 2.54, t1[1])
    sh.label("DM", pin("R1", "2")[0] + 2.54, pin("R1", "2")[1])
    sh.text("From the dual LISN (both RF outputs, DC-blocked):\nJ1 = line +, J2 = line -", 76.2, 55.88)
    sh.text("To the analyzer. Terminate the unused output with 50 Ohm.", 172.72, 99.06)
    sh.text("Matching: every input sees 50 Ohm for CM and DM.\n"
            "R2 || R3 = 50 Ohm in parallel with the analyzer -> 25 Ohm at the centre tap -> J3 reads (U1+U2)/2.\n"
            "R1 + analyzer = 100 Ohm on the primary -> J4 reads (U1-U2)/2.\n"
            "Option, plain transformer (LISN-mate style): R1 = 0 Ohm, R2 and R3 not fitted. J4 then reads U1-U2.\n\n"
            "Layout: only J1 -> T1.6 and J2 -> T1.4 must be mirror images. Symmetry sets the CM/DM separation.\n"
            "Max 0.5 W RF per input (T1; R1-R3 are 0.75 W), no DC. Use only behind a LISN with DC-blocked,\n"
            "limited RF outputs. Specified 150 kHz-30 MHz, usable to about 50 MHz.", 76.2, 124.46)
    out = [
        f'(kicad_sch (version 20250114) (generator "{NAME}-generate") (generator_version "9.0")',
        f'  (uuid "{root}") (paper "A4")',
        f'  (title_block (title "CM/DM separator for a dual LISN") (rev "{VERSION}") (company "github.com/zeroflow/{NAME}")',
        '    (comment 1 "Generated by tools/generate.py - edit the script, not this file") (comment 2 "MIT licence"))',
        "  (lib_symbols", *libs.values(), "  )", *sh.items,
        '  (sheet_instances (path "/" (page "1")))', "  (embedded_fonts no)", ")"]
    (KICAD / f"{NAME}.kicad_sch").write_text("\n".join(out) + "\n")
    return sym_uuid


# ------------------------------------------------------------------------------------------- PCB
MM = pcbnew.FromMM
C = (100.0, 100.0)  # board centre
W, H = 50.55, 50.60  # Hammond 1590LB lid
R_CORNER = 2.5  # TODO: check against the Hammond STEP model
HOLE = 20.25  # lid screws at (+-20.25, +-20.25)
RING = 2.5  # exposed copper ring on the inside face (case rim contact)
TRACE = 0.355  # 50 Ohm microstrip on L4 over L3, JLC04161H-7628
POS = {  # ref: (x, y, rot, side); F = outside (jacks), B = inside (SMD)
    "J1": (86.0, 88.0, 0, "F"), "J3": (86.0, 100.0, 0, "F"), "J2": (86.0, 112.0, 0, "F"), "J4": (114.0, 100.0, 0, "F"),
    "T1": (100.0, 100.0, 0, "B"),
    "R1": (107.0, 97.46, 0, "B"),
    "R2": (93.5, 97.66, 90, "B"), "R3": (93.5, 102.34, 270, "B"),  # pad 1 0.47 mm from the CM trace
}


PAD1_NEAR = {"R1": (100.0, 97.46), "R2": (93.5, 100.0), "R3": (93.5, 100.0)}  # pad 1 faces T1 / the CM trace


def pt(x, y):
    return pcbnew.VECTOR2I(MM(x), MM(y))


def add_track(board, net, pts, layer=pcbnew.B_Cu, width=TRACE):
    for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
        t = pcbnew.PCB_TRACK(board)
        t.SetStart(pt(x1, y1))
        t.SetEnd(pt(x2, y2))
        t.SetWidth(MM(width))
        t.SetLayer(layer)
        t.SetNet(net)
        board.Add(t)


def add_via(board, net, x, y):
    v = pcbnew.PCB_VIA(board)
    v.SetPosition(pt(x, y))
    v.SetWidth(pcbnew.F_Cu, MM(0.6))  # KiCad 9: via size per layer, normal stack = all layers
    v.SetDrill(MM(0.3))
    v.SetNet(net)
    board.Add(v)
    return v


def add_shape(board, layer, kind, **kw):
    s = pcbnew.PCB_SHAPE(board)
    s.SetShape(kind)
    s.SetLayer(layer)
    if kind == pcbnew.SHAPE_T_RECT:
        s.SetStart(pt(*kw["a"]))
        s.SetEnd(pt(*kw["b"]))
    elif kind == pcbnew.SHAPE_T_CIRCLE:
        s.SetCenter(pt(*kw["c"]))
        s.SetEnd(pt(kw["c"][0] + kw["r"], kw["c"][1]))
    elif kind == pcbnew.SHAPE_T_SEGMENT:
        s.SetStart(pt(*kw["a"]))
        s.SetEnd(pt(*kw["b"]))
    elif kind == pcbnew.SHAPE_T_ARC:
        s.SetCenter(pt(*kw["c"]))
        s.SetStart(pt(*kw["a"]))
        s.SetArcAngleAndEnd(pcbnew.EDA_ANGLE(kw["angle"], pcbnew.DEGREES_T))
    s.SetFilled(kw.get("fill", False))
    s.SetWidth(MM(kw.get("width", 0.1)))
    board.Add(s)


def add_text(board, text, x, y, layer, size=1.2, bold=False, mirror=False, justify=0):
    t = pcbnew.PCB_TEXT(board)
    t.SetText(text)
    t.SetPosition(pt(x, y))
    t.SetLayer(layer)
    t.SetTextSize(pcbnew.VECTOR2I(MM(size), MM(size)))
    t.SetTextThickness(MM(size * (0.2 if bold else 0.15)))
    t.SetMirrored(mirror)
    t.SetHorizJustify(justify)
    board.Add(t)


def outline(board):
    x0, y0, x1, y1 = C[0] - W / 2, C[1] - H / 2, C[0] + W / 2, C[1] + H / 2
    r = R_CORNER
    lay = pcbnew.Edge_Cuts
    for a, b in (((x0 + r, y0), (x1 - r, y0)), ((x1, y0 + r), (x1, y1 - r)),
                 ((x1 - r, y1), (x0 + r, y1)), ((x0, y1 - r), (x0, y0 + r))):
        add_shape(board, lay, pcbnew.SHAPE_T_SEGMENT, a=a, b=b, width=0.05)
    for cx, cy, sx, sy in ((x0 + r, y0 + r, x0, y0 + r), (x1 - r, y0 + r, x1 - r, y0),
                           (x1 - r, y1 - r, x1, y1 - r), (x0 + r, y1 - r, x0 + r, y1)):
        add_shape(board, lay, pcbnew.SHAPE_T_ARC, c=(cx, cy), a=(sx, sy), angle=90, width=0.05)
    return x0, y0, x1, y1


def add_zone(board, net, layer, box, clearance):
    z = pcbnew.ZONE(board)
    z.SetLayer(layer)
    z.SetNet(net)
    z.SetLocalClearance(MM(clearance))
    z.SetMinThickness(MM(0.25))
    z.SetPadConnection(pcbnew.ZONE_CONNECTION_FULL)
    z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
    x0, y0, x1, y1 = box
    poly = z.Outline()
    poly.NewOutline()
    for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1)):
        poly.Append(MM(x), MM(y))
    z.SetAssignedPriority(0)
    board.Add(z)
    return z


def write_pcb(sym_uuid: dict[str, str]) -> Path:
    board = pcbnew.CreateEmptyBoard()
    board.SetCopperLayerCount(4)
    ds = board.GetDesignSettings()
    ds.SetBoardThickness(MM(1.6))
    ds.m_CopperEdgeClearance = MM(0.3)
    ds.m_TrackMinWidth = MM(0.15)
    ds.m_MinClearance = MM(0.15)
    nets = {}
    for n in sorted(set(PINS.values())):
        nets[n] = pcbnew.NETINFO_ITEM(board, n if n == "GND" else f"/{n}")  # local labels live on sheet "/"
        board.Add(nets[n])

    box = outline(board)
    fps = {}
    for ref, (lib_id, value, fpname, lcsc, desc) in PARTS.items():
        lib, name = fpname.split(":")
        fp = pcbnew.FootprintLoad(str(FPLIB / f"{lib}.pretty"), name)
        fp.SetReference(ref)
        fp.SetValue(value)
        fp.SetPath(pcbnew.KIID_PATH(f"/{sym_uuid[ref]}"))
        fp.SetFPIDAsString(fpname)
        board.Add(fp)
        x, y, rot, side = POS[ref]
        fp.SetPosition(pt(x, y))
        fp.SetOrientationDegrees(rot)
        if side == "B":
            fp.Flip(pt(x, y), pcbnew.FLIP_DIRECTION_LEFT_RIGHT)
        for pad in fp.Pads():
            net = PINS.get((ref, pad.GetNumber()))
            if net:
                pad.SetNet(nets[net])
        own = {"SMA_Wurth": "SMA_vertical_simplified.wrl", "CD637": "Mini-Circuits_CD637_simplified.wrl"}
        names = [m.m_Filename for m in fp.Models()]
        if any(k in n for n in names for k in own):  # the KiCad library has no 3D model for these two
            fp.Models().clear()
            for n in names:
                m = pcbnew.FP_3DMODEL()
                m.m_Filename = next(f"${{KIPRJMOD}}/../models/{v}" for k, v in own.items() if k in n)
                fp.Models().push_back(m)
        fp.Reference().SetVisible(False)
        fp.Value().SetVisible(False)
        fps[ref] = fp
        if ref in PAD1_NEAR:  # resistors: turn by 180 deg if pad 1 does not face its target
            tx, ty = PAD1_NEAR[ref]
            d = {p.GetNumber(): math.hypot(pcbnew.ToMM(p.GetPosition().x) - tx, pcbnew.ToMM(p.GetPosition().y) - ty)
                 for p in fp.Pads()}
            if d["1"] > d["2"]:
                fp.SetOrientationDegrees(fp.GetOrientationDegrees() + 180)

    def pad_xy(ref, num):
        p = next(p for p in fps[ref].Pads() if p.GetNumber() == num).GetPosition()
        return (pcbnew.ToMM(p.x), pcbnew.ToMM(p.y))

    # mounting holes: plated, pads on both faces (washer outside, boss inside)
    for i, (sx, sy) in enumerate(((-1, -1), (1, -1), (1, 1), (-1, 1)), start=1):
        fp = pcbnew.FootprintLoad(str(FPLIB / "MountingHole.pretty"), "MountingHole_3.7mm_Pad")
        fp.SetReference(f"H{i}")
        fp.SetPosition(pt(C[0] + sx * HOLE, C[1] + sy * HOLE))
        fp.SetAttributes(fp.GetAttributes() | pcbnew.FP_EXCLUDE_FROM_BOM | pcbnew.FP_EXCLUDE_FROM_POS_FILES)
        fp.SetBoardOnly(True)
        for pad in fp.Pads():
            pad.SetNet(nets["GND"])
        fp.Reference().SetVisible(False)
        board.Add(fp)
        for layer in (pcbnew.F_Mask, pcbnew.B_Mask):
            add_shape(board, layer, pcbnew.SHAPE_T_CIRCLE, c=(C[0] + sx * HOLE, C[1] + sy * HOLE), r=4.75, fill=True)

    # ---- routing (L4 = B.Cu, inside). IN1/IN2 are exact mirror images about y = 100.
    j1, j2, j3, j4 = (pad_xy(j, "1") for j in ("J1", "J2", "J3", "J4"))
    t6, t5, t4, t3, t1 = (pad_xy("T1", n) for n in ("6", "5", "4", "3", "1"))
    xt = t6[0]
    add_track(board, nets["IN1"], [j1, (xt - 2.5, j1[1]), (xt, j1[1] + 2.5), t6])
    add_track(board, nets["IN2"], [j2, (xt - 2.5, j2[1]), (xt, j2[1] - 2.5), t4])
    add_track(board, nets["CM"], [j3, t5])
    r2a, r2b = pad_xy("R2", "1"), pad_xy("R2", "2")
    r3a, r3b = pad_xy("R3", "1"), pad_xy("R3", "2")
    add_track(board, nets["CM"], [r2a, (r2a[0], t5[1])])
    add_track(board, nets["CM"], [r3a, (r3a[0], t5[1])])
    for (x, y), d in ((r2b, -1), (r3b, 1)):
        add_track(board, nets["GND"], [(x, y), (x, y + d * 1.0)], width=0.5)
        add_via(board, nets["GND"], x, y + d * 1.0)
    r1a, r1b = pad_xy("R1", "1"), pad_xy("R1", "2")
    add_track(board, nets["DM_T"], [t1, r1a])
    add_track(board, nets["DM"], [r1b, (r1b[0] + (j4[1] - r1b[1]), j4[1]), j4])
    add_track(board, nets["GND"], [t3, (t3[0] + 2.0, t3[1])], width=0.8)
    for dx, dy in ((2.0, 0), (2.0, 1.1), (3.1, 0)):
        add_via(board, nets["GND"], t3[0] + dx, t3[1] + dy)

    # ---- exposed copper ring on the inside face, where the PCB sits on the case rim
    x0, y0, x1, y1 = box
    for a, b in (((x0, y0), (x1, y0 + RING)), ((x0, y1 - RING), (x1, y1)),
                 ((x0, y0), (x0 + RING, y1)), ((x1 - RING, y0), (x1, y1))):
        add_shape(board, pcbnew.B_Mask, pcbnew.SHAPE_T_RECT, a=a, b=b, fill=True)

    # ---- ground on all layers, then stitching vias wherever there is room
    [add_zone(board, nets["GND"], layer, box, 0.5 if layer == pcbnew.B_Cu else 0.3)
             for layer in (pcbnew.F_Cu, pcbnew.In1_Cu, pcbnew.In2_Cu, pcbnew.B_Cu)]
    stitch(board, nets["GND"], box)

    # ---- silkscreen. Outside (F) reads normally; inside (B) is mirrored.
    labels = {"J1": "IN+", "J2": "IN-", "J3": "CM", "J4": "DM"}
    for ref, text in labels.items():
        x, y, _, _ = POS[ref]
        dx = -6.2 if x < C[0] else 6.0
        add_text(board, text, x + dx, y, pcbnew.F_SilkS, size=1.3, bold=True)
    add_text(board, "CM/DM SEPARATOR", 107.5, 85.5, pcbnew.F_SilkS, size=1.1, bold=True)
    add_text(board, f"{VERSION}  for dual LISN", 107.5, 87.5, pcbnew.F_SilkS, size=0.8)
    add_text(board, "terminate unused", 113.5, 108.5, pcbnew.F_SilkS, size=0.8)
    add_text(board, "output with 50R", 113.5, 110.0, pcbnew.F_SilkS, size=0.8)
    add_text(board, "NO DC  max 0.5 W", 113.5, 112.5, pcbnew.F_SilkS, size=0.8, bold=True)
    add_text(board, f"github.com/zeroflow/{NAME}", 100.0, 120.3, pcbnew.F_SilkS, size=0.8)
    add_text(board, "CM = (U1+U2)/2   DM = (U1-U2)/2", 100.0, 116.5, pcbnew.B_SilkS, size=0.8, mirror=True)
    add_text(board, f"{NAME} {VERSION}  MIT", 100.0, 118.3, pcbnew.B_SilkS, size=0.8, mirror=True)
    add_text(board, "Option R1=0R, R2/R3 DNP: plain transformer", 100.0, 83.0, pcbnew.B_SilkS, size=0.8, mirror=True)

    path = KICAD / f"{NAME}.kicad_pcb"
    pcbnew.SaveBoard(str(path), board)
    board = pcbnew.LoadBoard(str(path))  # fill on a loaded board (filling the scratch board crashes)
    board.BuildConnectivity()
    pcbnew.ZONE_FILLER(board).Fill(board.Zones())
    pcbnew.SaveBoard(str(path), board)
    return path


def stitch(board, gnd, box, pitch=2.54):
    """Grid of ground vias, skipping anything closer than a safe distance to non-ground copper."""
    x0, y0, x1, y1 = box
    keep = []  # (x, y, radius) of non-GND copper incl. clearance
    for fp in board.GetFootprints():
        for p in fp.Pads():
            pos = p.GetPosition()
            r = pcbnew.ToMM(max(p.GetSize().x, p.GetSize().y)) / 2 * 1.42
            if p.GetNetname() == "GND" and p.GetDrillSize().x == 0:
                keep.append((pcbnew.ToMM(pos.x), pcbnew.ToMM(pos.y), r + 0.3))
            elif p.GetNetname() != "GND":
                keep.append((pcbnew.ToMM(pos.x), pcbnew.ToMM(pos.y), r + 0.9))
            else:
                keep.append((pcbnew.ToMM(pos.x), pcbnew.ToMM(pos.y), r + 0.35))
    segs = []
    for t in board.GetTracks():
        if isinstance(t, pcbnew.PCB_VIA):
            keep.append((pcbnew.ToMM(t.GetPosition().x), pcbnew.ToMM(t.GetPosition().y), 1.0))
            continue
        if t.GetNetname() != "GND":
            segs.append(((pcbnew.ToMM(t.GetStart().x), pcbnew.ToMM(t.GetStart().y)),
                         (pcbnew.ToMM(t.GetEnd().x), pcbnew.ToMM(t.GetEnd().y)), pcbnew.ToMM(t.GetWidth()) / 2 + 1.0))

    def seg_dist(p, a, b):
        ax, ay = a
        bx, by = b
        dx, dy = bx - ax, by - ay
        L = dx * dx + dy * dy
        u = 0 if L == 0 else max(0, min(1, ((p[0] - ax) * dx + (p[1] - ay) * dy) / L))
        return math.hypot(p[0] - ax - u * dx, p[1] - ay - u * dy)

    margin = RING + 0.9
    n = int((x1 - x0 - 2 * margin) // pitch)
    xs = [C[0] + (i - n / 2) * pitch for i in range(n + 1)]
    for x in xs:
        for y in [C[1] + (x - C[0]) * 0 + (j - n / 2) * pitch for j in range(n + 1)]:
            if not (x0 + margin <= x <= x1 - margin and y0 + margin <= y <= y1 - margin):
                continue
            if any(math.hypot(x - kx, y - ky) < kr + 0.3 for kx, ky, kr in keep):
                continue
            if any(seg_dist((x, y), a, b) < r + 0.3 for a, b, r in segs):
                continue
            add_via(board, gnd, round(x, 3), round(y, 3))
    # second ring just inside the exposed edge copper
    m = RING + 0.6
    step = 2.0
    for i in range(int((x1 - x0 - 2 * m) / step) + 1):
        for x, y in ((x0 + m + i * step, y0 + m), (x0 + m + i * step, y1 - m),
                     (x0 + m, y0 + m + i * step), (x1 - m, y0 + m + i * step)):
            if any(math.hypot(x - kx, y - ky) < kr + 0.3 for kx, ky, kr in keep):
                continue
            keep.append((x, y, 0.6))
            add_via(board, gnd, round(x, 3), round(y, 3))


# --------------------------------------------------------------------------------------- 3D models
def _prism(n, r, z0, z1, x=0.0, y=0.0, sx=None, sy=None, phase=0.0):
    """n-gon prism (n=4 with sx/sy: box) as vertex list and faces, KiCad frame (z up), mm."""
    if sx is not None:
        ring = [(x - sx / 2, y - sy / 2), (x + sx / 2, y - sy / 2), (x + sx / 2, y + sy / 2), (x - sx / 2, y + sy / 2)]
    else:
        ring = [(x + r * math.cos(phase + 2 * math.pi * k / n), y + r * math.sin(phase + 2 * math.pi * k / n))
                for k in range(n)]
    m = len(ring)
    verts = [(a, b, z0) for a, b in ring] + [(a, b, z1) for a, b in ring]
    faces = [list(range(m - 1, -1, -1)), list(range(m, 2 * m))]
    faces += [[k, (k + 1) % m, m + (k + 1) % m, m + k] for k in range(m)]
    return verts, faces


def vrml(parts) -> str:
    """parts: (rgb, (verts, faces)); KiCad reads VRML in units of 0.1 inch, so scale mm by 1/2.54."""
    s = 1 / 2.54
    out = ["#VRML V2.0 utf8", "# simplified model, generated by tools/generate.py"]
    for (r, g, b), (verts, faces) in parts:
        pts = ", ".join(f"{x * s:.4f} {y * s:.4f} {z * s:.4f}" for x, y, z in verts)
        idx = ", ".join(" ".join(map(str, f)) + " -1" for f in faces)
        out.append(f"Shape {{ appearance Appearance {{ material Material {{ diffuseColor {r} {g} {b} specularColor 0.4 0.4 0.4"
                   f" shininess 0.5 }} }} geometry IndexedFaceSet {{ creaseAngle 0.5 coord Coordinate {{ point [ {pts} ] }}"
                   f" coordIndex [ {idx} ] }} }}")
    return "\n".join(out) + "\n"


def write_models():
    MODELS.mkdir(exist_ok=True)
    gold, brass, white, black, grey = (0.85, 0.7, 0.25), (0.8, 0.72, 0.42), (0.95, 0.95, 0.92), (0.06, 0.06, 0.06), (0.6, 0.6, 0.6)
    sma = [(gold, _prism(4, 0, 0.0, 1.6, sx=6.35, sy=6.35)),
           (brass, _prism(32, 3.15, 1.6, 9.5)),
           (white, _prism(32, 2.05, 9.5, 9.55)),
           (gold, _prism(12, 0.45, 9.55, 9.6)),
           (gold, _prism(12, 0.5, -3.0, 0.0))]
    sma += [(gold, _prism(4, 0, -3.0, 0.0, x=x, y=y, sx=1.0, sy=1.0)) for x in (-2.54, 2.54) for y in (-2.54, 2.54)]
    (MODELS / "SMA_vertical_simplified.wrl").write_text(vrml(sma))
    cd637 = [(white, _prism(4, 0, 0.25, 5.13, sx=6.91, sy=5.59)), (black, _prism(4, 0, 5.13, 5.23, sx=6.91, sy=5.59))]
    cd637 += [(grey, _prism(4, 0, 0.0, 0.3, x=x, y=y, sx=1.6, sy=0.66)) for x in (-3.2, 3.2) for y in (-2.54, 0, 2.54)]
    (MODELS / "Mini-Circuits_CD637_simplified.wrl").write_text(vrml(cd637))


def write_project():
    (KICAD / f"{NAME}.kicad_pro").write_text(
        '{\n  "meta": {"filename": "%s.kicad_pro", "version": 1},\n  "board": {"design_settings": {"rules": {'
        '"min_copper_edge_clearance": 0.3, "min_track_width": 0.15, "min_clearance": 0.15}}}\n}\n' % NAME)


def main() -> int:
    KICAD.mkdir(exist_ok=True)
    write_project()
    write_models()
    sym = write_schematic()
    path = write_pcb(sym)
    print(path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
