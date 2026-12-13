#!/usr/bin/env python3
"""OrcaSlicer Post-Processing Script: Split Diagonal CoreXY Travel Moves into Pure X -> Y.

On a CoreXY printer (Creality Ender-6), a 45-degree diagonal move drives only ONE motor/belt
(100% load on that single belt). Pure X or Y moves share load 50/50 across BOTH motors/belts.

This script splits every non-extruding diagonal travel move (where both |dx| > 3 mm and |dy| > 3 mm)
into two orthogonal moves (pure X, then pure Y) and caps travel feedrate to <= 85 mm/s (F5100).

Usage:
  Standalone:  python support_opt/xy_travel_post.py path/to/file.gcode
  OrcaSlicer:  Others -> Post-processing Scripts ->
               /Users/kenura/projects/racklift5/.pixi/envs/default/bin/python /Users/kenura/projects/racklift5/support_opt/xy_travel_post.py
"""
import os
import re
import sys

MIN_DIAG_MM = 3.0       # split any travel where both |dx| and |dy| exceed this (mm)
MAX_TRAVEL_F = 5100.0   # 85 mm/s cap on split travel moves

RE_X = re.compile(r"(?:^|\s)X([+-]?\d*\.?\d+)")
RE_Y = re.compile(r"(?:^|\s)Y([+-]?\d*\.?\d+)")
RE_Z = re.compile(r"(?:^|\s)Z([+-]?\d*\.?\d+)")
RE_E = re.compile(r"(?:^|\s)E([+-]?\d*\.?\d+)")
RE_F = re.compile(r"(?:^|\s)F([+-]?\d*\.?\d+)")


def process_gcode(path: str) -> tuple[int, int]:
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        lines = f.readlines()

    out: list[str] = []
    abs_xyz = True
    cur_x: float | None = None
    cur_y: float | None = None
    cur_f: float | None = None
    splits = 0
    total_travels = 0

    for raw in lines:
        code = raw.split(";", 1)[0].strip()
        if not code:
            out.append(raw)
            continue

        cmd = code.split()[0].upper()
        if cmd == "G90":
            abs_xyz = True
            out.append(raw)
            continue
        if cmd == "G91":
            abs_xyz = False
            out.append(raw)
            continue
        if cmd == "G28":
            cur_x = cur_y = None
            out.append(raw)
            continue

        if cmd in ("G0", "G1") and abs_xyz:
            mx = RE_X.search(code)
            my = RE_Y.search(code)
            mz = RE_Z.search(code)
            me = RE_E.search(code)
            mf = RE_F.search(code)
            if mf:
                cur_f = float(mf.group(1))

            nx = float(mx.group(1)) if mx else cur_x
            ny = float(my.group(1)) if my else cur_y

            # Only split pure travel moves (no E) that move diagonally in both X and Y
            if me is None and mx is not None and my is not None:
                total_travels += 1
                if cur_x is not None and cur_y is not None:
                    dx = abs(nx - cur_x)
                    dy = abs(ny - cur_y)
                    if dx > MIN_DIAG_MM and dy > MIN_DIAG_MM:
                        f_use = min(cur_f, MAX_TRAVEL_F) if cur_f else MAX_TRAVEL_F
                        f_str = f" F{f_use:.0f}"
                        if mz is not None:
                            out.append(f"{cmd} Z{mz.group(1)}{f_str}\n")
                        out.append(f"{cmd} X{mx.group(1)}{f_str}\n")
                        out.append(f"{cmd} Y{my.group(1)}{f_str}\n")
                        cur_x, cur_y = nx, ny
                        splits += 1
                        continue

            cur_x, cur_y = nx, ny

        out.append(raw)

    tmp = path + ".xy_tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.writelines(out)
    os.replace(tmp, path)
    return splits, total_travels


def main():
    if len(sys.argv) < 2:
        print("Usage: xy_travel_post.py <gcode_file>", file=sys.stderr)
        sys.exit(1)
    gcode_path = sys.argv[1]
    splits, total = process_gcode(gcode_path)
    print(f"[xy_travel_post] Split {splits}/{total} diagonal travels into pure X->Y (<=85 mm/s) in {gcode_path}")


if __name__ == "__main__":
    main()
