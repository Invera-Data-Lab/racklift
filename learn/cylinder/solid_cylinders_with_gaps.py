# M03: Top Bearing Spacer (Ø12.0 OD x Ø8.2 ID x 4.5 mm long)

import build123d as bd
from ocp_vscode import show, set_port

diameter = 12.0
height = 4.5

x, y, z = 0, 0, 0
position = (x, y, z)

roll, pitch, yaw = 0, 0, 0
orientation = (roll, pitch, yaw)

m03 = (bd.Cylinder(radius=diameter/2, height=height) + bd.Cylinder(radius=diameter/4, height=height).moved(bd.Location((0, 0, height+1.00), orientation))).moved(bd.Location(position, orientation))

set_port(3939)
show(m03)