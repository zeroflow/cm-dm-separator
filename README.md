# CM/DM separator for a dual LISN

A passive common-mode / differential-mode separator ("LISN mate") for conducted-emission pre-compliance work.
Connect it to both RF outputs of a dual LISN. It gives

- **CM = (U₁ + U₂)/2** on one SMA jack,
- **DM = (U₁ − U₂)/2** on the other,

and each LISN output sees **50 Ω for both modes**. Plain transformer separators load the LISN with 25 Ω and 100 Ω instead.
CM or DM is the first question when conducted emissions are too high:

- **DM** is fixed with input capacitors and a filter at the converter.
- **CM** is fixed with layout, parasitic capacitance to ground and a common-mode choke.

![top](docs/img/iso.png)

| Outside (jacks) | Inside (parts, case contact ring) |
|---|---|
| ![top](docs/img/top.png) | ![bottom](docs/img/bottom.png) |

The board is made for the [bvernoux/EMC_5uH_LISN](https://github.com/bvernoux/EMC_5uH_LISN) dual 5 µH LISN, and works behind any
dual LISN with 50 Ω outputs that are DC-blocked and limited.

## How it works

- **T1 (ADT1-6T+):** one Mini-Circuits 1:1 transformer with a centre-tapped secondary. Specified 150 kHz – 30 MHz,
  usable to about 50 MHz (see [Limits](DESIGN.md#limits)).
  - The centre tap carries the CM.
  - The primary carries the DM.
- **Matching:** R2 ∥ R3 (50 Ω) on the centre tap and R1 (49.9 Ω) in series with the DM jack make every input see 50 Ω.
  Each jack then reads exactly the definitions above, with no correction.
- **Plain variant:** R1 = 0 Ω and R2/R3 not fitted give the plain transformer, for comparison. J4 then reads U₁ − U₂.

[Schematic (PDF)](docs/cm-dm-separator-schematic.pdf) · [design notes](DESIGN.md)

- **Case:** the 4-layer PCB **replaces the lid of a Hammond 1590LB** die-cast box, the same concept as the LISN.
  - Parts sit inside.
  - The SMA jacks point outward.
  - An exposed copper ring on the inside face contacts the case rim.

## Use

1. Connect J1 (`IN+`) and J2 (`IN−`) to the two RF outputs of the LISN with **two identical SMA cables**: same type, same length.
2. Connect the analyzer to `CM` or `DM`, and **terminate the other jack with 50 Ω**.
3. Read the level as usual. With the LISN's voltage division factor k added, it is the CM resp. DM voltage at the DUT.

**No DC on any jack, max 0.5 W RF per input.** Use only behind a LISN with DC-blocked RF outputs.
The CM and DM jacks are not 50 Ω sources (16.7 Ω and about 150 Ω); the readings assume a 50 Ω analyzer input, so an
attenuator at the analyzer helps.

## Order

| | |
|---|---|
| PCB | [`fab/cm-dm-separator-gerber.zip`](fab/cm-dm-separator-gerber.zip), 4 layers, 1.6 mm, **JLC04161H-7628** stackup, **ENIG**, impedance control optional (50 Ω on L4 ref. L3, 0.355 mm) |
| Assembly | [`fab/jlc-bom.csv`](fab/jlc-bom.csv), [`fab/jlc-cpl.csv`](fab/jlc-cpl.csv). SMD parts on the **bottom** (inside), SMA jacks (THT) on the top |
| Case | Hammond 1590LB (or 1590LBBK), 4 × #6 flat washer under the lid screws |

**Assembly options:**

- **JLC assembles everything:** JLC places the SMD parts on the bottom side and solders the four THT jacks from the top
  (Standard PCBA with through-hole assembly).
- **JLC assembles only the SMD parts, you solder the jacks:** untick J1–J4 in the BOM.
  - The jack ground pins sit in four solid copper planes, without thermal reliefs, on purpose.
  - Use a big tip and ≥ 70 W, and preheat the board to about 100 °C (hot plate or hot air).
- **Assemble fewer boards than you order:** JLC makes at least 5 PCBs but can assemble only some of them (PCBA
  quantity, e.g. 2). T1 is by far the most expensive part: 2 instead of 5 saves 3 × T1 (about €30 of the €51
  components); the spare PCBs stay bare.

Check the bottom-side rotations in JLC's preview before ordering. T1 has a +90° offset in `tools/jlc.py`
(`ROT_OFFSET`): JLC's footprint for C3304884 is turned against KiCad's. With it, T1 sits correctly in the JLCPCB
placement preview (checked 2026-12-05); the 3D render did not load.

Quotes of 2026-12-05 for information, not ordered (5 PCBs, ENIG, black solder mask, SMD only, jacks unticked). They
were made with the earlier 0603 basic resistors; the 1206 0.75 W Vishay parts are extended parts, which adds a feeder
loading fee for each of the two:

| | 5 of 5 assembled | 2 of 5 assembled |
|---|---|---|
| PCB | €30.92 | €30.92 |
| Assembly | €87.37 | €56.74 |
| of which components (T1 about $11 each) | €51.07 | €20.47 |
| of which setup fee + stencil | €31.38 | €31.38 |
| **Total** | **€118.28** | **€87.66** |

| Ref | Part | LCSC |
|---|---|---|
| T1 | Mini-Circuits ADT1-6T+ | C3304884 |
| R1 | Vishay CRCW120649R9FKEAHP, 49.9 Ω 1 % 0.75 W 1206 | C4014562 |
| R2, R3 | Vishay CRCW1206100RFKEAHP, 100 Ω 1 % 0.75 W 1206 | C844642 |
| J1–J4 | Würth 60312002114503 SMA jack vertical | C6823889 |

## Verification with a NanoVNA

Measure four transfer functions. In each, VNA port 1 is at an input and port 2 at an output, with every other jack terminated in 50 Ω:

| File | Port 1 | Port 2 |
|---|---|---|
| `in1_cm.s2p` | IN+ | CM |
| `in2_cm.s2p` | IN− | CM |
| `in1_dm.s2p` | IN+ | DM |
| `in2_dm.s2p` | IN− | DM |

```bash
pip install -r requirements.txt
python tools/analysis.py evaluate path/to/measurements    # -> measurement.png, gain and worst-case separation
```

- **Gain:** S_CM,1 + S_CM,2 for CM and S_DM,1 − S_DM,2 for DM, ideally 0 dB.
- **Separation:**
  - DM leaking into the CM jack: |S_CM,1 − S_CM,2| / |S_CM,1 + S_CM,2|
  - CM leaking into the DM jack: |S_DM,1 + S_DM,2| / |S_DM,1 − S_DM,2|

To try the evaluation without hardware: `python tools/analysis.py simulate --write-s2p /tmp/synth && python tools/analysis.py evaluate /tmp/synth`.

## Rebuild

Everything is generated: schematic, PCB, routing, zones, simplified 3D models and fab data. Edit the scripts, not the KiCad files.

```bash
python3 tools/generate.py    # KiCad 9 Python (pcbnew): kicad/*.kicad_sch, *.kicad_pcb, models/
tools/fab.sh                 # ERC + DRC (with schematic parity) must pass, then Gerbers, drill, BOM/CPL, PDF, renders
python tools/analysis.py simulate && python -m pytest
```

## Licence and credits

MIT, see [LICENSE](LICENSE). The CM/DM separation with a centre-tapped transformer is textbook (Paul & Hardin, 1988).
[compuphase/LISN-mate](https://github.com/compuphase/LISN-mate) showed that a single ADT1-6T is enough for a useful
separator; this design adds the matching, the shielded case and the symmetric layout, and shares no files with it.
