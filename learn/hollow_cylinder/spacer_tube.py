# Hollow Cylinder
# Modeled using build123d
# Ø : Diameter
#
# M03: Top Bearing Spacer (Ø12.0 OD x Ø8.2 ID x 4.5 mm long)

import build123d as bd
from ocp_vscode import show

od = 12.0
id = 8.2
height = 4.5

st = (
    bd.Cylinder(radius=od/2, height=height)
    - bd.Cylinder(radius=id/2, height=height)
).moved(bd.Location((0, 0, 0), (0, 90, 0)))

show(st)