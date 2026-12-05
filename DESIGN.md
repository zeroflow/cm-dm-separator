# Design notes

Why the circuit, the board and the parts look the way they do. To build or order one, see [README.md](README.md).

## Circuit

The design uses one wideband 1:1 transformer with a centre-tapped secondary (Mini-Circuits ADT1-6T+, case CD637; 3 dB band 30 kHz – 125 MHz, 1 dB band
50 kHz – 50 MHz) and three resistors.

| ADT1-6T+ pin (datasheet) | Net |
|---|---|
| 6 (secondary) | IN1 ← LISN line + (J1) |
| 4 (secondary dot) | IN2 ← LISN line − (J2) |
| 5 (secondary centre tap) | CM → J3, with R2 ∥ R3 = 50 Ω to ground |
| 1 (primary) | through R1 = 49.9 Ω → DM (J4) |
| 3 (primary dot) | ground |
| 2 | not used |

The centre tap carries the mean of both inputs, (U₁ + U₂)/2. The primary carries their difference, which is the DM.

### Matching

Every LISN output has to see 50 Ω, for both CM and DM. A plain transformer with a 50 Ω analyzer on both outputs
gives each input **25 Ω for DM and 100 Ω for CM**. This is the well-known weakness of simple separators.

- **R2 ∥ R3 (2 × 100 Ω = 50 Ω, centre tap to ground)** in parallel with the analyzer give 25 Ω at the centre tap.
  J3 then reads U_CM = (U₁ + U₂)/2.
- **R1 (49.9 Ω in series with J4)** plus the analyzer give 100 Ω on the primary. J4 then reads U_DM = (U₁ − U₂)/2.
- The shunt is two 100 Ω resistors, one above and one below the CM trace, so the layout stays mirror-symmetric.
- The resistors sit outside the symmetric part, at the centre tap and on the primary, so they do not degrade the separation.
- **Plain variant** (LISN-mate style): R1 = 0 Ω, R2 and R3 not fitted. The same board can build both variants for comparison.
  The silkscreen formula DM = (U₁ − U₂)/2 does not hold there: J4 reads U₁ − U₂ (+6 dB against the port voltages).

![simulation](docs/img/simulation.png)

`tools/analysis.py simulate` models the transformer as three coupled windings. The magnetizing inductance comes from the 30 kHz
band limit and the leakage from the 125 MHz limit. The windings are ideal and symmetric: no interwinding capacitance,
no loss, no amplitude or phase unbalance. The 300 µH magnetizing inductance is pessimistic (the datasheet return loss at
30–50 kHz implies about 860 µH), so the low-frequency match is better than shown. Results:

- **Left:** matched, both modes see 47–51 Ω from 150 kHz to 30 MHz. Plain: 25 Ω and 100 Ω. The plain variant reads
  both modes about 2.5 dB high against a 50 Ω source EMF. That is equal for CM and DM, so the CM-or-DM verdict still
  works, only the absolute levels are off. A LISN with a DUT is not a 50 Ω source, so the 2.5 dB is only a guide.
- **Right:** an extra 0.5 pF or 2 pF on one input (layout asymmetry) leaks DM into CM at about −58 dB (0.5 pF) and
  −46 dB (2 pF) at 30 MHz. That is far below the ≈ −35 dB set by the LISN itself, whose + and − lines differ by 0.3 dB. In the CISPR band the
  layout is therefore not the limit; symmetry starts to matter towards 100 MHz. It is kept anyway, because it costs nothing.
- **Not in the model: T1's own unbalance.** Datasheet typical amplitude/phase unbalance is 0.01 dB / 0.19° at 10 MHz,
  0.13 dB / 0.89° at 50 MHz and 0.52 dB / 1.93° at 100 MHz. Estimated from that (not measured), the CM/DM separation is
  limited to about −55 dB at 10 MHz, −39 dB at 50 MHz and −29 dB at 100 MHz. Up to 30 MHz the LISN stays the limit;
  above that, T1 is.

### Limits

- **Power:** max 0.5 W RF per input and 30 mA DC (T1 datasheet). At 0.5 W per input, pure DM puts 0.5 W into R1 and
  pure CM 0.25 W into R2 and R3 each; R1–R3 are therefore 1206 parts rated 0.75 W. Use only behind a LISN whose RF
  outputs are DC-blocked and limited.
