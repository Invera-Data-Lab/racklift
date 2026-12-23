"""Accurate 3D CAD model of the bought 17HS4401 NEMA 17 stepper motor.

What it is: reusable component builder matching the user's measured 17HS4401 stepper
(41.8 x 41.8 x 40.3 mm body, 63.0 mm total length w/ shaft, 49.0 mm width w/ side JST-PH 4-pin socket,
Ø22 x 2 mm front pilot boss, Ø5 mm D-shaft, 4x M3 mounting holes on 31.0 x 31.0 mm).
How to use: run `pixi run python cad/build_17hs4401.py` to export STEP/STL to `models/components/`,
or `import build_17hs4401 as NEMA` and call `build_17hs4401()`.
What it expects: `build123d` in the pixi environment.
"""

import os
import build123d as bd

HERE = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = os.path.abspath(os.path.join(HERE, "..", "models", "components"))

BODY_W = 41.8
BODY_L = 40.3
TOTAL_L = 63.0       # includes front shaft (22.7 mm past front face)
CONN_W = 49.0        # 41.8 + 7.2 mm side JST-PH 4-pin connector


def _box(x0, x1, y0, y1, z0, z1):
    return bd.Box(x1 - x0, y1 - y0, z1 - z0, align=(bd.Align.MIN,) * 3).moved(bd.Location((x0, y0, z0)))


def build_17hs4401() -> bd.Compound:
    """Build 17HS4401 centered in X/Y with front mounting face at Z=0 and body extending to Z=-40.3."""
    hw = BODY_W / 2.0

    # Octagonal/chamfered NEMA 17 stack (end bells + black laminated stator)
    with bd.BuildPart() as body_bp:
        with bd.BuildSketch():
            bd.Rectangle(BODY_W, BODY_W)
            bd.chamfer(bd.vertices(), length=4.5)
        bd.extrude(amount=-BODY_L)
        for sx in (-15.5, 15.5):
            for sy in (-15.5, 15.5):
                with bd.Locations((sx, sy, 0.2)):
                    bd.Cylinder(1.5, 5.0, align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MAX), mode=bd.Mode.SUBTRACT)
    body = body_bp.part
    body.label = "NEMA17_Body"
    body.color = bd.Color(0.22, 0.24, 0.27)

    # Front Ø22 x 2.0 mm pilot boss + Ø4.9 mm D-shaft (4.5 mm flat, total 22.7 mm -> 63.0 mm overall)
    boss = bd.Cylinder(11.0, 2.0, align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN))
    boss.label = "NEMA17_PilotBoss"
    boss.color = bd.Color(0.75, 0.77, 0.80)

    shaft = bd.Cylinder(2.45, TOTAL_L - BODY_L, align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN))
    shaft = shaft - _box(2.05, 3.0, -3.0, 3.0, 4.0, TOTAL_L - BODY_L + 0.5)
    shaft.label = "NEMA17_Shaft"
    shaft.color = bd.Color(0.80, 0.82, 0.85)

    # Side JST-PH 4-pin connector housing (+X side, 7.2 mm protrusion -> 49.0 mm total width)
    conn = _box(hw, hw + (CONN_W - BODY_W), -8.0, 8.0, -BODY_L, -BODY_L + 10.0)
    conn.label = "NEMA17_JST4"
    conn.color = bd.Color(0.92, 0.93, 0.94)

    return bd.Compound(children=[body, boss, shaft, conn], label="17HS4401_NEMA17")


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    m = build_17hs4401()
    step_p = os.path.join(OUT_DIR, "17HS4401_NEMA17.step")
    stl_p = os.path.join(OUT_DIR, "17HS4401_NEMA17.stl")
    bd.export_step(m, step_p)
    bd.export_stl(m, stl_p, tolerance=0.05, angular_tolerance=0.2)
    print("17HS4401 NEMA 17 bbox:", m.bounding_box())
    print(f"Exported STEP -> {step_p}")
    print(f"Exported STL  -> {stl_p}")


if __name__ == "__main__":
    main()
