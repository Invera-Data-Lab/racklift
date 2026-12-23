"""Accurate 3D CAD model of the bought WCMCU-2317 MCP23017 I2C 16-bit GPIO expander module (E15).

What it is: reusable component builder matching the user's measured WCMCU-2317 board
(26.5 x 21.3 x 10.9 mm total height including pin headers, SSOP-28 IC, 2x10 + 1x10 2.54 mm headers).
How to use: run `pixi run python cad/build_wcmcu_2317.py` to export STEP/STL to `models/components/`,
or `import build_wcmcu_2317 as MCP` and call `build_wcmcu_2317()`.
What it expects: `build123d` in the pixi environment.
"""

import os
import build123d as bd

HERE = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = os.path.abspath(os.path.join(HERE, "..", "models", "components"))

BOARD_L = 26.5
BOARD_W = 21.3
PCB_T = 1.6
PIN_TOP_Z = 9.3      # 1.6 mm PCB + 7.7 mm header pins -> + 1.6 mm back pins (-1.6..9.3 = 10.9 mm total)


def _box(x0, x1, y0, y1, z0, z1):
    return bd.Box(x1 - x0, y1 - y0, z1 - z0, align=(bd.Align.MIN,) * 3).moved(bd.Location((x0, y0, z0)))


def build_wcmcu_2317() -> bd.Compound:
    """Build the WCMCU-2317 MCP23017 module centered in X/Y with PCB bottom at Z=0."""
    hx0, hx1 = -BOARD_L / 2.0, BOARD_L / 2.0
    hy0, hy1 = -BOARD_W / 2.0, BOARD_W / 2.0

    # 1. Black FR4 PCB (26.5 x 21.3 x 1.6 mm)
    pcb = _box(hx0, hx1, hy0, hy1, 0.0, PCB_T)
    pcb.label = "WCMCU2317_PCB"
    pcb.color = bd.Color(0.10, 0.11, 0.13)

    # 2. MCP23017 SSOP-28 IC centered on top + SMD resistor arrays
    ic = _box(-5.1, 5.1, -2.7, 2.7, PCB_T, PCB_T + 1.8)
    ic.label = "WCMCU2317_IC"
    ic.color = bd.Color(0.16, 0.17, 0.20)

    # 3. Plastic header shrouds (2x10 on -Y side, 1x10 on +Y side, 2.5 mm tall)
    shroud_bot = _box(-12.7, 12.7, hy0 + 0.3, hy0 + 5.3, PCB_T, PCB_T + 2.5)
    shroud_top = _box(-12.7, 12.7, hy1 - 2.8, hy1 - 0.3, PCB_T, PCB_T + 2.5)
    shrouds = bd.Compound(children=[shroud_bot, shroud_top], label="WCMCU2317_Shrouds")
    shrouds.color = bd.Color(0.14, 0.15, 0.17)

    # 4. Gold/steel 2.54 mm header pins (top Z = 9.3, back solder stubs Z = -1.6 -> 10.9 mm total)
    pin_solids = []
    for i in range(10):
        px = -11.43 + i * 2.54
        for py in (hy0 + 1.5, hy0 + 4.04, hy1 - 1.55):
            pin_solids.append(_box(px - 0.32, px + 0.32, py - 0.32, py + 0.32, -1.6, PIN_TOP_Z))
    pins = bd.Compound(children=pin_solids, label="WCMCU2317_Pins")
    pins.color = bd.Color(0.82, 0.72, 0.32)

    return bd.Compound(children=[pcb, ic, shrouds, pins], label="WCMCU-2317_MCP23017")


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    m = build_wcmcu_2317()
    step_p = os.path.join(OUT_DIR, "WCMCU-2317_MCP23017.step")
    stl_p = os.path.join(OUT_DIR, "WCMCU-2317_MCP23017.stl")
    bd.export_step(m, step_p)
    bd.export_stl(m, stl_p, tolerance=0.05, angular_tolerance=0.2)
    print("WCMCU-2317 MCP23017 bbox:", m.bounding_box())
    print(f"Exported STEP -> {step_p}")
    print(f"Exported STL  -> {stl_p}")


if __name__ == "__main__":
    main()
