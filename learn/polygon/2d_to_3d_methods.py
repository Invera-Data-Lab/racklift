# 3 Ways to Turn 2D Shapes into 3D:
#   1. 3-Side Intersection (front & side & top) — carve from 3 views!
#   2. Loft (bd.loft) — blend Square -> Hexagon -> Circle!
#   3. Revolve (bd.revolve) — spin a 2D half-profile 360° into a V-Wheel / Pulley!

import build123d as bd
from ocp_vscode import show, set_port

# ------------------------------------------------------------------
# 1. 3-SIDE INTERSECTION (front & side & top)
#    Define a 2D outline on XY (top), XZ (front), and YZ (side),
#    extrude each one, and intersect (&) them!
# ------------------------------------------------------------------
top_2d = bd.Plane.XY * bd.RegularPolygon(radius=14, side_count=6)   # hexagon from top
front_2d = bd.Plane.XZ * bd.Circle(radius=12)                       # circle from front
side_2d = bd.Plane.YZ * bd.Rectangle(22, 18)                        # rounded-feel block from side

carved_3_views = (
    bd.extrude(top_2d, amount=40, both=True)
    & bd.extrude(front_2d, amount=40, both=True)
    & bd.extrude(side_2d, amount=40, both=True)
)

# ------------------------------------------------------------------
# 2. LOFT (bd.loft) — smoothly skin between 3 different 2D slices
# ------------------------------------------------------------------
bottom_sq = bd.Plane.XY.offset(0) * bd.Rectangle(20, 20)
mid_hex   = bd.Plane.XY.offset(12) * bd.RegularPolygon(radius=11, side_count=6)
top_circ  = bd.Plane.XY.offset(24) * bd.Circle(radius=7)

lofted_adapter = bd.loft([bottom_sq, mid_hex, top_circ])

# ------------------------------------------------------------------
# 3. REVOLVE (bd.revolve) — spin a 2D half-profile 360° (like a lathe!)
#    Draws half of a V-grooved pulley on Plane.XZ (X = radius, Z = height)
# ------------------------------------------------------------------
half_pulley_2d = bd.Plane.XZ * bd.Polygon(
    (4, -6), (12, -6), (12, -3), (9, 0), (12, 3), (12, 6), (4, 6),
    align=None,
)
revolved_pulley = bd.revolve(half_pulley_2d, axis=bd.Axis.Z, revolution_arc=360)

# Show all 3 side-by-side!
set_port(3939)
show(
    carved_3_views.moved(bd.Location((-35, 0, 0))),
    lofted_adapter.moved(bd.Location((0, 0, -12))),
    revolved_pulley.moved(bd.Location((35, 0, 0))),
)
