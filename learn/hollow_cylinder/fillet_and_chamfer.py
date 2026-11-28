# Fillet (curved weld-style smooth) vs Chamfer (45-deg flat bevel)
# Side-by-side comparison on the stepped hollow washer

import build123d as bd
from ocp_vscode import show

od = 24.0
inner_d = 8.2
height = 4.5

# 1. Sharp original stepped washer
sharp = (
    bd.Cylinder(radius=od / 2, height=height)
    + bd.Cylinder(radius=od / 3, height=height * 2)
    - bd.Cylinder(radius=inner_d / 2, height=height * 2 + 2)
)

# 2. Filleted: adds curved weld-like beads on inside joints + rounds outside rims
filleted = bd.fillet(sharp.edges(), radius=0.8)

# 3. Selective fillet: ONLY the inner stepped joint (radius == od/3 AND z == +-height/2), plus chamfered outer rims
#    (Filter CIRCLE first to skip vertical seam lines, and filter Z to pick only the inside joint!)
joint_edges = [
    e for e in sharp.edges().filter_by(bd.GeomType.CIRCLE)
    if abs(e.radius - od / 3) < 0.1 and abs(e.center().Z) < height * 0.6
]
mixed = bd.fillet(joint_edges, radius=1.5)
outer_edges = [
    e for e in mixed.edges().filter_by(bd.GeomType.CIRCLE)
    if abs(e.radius - od / 2) < 0.1
]
mixed = bd.chamfer(outer_edges, length=0.8)

# Orient all 3 and space them 30 mm apart along X so you can compare side-by-side
rot = (0, 90, 0)
show(
    sharp.moved(bd.Location((-30, 0, 0), rot)),
    filleted.moved(bd.Location((0, 0, 0), rot)),
    mixed.moved(bd.Location((30, 0, 0), rot)),
)
