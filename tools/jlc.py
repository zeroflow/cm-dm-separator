#!/usr/bin/env python3
"""JLCPCB BOM and CPL from the KiCad position file and the LCSC fields of the schematic.

Usage: python3 tools/jlc.py fab/pos.csv fab/
Writes fab/jlc-bom.csv and fab/jlc-cpl.csv. Check the rotations of the bottom-side parts in JLC's preview:
JLC's footprint origins sometimes differ from KiCad's.
"""

from __future__ import annotations

import csv
import re
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCH = ROOT / "kicad" / "cm-dm-separator.kicad_sch"


def schematic_parts() -> dict[str, dict[str, str]]:
    parts = {}
    for blk in re.split(r"\n  \(symbol \(lib_id ", SCH.read_text())[1:]:
        props = dict(re.findall(r'\(property "([^"]+)" "([^"]*)"', blk))
        if props.get("Reference", "#").startswith("#"):
            continue
        parts[props["Reference"]] = props
    return parts


def main(pos_csv: str, out_dir: str) -> int:
    parts = schematic_parts()
    out = Path(out_dir)
    rows = list(csv.DictReader(open(pos_csv, newline="")))
    with open(out / "jlc-cpl.csv", "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["Designator", "Mid X", "Mid Y", "Layer", "Rotation"])
        for r in rows:
            w.writerow([r["Ref"], f'{float(r["PosX"]):.3f}mm', f'{float(r["PosY"]):.3f}mm',
                        "Top" if r["Side"] == "top" else "Bottom", f'{float(r["Rot"]) % 360:.0f}'])
    groups: dict[tuple[str, str], list[str]] = defaultdict(list)
    for r in rows:
        p = parts[r["Ref"]]
        groups[(p.get("LCSC", ""), p["Footprint"].split(":")[-1])].append(r["Ref"])
    with open(out / "jlc-bom.csv", "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["Comment", "Designator", "Footprint", "LCSC Part #"])
        for (lcsc, fp), refs in sorted(groups.items(), key=lambda kv: sorted(kv[1])[0]):
            values = {parts[r]["Value"] for r in refs}
            comment = values.pop() if len(values) == 1 else fp  # the jacks carry their function as value
            w.writerow([comment, ",".join(sorted(refs)), fp, lcsc])
    print(f"{out / 'jlc-bom.csv'}, {out / 'jlc-cpl.csv'}: {len(rows)} parts")
    return 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:3]))
