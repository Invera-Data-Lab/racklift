# Stacked Solid Cylinders — 2 clean ways to offset the top cylinder

import build123d as bd
from ocp_vscode import show, set_port

diameter = 12.0
height = 4.5

x, y, z = 0, 0, 0
position = (x, y, z)

roll, pitch, yaw = 0, 0, 0
orientation = (roll, pitch, yaw)

# Method 1: Plain 3-tuple (build the offset tuple directly — do NOT use `position + (0, 0, height)`)
stacked_tuple = (
    bd.Cylinder(radius=diameter / 2, height=height)
    + bd.Cylinder(radius=diameter / 4, height=height).moved(bd.Location((0, 0, height), (0, 0, 0)))
).moved(bd.Location(position, orientation))

# Method 2: bd.Vector (supports `+` element-by-element!)
base_pos = bd.Vector(x, y, z)
top_offset = bd.Vector(0, 0, height)
stacked_vector = (
    bd.Cylinder(radius=diameter / 2, height=height).moved(bd.Location(base_pos, orientation))
    + bd.Cylinder(radius=diameter / 4, height=height).moved(bd.Location(base_pos + top_offset, orientation))
)

set_port(3939)
show(stacked_tuple, stacked_vector.moved(bd.Location((20, 0, 0))))
