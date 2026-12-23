"""Assembly files for a PCBA order (Seeed Fusion style): BOM + pick-and-place (CPL) from the routed board.

What it is: run with KiCad's Python (pcb/make_pcb.py calls it when the board data gives MPN):
    KPY export_assembly.py <board.py> <board.kicad_pcb> <out_dir>
It reads from the board data module MPN = {(LIB key, value): part number} and DNP = {refs not to place}, and writes:
  * <NAME>_REV_<REV>_bom.csv: Designator (grouped per part number), MPN, Value, Footprint, Qty, DNP (Yes = listed, not placed)
  * <NAME>_REV_<REV>_cpl.csv: Designator, Mid X, Mid Y, Layer, Rotation for every placed part, in mm from the board's
    bottom-left corner (y up), at the footprint origin, rotation as KiCad has it (the fab checks orientation visually)
A part with no MPN entry stops the export, so the BOM never silently misses a line.
"""
import collections
import csv
import importlib.util
import os
import sys

import pcbnew

mm = pcbnew.ToMM


def main():
    spec = importlib.util.spec_from_file_location("board_data", sys.argv[1])
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    b = pcbnew.LoadBoard(sys.argv[2])
    out = sys.argv[3]
    dnp = set(getattr(mod, "DNP", set()))
    part_of = {ref: (lib, val) for ref, lib, val, *_ in mod.PARTS}
    missing = [ref for ref, k in part_of.items() if k not in mod.MPN]
    if missing:
        raise SystemExit(f"no MPN for: {missing}")
    groups = collections.OrderedDict()                      # one line per part number (the fab charges per line)
    values = collections.defaultdict(list)
    for ref, (lib, val) in part_of.items():
        k = (mod.MPN[(lib, val)], mod.LIB[lib].split(":")[-1], ref in dnp)
        groups.setdefault(k, []).append(ref)
        if val not in values[k]:
            values[k].append(val)
    base = os.path.join(out, f"{mod.NAME}_REV_{mod.REV}")
    with open(base + "_bom.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["Designator", "MPN", "Value", "Footprint", "Qty", "DNP"])
        for (mpn, fp, is_dnp), refs in groups.items():
            w.writerow([",".join(refs), mpn, " / ".join(values[(mpn, fp, is_dnp)]), fp, len(refs), "Yes" if is_dnp else "No"])
    placed = 0
    with open(base + "_cpl.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["Designator", "Mid X", "Mid Y", "Layer", "Rotation"])
        for fp in b.GetFootprints():
            ref = fp.GetReference()
            if ref not in part_of or ref in dnp:
                continue
            p = fp.GetPosition()
            w.writerow([ref, f"{mm(p.x):.3f}mm", f"{mod.BOARD_H - mm(p.y):.3f}mm",
                        "Bottom" if fp.IsFlipped() else "Top", f"{fp.GetOrientationDegrees() % 360:.1f}"])
            placed += 1
    print(f"assembly: {len(groups)} BOM lines, {placed} placed parts, {len(dnp)} DNP -> {base}_bom.csv / _cpl.csv")


if __name__ == "__main__":
    main()
