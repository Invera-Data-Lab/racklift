"""Accurate 3D CAD model of the bought 30-pin ESP32-WROOM-32 DevKit (USB-C) (E07).

What it is: reusable component builder matching the user's measured 30-pin ESP32 USB-C board
(51.6 x 28.2 mm PCB, 53.3 mm total length with USB-C port, 12.9 mm total height, 2x15 2.54 mm headers,
ESP-WROOM-32 RF shield + antenna, EN/BOOT buttons, CP2102/AMS1117).
How to use: run `pixi run python cad/build_esp32_30pin.py` to export STEP/STL to `models/components/`,
or `import build_esp32_30pin as ESP` and call `build_esp32_30pin()`.
What it expects: `build123d` in the pixi environment.
"""

import os
import build123d as bd

HERE = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = os.path.abspath(os.path.join(HERE, "..", "models", "components"))

BOARD_L = 51.6       # PCB length (53.3 mm total including 1.7 mm USB-C overhang)
BOARD_W = 28.2
PCB_T = 1.6
PIN_BOT_Z = -7.9     # 7.9 mm pin+shroud below PCB + 1.6 mm PCB + 3.4 mm shield = 12.9 mm total height


def _box(x0, x1, y0, y1, z0, z1):
    return bd.Box(x1 - x0, y1 - y0, z1 - z0, align=(bd.Align.MIN,) * 3).moved(bd.Location((x0, y0, z0)))


def build_esp32_30pin() -> bd.Compound:
    """Build the 30-pin ESP32 USB-C DevKit centered in X/Y (PCB -25.8..+25.8, USB-C at +X)."""
    hx0, hx1 = -BOARD_L / 2.0, BOARD_L / 2.0
    hy0, hy1 = -BOARD_W / 2.0, BOARD_W / 2.0

    # 1. Black FR4 PCB (51.6 x 28.2 x 1.6 mm) with 4x Ø3.0 mm corner mounting holes
    with bd.BuildPart() as pcb_bp:
        with bd.BuildSketch():
            bd.RectangleRounded(BOARD_L, BOARD_W, 1.5)
        bd.extrude(amount=PCB_T)
        for sx in (-1, 1):
            for sy in (-1, 1):
                with bd.Locations((sx * (BOARD_L / 2 - 2.5), sy * (BOARD_W / 2 - 2.5), -0.5)):
                    bd.Cylinder(1.5, PCB_T + 1.0, align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN), mode=bd.Mode.SUBTRACT)
    pcb = pcb_bp.part
    pcb.label = "ESP32_PCB"
    pcb.color = bd.Color(0.10, 0.11, 0.13)

    # 2. ESP-WROOM-32 module on -X end (PCB antenna -25.8..-19.8, metal shield -19.8..-0.8, 3.4 mm tall -> Z=5.0)
    ant = _box(hx0, hx0 + 6.0, -9.0, 9.0, PCB_T, PCB_T + 0.8)
    ant.label = "ESP32_Antenna"
    ant.color = bd.Color(0.15, 0.16, 0.18)

    shield = _box(hx0 + 6.0, hx0 + 25.0, -9.0, 9.0, PCB_T, PCB_T + 3.4)
    shield.label = "ESP32_Shield"
    shield.color = bd.Color(0.76, 0.78, 0.82)

    # 3. USB-C connector on +X end (overhangs +1.7 mm -> +27.5 mm -> 53.3 mm total length)
    usbc = _box(hx1 - 6.0, hx1 + 1.7, -4.5, 4.5, PCB_T, PCB_T + 3.2)
    usbc.label = "ESP32_USBC"
    usbc.color = bd.Color(0.74, 0.76, 0.80)

    # 4. EN & BOOT buttons + CP2102 + AMS1117
    chips = (
        _box(hx1 - 5.5, hx1 - 1.5, 6.0, 9.5, PCB_T, PCB_T + 2.0)
        + _box(hx1 - 5.5, hx1 - 1.5, -9.5, -6.0, PCB_T, PCB_T + 2.0)
        + _box(5.0, 12.0, -4.0, 4.0, PCB_T, PCB_T + 1.4)
        + _box(13.0, 18.0, -3.5, 3.5, PCB_T, PCB_T + 1.5)
    )
    chips.label = "ESP32_ICs"
    chips.color = bd.Color(0.20, 0.21, 0.24)

    # 5. 2x15 2.54 mm downward header strips (pitch 25.4 mm between rows, 35.56 mm long)
    shroud_l = _box(-19.5, 19.5, -13.9, -11.4, -2.5, 0.0)
    shroud_r = _box(-19.5, 19.5, 11.4, 13.9, -2.5, 0.0)
    shrouds = bd.Compound(children=[shroud_l, shroud_r], label="ESP32_Shrouds")
    shrouds.color = bd.Color(0.14, 0.15, 0.17)

    pin_solids = []
    for i in range(15):
        px = -17.78 + i * 2.54
        for py in (-12.7, 12.7):
            pin_solids.append(_box(px - 0.32, px + 0.32, py - 0.32, py + 0.32, PIN_BOT_Z, PCB_T + 0.6))
    pins = bd.Compound(children=pin_solids, label="ESP32_Pins")
    pins.color = bd.Color(0.82, 0.72, 0.32)

    return bd.Compound(children=[pcb, ant, shield, usbc, chips, shrouds, pins], label="ESP32_30pin_USBC")


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    m = build_esp32_30pin()
    step_p = os.path.join(OUT_DIR, "ESP32_30pin_USBC.step")
    stl_p = os.path.join(OUT_DIR, "ESP32_30pin_USBC.stl")
    bd.export_step(m, step_p)
    bd.export_stl(m, stl_p, tolerance=0.05, angular_tolerance=0.2)
    print("ESP32 30-pin USB-C bbox:", m.bounding_box())
    print(f"Exported STEP -> {step_p}")
    print(f"Exported STL  -> {stl_p}")


if __name__ == "__main__":
    main()
