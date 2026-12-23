"""Accurate 3D CAD model of the bought HW-093 green L298N dual H-bridge module (E11).

What it is: reusable component builder matching the user's measured HW-093 module
(48.7 x 43.1 x 28.2 mm total height, 4x Ø2.8 mm corner mounting holes, finned heatsink,
Multiwatt-15 IC, 3x blue screw terminals, 6-pin white JST control header, 78M05, push-button).
How to use: run `pixi run python cad/build_hw093_l298n.py` to export STEP/STL to `models/components/`,
or `import build_hw093_l298n as L298` and call `build_hw093_l298n()`.
What it expects: `build123d` in the pixi environment.
"""

import os
import build123d as bd

HERE = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = os.path.abspath(os.path.join(HERE, "..", "models", "components"))

BOARD_W = 48.7
BOARD_D = 43.1
PCB_T = 1.6
TOTAL_H = 28.2       # heatsink top (Z=26.6) to back pin stubs (Z=-1.6)
HOLE_D = 2.8
# Exact hole centers from caliper edge-to-hole measurements + HOLE_D/2 (1.4 mm):
# Top: 3.6+1.4=5.0 mm from +-X, 3.2+1.4=4.6 mm from +Y; Bottom: 3.7+1.4=5.1 mm from +-X, 3.4+1.4=4.8 mm from -Y
HOLE_CENTERS = (
    (-BOARD_W / 2.0 + 5.0, BOARD_D / 2.0 - 4.6),
    (BOARD_W / 2.0 - 5.0, BOARD_D / 2.0 - 4.6),
    (-BOARD_W / 2.0 + 5.1, -BOARD_D / 2.0 + 4.8),
    (BOARD_W / 2.0 - 5.1, -BOARD_D / 2.0 + 4.8),
)


def _box(x0, x1, y0, y1, z0, z1):
    return bd.Box(x1 - x0, y1 - y0, z1 - z0, align=(bd.Align.MIN,) * 3).moved(bd.Location((x0, y0, z0)))


def build_hw093_l298n() -> bd.Compound:
    """Build the HW-093 L298N module centered in X/Y with PCB bottom at Z=0."""
    hx0, hx1 = -BOARD_W / 2.0, BOARD_W / 2.0
    hy0, hy1 = -BOARD_D / 2.0, BOARD_D / 2.0

    # 1. Green FR4 PCB (48.7 x 43.1 x 1.6 mm) with 4x Ø2.8 mm corner holes
    with bd.BuildPart() as pcb_bp:
        with bd.BuildSketch():
            bd.RectangleRounded(BOARD_W, BOARD_D, 2.0)
        bd.extrude(amount=PCB_T)
        for hx, hy in HOLE_CENTERS:
            with bd.Locations((hx, hy, -0.5)):
                bd.Cylinder(HOLE_D / 2.0, PCB_T + 1.0, align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN), mode=bd.Mode.SUBTRACT)
    pcb = pcb_bp.part
    pcb.label = "HW093_PCB"
    pcb.color = bd.Color(0.08, 0.52, 0.25)

    # 2. Finned aluminium heatsink + Multiwatt-15 IC on -X side (reaches Z = 26.6; back pins to Z = -1.6 -> 28.2 mm total)
    hs_x0, hs_x1 = hx0 + 0.8, hx0 + 16.8
    hs_y0, hs_y1 = -12.5, 12.5
    hs = _box(hs_x0, hs_x1, hs_y0, hs_y1, PCB_T, 6.0)
    # 4 vertical fins rising to Z = 26.6 mm
    for fy in (-11.0, -4.5, 2.0, 8.5):
        hs = hs + _box(hs_x0, hs_x1, fy, fy + 2.5, 5.8, 26.6)
    hs.label = "HW093_Heatsink"
    hs.color = bd.Color(0.75, 0.78, 0.82)

    ic = _box(hs_x1, hs_x1 + 4.5, -10.0, 10.0, PCB_T + 1.5, 16.0)
    ic.label = "HW093_L298N_IC"
    ic.color = bd.Color(0.12, 0.13, 0.15)

    # 3. Blue screw terminals: 2x 2-pin (OUTA, OUTC) + 1x 3-pin (12V/GND/5V)
    t_top_left = _box(6.0, 16.5, hy1 - 8.0, hy1, PCB_T, PCB_T + 10.0)
    t_bot_left = _box(6.0, 16.5, hy0, hy0 + 8.0, PCB_T, PCB_T + 10.0)
    t_right_pwr = _box(hx1 - 8.5, hx1 - 0.5, -13.0, 3.0, PCB_T, PCB_T + 10.0)
    terms = bd.Compound(children=[t_top_left, t_bot_left, t_right_pwr], label="HW093_Terminals")
    terms.color = bd.Color(0.10, 0.45, 0.82)

    # 4. White 6-pin JST control connector (ENA, IN1..IN4, ENB) + 78M05 + push-button + caps
    jst = _box(-5.0, 12.5, -12.0, -5.5, PCB_T, PCB_T + 7.0)
    jst.label = "HW093_JST6"
    jst.color = bd.Color(0.92, 0.93, 0.94)

    btn = _box(hx1 - 8.5, hx1 - 1.0, 5.5, 13.0, PCB_T, PCB_T + 8.5)
    btn.label = "HW093_Button"
    btn.color = bd.Color(0.65, 0.68, 0.72)

    reg_and_caps = (
        _box(0.0, 7.0, 6.0, 13.5, PCB_T, PCB_T + 4.5)
        + bd.Cylinder(3.5, 9.0, align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN)).moved(bd.Location((10.5, 0.0, PCB_T)))
        + bd.Cylinder(3.5, 9.0, align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN)).moved(bd.Location((10.5, 8.5, PCB_T)))
    )
    reg_and_caps.label = "HW093_Passives"
    reg_and_caps.color = bd.Color(0.15, 0.16, 0.18)

    # Back-side solder pin stubs (-1.6 .. 0 mm)
    pins = _box(hs_x1 - 1.0, hs_x1 + 3.5, -9.5, 9.5, -1.6, 0.0)
    pins.label = "HW093_BackPins"
    pins.color = bd.Color(0.75, 0.77, 0.80)

    return bd.Compound(children=[pcb, hs, ic, terms, jst, btn, reg_and_caps, pins], label="HW093_L298N")


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    m = build_hw093_l298n()
    step_p = os.path.join(OUT_DIR, "HW-093_L298N.step")
    stl_p = os.path.join(OUT_DIR, "HW-093_L298N.stl")
    bd.export_step(m, step_p)
    bd.export_stl(m, stl_p, tolerance=0.05, angular_tolerance=0.2)
    print("HW-093 L298N bbox:", m.bounding_box())
    print(f"Exported STEP -> {step_p}")
    print(f"Exported STL  -> {stl_p}")


if __name__ == "__main__":
    main()
