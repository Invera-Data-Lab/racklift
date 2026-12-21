"""3D bodies (STEP) for the repo's own footprints in RackLift.pretty, so the PCB page's 3D view shows the parts.

What it is: run with the project Python (build123d): python pcb/footprints/make_3d.py -> RackLift.3dshapes/*.step.
The builder (pcb/build_pcb.py) attaches <footprint name>.step to each RackLift footprint. Each model is drawn in the
footprint's own frame as a top-side part (z = 0 is the board face, +z away from the board); the builder flips these
parts onto the copper side, and KiCad flips the model with them. Sizes: TO-92S body 4.0 x 3.0 x 1.5 mm, disc 3.0 x 1.6.
"""
import os

import build123d as bd

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "RackLift.3dshapes")


def box(x0, x1, y0, y1, z0, z1):
    return bd.Box(x1 - x0, y1 - y0, z1 - z0, align=(bd.Align.MIN,) * 3).moved(bd.Location((x0, y0, z0)))


def leg(x, y0, y1, zc=0.6, w=0.42):
    """a leg lying on the board from the body (y0) to its hole (y1), then down through the hole"""
    return box(x - w / 2, x + w / 2, min(y0, y1), max(y0, y1), zc - w / 2, zc + w / 2) + box(x - w / 2, x + w / 2, y1 - w / 2, y1 + w / 2, -1.8, zc + w / 2)


# KiCad mirrors a 3D model in y when the builder flips the part onto the copper side (the footprint's own drawings
# mirror the other way), so these bodies are drawn on +y: after the flip they land where the footprint's body outline is.
def to92s():
    # footprint frame: pads at y = 0 (x -2.54 / 0 / 2.54); body drawn at y +1.7 .. +4.7 (see the note above)
    body = box(-2.0, 2.0, 1.7, 4.7, 0.0, 1.5)
    face = box(-1.2, 1.2, 2.2, 4.2, 1.49, 1.52)                 # the branded face (it faces away from the board)
    return [body, face] + [leg(x, 1.7, 0.0) for x in (-2.54, 0.0, 2.54)]


def disc():
    # pads at (0, 0) and (2.5, 0); body lying flat, drawn at y +1.5 .. +4.5 (see the note above)
    body = bd.Cylinder(1.5, 1.6, align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN)).moved(bd.Location((1.25, 3.0, 0.0)))
    return [body, leg(0.0, 1.6, 0.0), leg(2.5, 1.6, 0.0)]


def cable():
    # 4 wires (pads at x 0 / 2.5 / 5 / 7.5) leaving the board, gathered into a 4 mm sheath
    out = []
    for x in (0.0, 2.5, 5.0, 7.5):
        out.append(bd.Cylinder(0.5, 6.0, align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN)).moved(bd.Location((x, 0.0, -1.6))))
    out.append(bd.Cylinder(2.0, 10.0, align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN)).moved(bd.Location((3.75, 0.0, 4.4))))
    return out


def main():
    os.makedirs(OUT, exist_ok=True)
    for name, parts in (("TO92S_Flat_Lap_P2.54", to92s()), ("C_Flat_Lap_P2.50", disc()), ("CableLap_1x04_P2.50", cable())):
        bd.export_step(bd.Compound(children=parts), os.path.join(OUT, name + ".step"))
        print("wrote", name + ".step")


if __name__ == "__main__":
    main()