- **Frequency range:** specified 150 kHz – 30 MHz, usable to about 50 MHz. Above that, T1 loses about 1 dB on DM at
  100 MHz, the input match drops to roughly VSWR 2 and the separation to about −30 dB (see above). The CISPR 25
  bands 76–108 MHz are covered only with these limits.
- **Outputs:** with 50 Ω sources on the inputs, the CM jack has a source impedance of 16.7 Ω (50 Ω ∥ 25 Ω) and DM about
  150 Ω (49.9 Ω + 100 Ω), so both have only about 6 dB return loss. The readings are right into a 50 Ω analyzer input;
  a poorly matched input shifts them. A 6–10 dB attenuator at the analyzer and a short cable help.

Prior art: textbook (Paul & Hardin, 1988). [compuphase/LISN-mate](https://github.com/compuphase/LISN-mate) is a
transformer-only version (CC BY-NC-SA 4.0). This design shares no files with it.

## Mechanics: Hammond 1590LB, PCB as the lid

From the Hammond 1590LB drawing:

| | |
|---|---|
| Lid | 50.55 × 50.60 mm. Corner radius 2.5 mm assumed: **check against the Hammond STEP model** |
| Lid screws | 4 × 6-32 UNC, centres at (±20.25, ±20.25) mm, holes Ø 3.9 mm (PCB: 3.7 mm plated) |
| Box opening | 46.70 × 46.70 mm, rim ≈ 1.9 mm, screw bosses in the corners |
| Inside height | 27 mm |

- **Inside face (B):** components, traces, exposed copper ring 2.5 mm wide for the case rim, copper pads around the holes
  for the bosses.
- **Outside face (F):** ground plane, jacks, labels, exposed copper around the holes for a #6 washer. A washer goes under each
  countersunk lid screw, as learned on the LISN.
- **Surface finish:** ENIG, for a durable flat contact on the rim.

## Board

- **Stackup:** 4 layers, JLC04161H-7628, 1.6 mm, 1 oz outer copper.
  - L1 (outside): ground.
  - L2: ground.
  - L3: ground, the reference for L4.
  - L4 (inside): traces and ground pour.
- **50 Ω microstrip on L4 over L3:** prepreg 0.2104 mm, εr 4.4, w = 0.355 mm (Hammerstad; check with the JLC impedance calculator).
- **Why 4 layers:** at 30 MHz the traces are λ/200 long, so 50 Ω itself is not critical. 4 layers give a ground plane 0.2 mm under narrow traces.
- **Copper:** 2 oz is not needed.
- **Routing:**
  - IN1 and IN2 are exact mirror images about the axis through T1 pin 5, 19.5 mm each.
  - CM leaves on the axis.
  - DM leaves on the opposite side.
  - No output trace runs next to an input trace.
- **Ground:** all four layers are poured.
  - The SMA ground pins connect fully, without thermal reliefs (good HF ground, but hard to hand-solder).
  - Stitching vias on a 2.54 mm grid, plus a ring just inside the exposed edge copper.

## Parts (JLCPCB/LCSC, checked 2026-12-04; resistors 2026-12-05)

| Ref | Part | LCSC | JLC type | Stock |
|---|---|---|---|---|
| T1 | Mini-Circuits ADT1-6T+ | C3304884 | extended | 349 |
| R1 | Vishay CRCW120649R9FKEAHP, 49.9 Ω 1 % 0.75 W 1206 | C4014562 | extended | about 1.6 k |
| R2, R3 | Vishay CRCW1206100RFKEAHP, 100 Ω 1 % 0.75 W 1206 | C844642 | extended | not checked |
| (R1, plain variant) | UNI-ROYAL 1206W4F0000T5E, 0 Ω 1206 | C17888 | basic | not checked |
| J1–J4 | Würth 60312002114503, SMA jack vertical THT | C6823889 | extended | 185 |
| (J alt.) | BAT WIRELESS BWSMA-KE-Z001 | C496549 | extended | 113 k; datasheet: vertical, 0.9 mm posts on 5.08 mm, holes 1.4 mm (footprint 1.5/1.7 mm) |
| — | Hammond 1590LB or 1590LBBK, 4 × #6 washer | — | — | not at LCSC |

## Open points

- Check the corner radius and hole positions against the Hammond STEP model, ideally before the first order.
- 3D models of SMA and T1 are simplified, generated by `tools/generate.py`, because KiCad's library has none for these footprints.
- Build one and measure it (README, *Verification*).
