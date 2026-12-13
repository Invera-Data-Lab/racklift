# Regular Polygons: Triangle, Hexagon, and a Hex Nut (bd.RegularPolygon + bd.extrude)

import build123d as bd
from ocp_vscode import show, set_port

radius = 10.0
thickness = 5.0

# 1. Triangle (side_count = 3)
triangle = bd.extrude(bd.RegularPolygon(radius=radius, side_count=3), amount=thickness)

# 2. Hexagon (side_count = 6)
hexagon = bd.extrude(bd.RegularPolygon(radius=radius, side_count=6), amount=thickness)

# 3. Real M8-style Hex Nut: Hexagon minus a center bore!
nut_bore_d = 8.2
hex_nut = (
    bd.extrude(bd.RegularPolygon(radius=radius, side_count=6), amount=thickness)
    - bd.Cylinder(radius=nut_bore_d / 2, height=thickness + 2).moved(bd.Location((0, 0, thickness / 2)))
)

set_port(3939)
show(
    triangle.moved(bd.Location((-25, 0, 0))),
    hexagon.moved(bd.Location((0, 0, 0))),
    hex_nut.moved(bd.Location((25, 0, 0))),
)
