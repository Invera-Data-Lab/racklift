# Custom 2D Shape -> 3D L-Bracket with Bolt Holes (bd.Polygon + bd.extrude)

import build123d as bd
from ocp_vscode import show, set_port

thickness = 6.0
m5_hole_d = 5.3  # M5 clearance hole

# List the (x, y) corner points in order — align=None keeps your exact coordinates!
L_2d = bd.Polygon(
    (0, 0), (30, 0), (30, 8), (8, 8), (8, 25), (0, 25),
    align=None,
)
L_bracket = bd.extrude(L_2d, amount=thickness)

# Drill 2x M5 bolt holes: one through the bottom leg (20, 4), one through the side leg (4, 17)
L_bracket = (
    L_bracket
    - bd.Cylinder(radius=m5_hole_d / 2, height=thickness + 2).moved(bd.Location((20, 4, thickness / 2)))
    - bd.Cylinder(radius=m5_hole_d / 2, height=thickness + 2).moved(bd.Location((4, 17, thickness / 2)))
)

# Optional: smooth the inside corner (8, 8) with a weld-style fillet!
inner_corner = [
    e for e in L_bracket.edges().filter_by(bd.Axis.Z)
    if abs(e.center().X - 8) < 0.1 and abs(e.center().Y - 8) < 0.1
]
L_bracket_smooth = bd.fillet(inner_corner, radius=2.5)

set_port(3939)
show(
    L_bracket.moved(bd.Location((-20, 0, 0))),
    L_bracket_smooth.moved(bd.Location((20, 0, 0))),
)
