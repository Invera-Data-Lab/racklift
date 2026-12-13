# M03: Top Bearing Spacer (Ø12.0 OD x Ø8.2 ID x 4.5 mm long)

import build123d as bd
from ocp_vscode import show, set_port

length_X, width_Y, height_Z = 20, 20, 5
x, y, z = 0, 0, 0
position = (x, y, z)

roll, pitch, yaw = 0, 90, 0
orientation = (roll, pitch, yaw)

m03 = (bd.Box(20, 20, 5)
       .moved(bd.Location(position, orientation)))

set_port(3939)
show(m03)