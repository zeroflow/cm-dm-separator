#!/usr/bin/env bash
# Checks and fab outputs: ERC, DRC (with schematic parity), Gerbers + drill (zip), JLC BOM/CPL, schematic PDF, renders.
# Usage: tools/fab.sh            (needs kicad-cli 9; renders use KICAD9_3DMODEL_DIR for the resistor models)
set -euo pipefail
cd "$(dirname "$0")/.."
N=cm-dm-separator
PCB=kicad/$N.kicad_pcb
SCH=kicad/$N.kicad_sch
OUT=fab
mkdir -p $OUT docs/img
rm -rf $OUT/gerber && mkdir -p $OUT/gerber

kicad-cli sch erc --severity-error --exit-code-violations -o $OUT/erc.rpt $SCH >/dev/null
kicad-cli pcb drc --schematic-parity --severity-error --exit-code-violations -o $OUT/drc.rpt $PCB >/dev/null
echo "ERC/DRC: no errors"

kicad-cli pcb export gerbers -o $OUT/gerber/ \
  --layers F.Cu,In1.Cu,In2.Cu,B.Cu,F.Paste,B.Paste,F.Silkscreen,B.Silkscreen,F.Mask,B.Mask,Edge.Cuts \
  --subtract-soldermask --no-x2 $PCB >/dev/null
kicad-cli pcb export drill -o $OUT/gerber/ --format excellon --excellon-units mm --excellon-zeros-format decimal $PCB >/dev/null
(cd $OUT/gerber && rm -f ../$N-gerber.zip && zip -q -X ../$N-gerber.zip ./*)

kicad-cli pcb export pos --side both --format csv --units mm --exclude-dnp -o $OUT/pos.csv $PCB >/dev/null
python3 tools/jlc.py $OUT/pos.csv $OUT
kicad-cli sch export pdf -o docs/$N-schematic.pdf $SCH >/dev/null

render() { kicad-cli pcb render "$@" --quality high --background opaque -w 1600 -h 1250 $PCB >/dev/null; }
render --side top -o docs/img/top.png
render --side bottom -o docs/img/bottom.png
render --side top --rotate 320,0,330 --perspective --floor --zoom 0.9 -o docs/img/iso.png
echo "fab outputs in $OUT/, docs/img/"
