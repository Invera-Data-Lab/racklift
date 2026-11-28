# Stepped Hollow Washer / Flanged Bushing
# Modeled using build123d
# Ø : Diameter

import build123d as bd
from ocp_vscode import show

od = 24.0
inner_d = 8.2
height = 4.5

washer = (
    bd.Cylinder(radius=od / 2, height=height)
    + bd.Cylinder(radius=od / 3, height=height * 2)
    - bd.Cylinder(radius=inner_d / 2, height=height * 2 + 2)
).moved(bd.Location((0, 0, 0), (0, 90, 0)))

show(washer)
