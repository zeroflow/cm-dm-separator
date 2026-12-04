#!/usr/bin/env python3
"""Simulate the separator and evaluate NanoVNA measurements of a built one.

    python tools/analysis.py simulate [--out docs/img]          # model plots (matching, layout asymmetry)
    python tools/analysis.py simulate --write-s2p DIR [--asym-pf 1]  # synthetic measurement files
    python tools/analysis.py evaluate DIR [--out DIR]            # DIR holds in1_cm.s2p in2_cm.s2p in1_dm.s2p in2_dm.s2p

Measurement files (Touchstone, `# HZ S RI R 50`): port 1 of the VNA at IN+ resp. IN-, port 2 at CM resp. DM,
every other jack terminated in 50 ohm.

Model: nodal analysis of the ADT1-6T+ as three coupled windings (primary, two secondary halves). Magnetizing
inductance and leakage come from the datasheet band limits (30 kHz, 125 MHz). An optional capacitance from IN-
to ground models a layout asymmetry.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

Z0 = 50.0
LP, K = 300e-6, 0.9998  # primary inductance, coupling (from the 30 kHz / 125 MHz band limits)
F = np.geomspace(0.1e6, 100e6, 301)
FILES = ("in1_cm", "in2_cm", "in1_dm", "in2_dm")
INK, INK2, GRID, SURFACE = "#1f1f1f", "#5c5c5c", "#e4e4e4", "#fcfcfb"
BLUE, ORANGE, GREY = "#2a78d6", "#eb6834", "#8a8984"
META = {"Software": None}


def s_matrix(f: float, matched: bool = True, c_asym: float = 0.0) -> np.ndarray:
    """4-port S-matrix, ports: 0 IN1, 1 IN2, 2 CM, 3 DM (all referenced to 50 ohm)."""
    w = 2 * np.pi * f
    lh = LP / 4
    L = np.array([[lh, K * lh, K * np.sqrt(lh * LP)],
                  [K * lh, lh, K * np.sqrt(lh * LP)],
                  [K * np.sqrt(lh * LP), K * np.sqrt(lh * LP), LP]])
    # nodes: 0 IN1, 1 IN2, 2 CT (= CM jack), 3 primary, 4 DM jack
    n, ports = 5, (0, 1, 2, 4)
    S = np.zeros((4, 4), complex)
    for k in range(4):
        G = np.zeros((n, n), complex)
        I = np.zeros(n, complex)

        def r(a, b, z):
            y = 1 / z
            G[a, a] += y
            if b is not None:
                G[b, b] += y
                G[a, b] -= y
                G[b, a] -= y

        for j, node in enumerate(ports):
            r(node, None, Z0)
            if j == k:
                I[node] += 2.0 / Z0  # EMF 2 V behind 50 ohm: incident wave 1 V
        if matched:
            r(2, None, 100.0)
            r(2, None, 100.0)
            r(3, 4, 49.9)
        else:
            r(3, 4, 1e-3)
        if c_asym:
            r(1, None, 1 / (1j * w * c_asym))
        A = np.zeros((n + 3, n + 3), complex)
        b = np.zeros(n + 3, complex)
        A[:n, :n], b[:n] = G, I
        for m, (p, q) in enumerate(((0, 2), (2, 1), (3, None))):  # winding branches
            A[p, n + m] += 1
            A[n + m, p] += 1
            if q is not None:
                A[q, n + m] -= 1
                A[n + m, q] -= 1
            A[n + m, n:] -= 1j * w * L[m]
        v = np.linalg.solve(A, b)[:n]
        for j, node in enumerate(ports):
            S[j, k] = v[node] - (1.0 if j == k else 0.0)
    return S


def figures(s_cm1, s_cm2, s_dm1, s_dm2):
    """CM/DM gain (vs. the definitions (U1+-U2)/2) and separation, from the four transfer functions."""
    g_cm, g_dm = s_cm1 + s_cm2, s_dm1 - s_dm2
    return {"cm_gain": g_cm, "dm_gain": g_dm,
            "dm_into_cm": np.abs(s_cm1 - s_cm2) / np.abs(g_cm),  # DM leaking into the CM jack
            "cm_into_dm": np.abs(s_dm1 + s_dm2) / np.abs(g_dm)}  # CM leaking into the DM jack


def db(x):
    return 20 * np.log10(np.maximum(np.abs(x), 1e-15))


def style(ax, ylabel):
    ax.set_facecolor(SURFACE)
    ax.grid(True, color=GRID, lw=0.8)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color(INK2)
    ax.tick_params(colors=INK2, labelsize=9)
    ax.set_xscale("log")
    ticks = [0.1, 0.15, 0.3, 1, 3, 10, 30, 100]
    ax.set_xticks(ticks)
    ax.set_xticklabels([f"{t:g}" for t in ticks])
    ax.set_xlim(0.1, 100)
    ax.set_ylabel(ylabel, color=INK2)
    ax.axvspan(0.15, 30, color=GREY, alpha=0.08, lw=0)


def simulate(out: Path) -> list[Path]:
    out.mkdir(parents=True, exist_ok=True)
    fm = F / 1e6
    zin = {}
    for matched in (False, True):
        cm, dm = [], []
        for f in F:
            S = s_matrix(f, matched)
            # mode input impedance at IN1 when both inputs are driven in phase / antiphase
            gcm = S[0, 0] + S[0, 1]
            gdm = S[0, 0] - S[0, 1]
            cm.append(Z0 * (1 + gcm) / (1 - gcm))
            dm.append(Z0 * (1 + gdm) / (1 - gdm))
        zin[matched] = (np.abs(cm), np.abs(dm))
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(11, 4.2), dpi=110, facecolor=SURFACE)
    style(a1, "|Z| seen by each LISN output [Ω]")
    for matched, ls in ((False, "--"), (True, "-")):
        name = "with R1, R2/R3" if matched else "plain transformer"
        a1.plot(fm, zin[matched][0], color=BLUE, ls=ls, lw=2, label=f"CM, {name}")
        a1.plot(fm, zin[matched][1], color=ORANGE, ls=ls, lw=2, label=f"DM, {name}")
    a1.axhline(50, color=INK2, lw=1, ls=":")
    a1.set_yscale("log")
    a1.set_yticks([20, 25, 50, 100, 200])
    a1.set_yticklabels(["20", "25", "50", "100", "200"])
    a1.set_ylim(18, 220)
    a1.set_xlabel("Frequency [MHz]", color=INK2)
    a1.set_title("Matching: plain transformer vs. two resistors", color=INK, fontsize=10.5, loc="left")
    a1.legend(fontsize=8, frameon=False, labelcolor=INK, loc="upper left")

    style(a2, "Separation [dB]")
    for c, color in ((0.5e-12, BLUE), (2e-12, ORANGE)):
        sep = []
        for f in F:
            S = s_matrix(f, True, c)
            sep.append(figures(S[2, 0], S[2, 1], S[3, 0], S[3, 1])["dm_into_cm"])
        a2.plot(fm, db(np.array(sep)), color=color, lw=2, label=f"{c * 1e12:g} pF more on IN− than on IN+")
    a2.axhline(-35, color=INK2, lw=1, ls="--")
    a2.annotate("limit from our LISN (+/− lines 0.3 dB apart)", (0.11, -35), xytext=(0, 4),
                textcoords="offset points", fontsize=8, color=INK2)
    a2.set_ylim(-90, -10)
    a2.set_xlabel("Frequency [MHz]", color=INK2)
    a2.set_title("Why the layout must be symmetric: DM leaking into CM", color=INK, fontsize=10.5, loc="left")
    a2.legend(fontsize=8, frameon=False, labelcolor=INK, loc="lower right")
    fig.tight_layout()
    path = out / "simulation.png"
    fig.savefig(path, facecolor=SURFACE, metadata=META)
    plt.close(fig)
    return [path]


def write_s2p(path: Path, f, s11, s21, s12, s22):
    lines = ["! synthetic, tools/analysis.py simulate --write-s2p", "# HZ S RI R 50"]
    for row in zip(f, s11, s21, s12, s22):
        fr, *v = row
        lines.append(f"{fr:.0f} " + " ".join(f"{x.real:.8f} {x.imag:.8f}" for x in v))
    path.write_text("\n".join(lines) + "\n")


def synth(out: Path, c_asym: float) -> None:
    out.mkdir(parents=True, exist_ok=True)
    f = np.geomspace(0.1e6, 30e6, 201)
    Ss = [s_matrix(x, True, c_asym) for x in f]
    for name, (i, o) in zip(FILES, ((0, 2), (1, 2), (0, 3), (1, 3))):
        g = lambda a, b: np.array([S[a, b] for S in Ss])  # noqa: E731
        write_s2p(out / f"{name}.s2p", f, g(i, i), g(o, i), g(i, o), g(o, o))


def read_s2p(path: Path):
    unit, rows = 1.0, []
    for raw in path.read_text().splitlines():
        line = raw.split("!", 1)[0].strip()
        if not line:
            continue
        if line.startswith("#"):
            opts = line[1:].upper().split()
            if "RI" not in opts or "S" not in opts:
                raise SystemExit(f"{path.name}: need S parameters in RI format")
            unit = {"HZ": 1, "KHZ": 1e3, "MHZ": 1e6, "GHZ": 1e9}[next(o for o in opts if o.endswith("HZ"))]
            continue
        rows.append([float(x) for x in line.split()])
    a = np.array(rows)
    return a[:, 0] * unit, a[:, 1] + 1j * a[:, 2], a[:, 3] + 1j * a[:, 4]


def evaluate(src: Path, out: Path) -> list[Path]:
    data = {n: read_s2p(src / f"{n}.s2p") for n in FILES}
    f = data["in1_cm"][0]
    for n, (fn, _, _) in data.items():
        if len(fn) != len(f) or np.max(np.abs(fn - f)) > 1:
            raise SystemExit(f"{n}.s2p: frequency points differ from in1_cm.s2p")
    r = figures(data["in1_cm"][2], data["in2_cm"][2], data["in1_dm"][2], data["in2_dm"][2])
    fm = f / 1e6
    out.mkdir(parents=True, exist_ok=True)
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(11, 4.2), dpi=110, facecolor=SURFACE)
    style(a1, "Gain vs. (U1±U2)/2 [dB]")
    a1.plot(fm, db(r["cm_gain"]), color=BLUE, lw=2, label="CM jack")
    a1.plot(fm, db(r["dm_gain"]), color=ORANGE, lw=2, label="DM jack")
    a1.set_ylim(-3, 3)
    a1.set_xlim(fm[0], fm[-1])
    a1.set_xlabel("Frequency [MHz]", color=INK2)
    a1.set_title("Gain (add −gain in dB to get U_CM, U_DM)", color=INK, fontsize=10.5, loc="left")
    a1.legend(fontsize=8, frameon=False, labelcolor=INK)
    style(a2, "Separation [dB]")
    a2.plot(fm, db(r["dm_into_cm"]), color=BLUE, lw=2, label="DM leaking into the CM jack")
    a2.plot(fm, db(r["cm_into_dm"]), color=ORANGE, lw=2, label="CM leaking into the DM jack")
    a2.set_xlim(fm[0], fm[-1])
    a2.set_ylim(-80, 0)
    a2.set_xlabel("Frequency [MHz]", color=INK2)
    a2.set_title("Separation", color=INK, fontsize=10.5, loc="left")
    a2.legend(fontsize=8, frameon=False, labelcolor=INK)
    fig.tight_layout()
    path = out / "measurement.png"
    fig.savefig(path, facecolor=SURFACE, metadata=META)
    plt.close(fig)
    band = (fm >= 0.15) & (fm <= 30)
    print(f"150 kHz - 30 MHz: CM gain {db(r['cm_gain'][band]).min():+.2f} ... {db(r['cm_gain'][band]).max():+.2f} dB, "
          f"DM gain {db(r['dm_gain'][band]).min():+.2f} ... {db(r['dm_gain'][band]).max():+.2f} dB, "
          f"separation worst {max(db(r['dm_into_cm'][band]).max(), db(r['cm_into_dm'][band]).max()):.1f} dB")
    return [path]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("simulate")
    s.add_argument("--out", type=Path, default=Path("docs/img"))
    s.add_argument("--write-s2p", type=Path)
    s.add_argument("--asym-pf", type=float, default=1.0)
    e = sub.add_parser("evaluate")
    e.add_argument("dir", type=Path)
    e.add_argument("--out", type=Path)
    a = ap.parse_args()
    if a.cmd == "simulate":
        if a.write_s2p:
            synth(a.write_s2p, a.asym_pf * 1e-12)
            print(f"{a.write_s2p}: {', '.join(n + '.s2p' for n in FILES)}")
        else:
            print(*simulate(a.out))
    else:
        print(*evaluate(a.dir, a.out or a.dir))
    return 0


if __name__ == "__main__":
    sys.exit(main())
