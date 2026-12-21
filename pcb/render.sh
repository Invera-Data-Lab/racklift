#!/bin/sh
# render a board to PNG (board area only): render.sh <board.kicad_pcb> <out.png> [layers]
CLI=/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli
L=${3:-"B.Cu,F.SilkS,Edge.Cuts"}
D=$(dirname "$2"); B=$(basename "$2" .png)
$CLI pcb export svg --layers "$L" --mode-single --page-size-mode 2 --exclude-drawing-sheet -o "$D/$B.svg" "$1" >/dev/null 2>&1
printf '<html><body style="margin:0;background:#fff"><img src="%s.svg" style="width:1400px"></body></html>' "$B" > "$D/$B.html"
"/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" --headless=new --disable-gpu --allow-file-access-from-files --window-size=1400,1250 --screenshot="$2" "file://$D/$B.html" >/dev/null 2>&1
