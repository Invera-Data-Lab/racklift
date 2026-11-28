# M03: Top Bearing Spacer (Ø12.0 OD x Ø8.2 ID x 4.5 mm long)

import build123d as bd
from ocp_vscode import show, set_port

diameter = 12.0
height = 4.5

large_cylinder = (diameter, height)
small_cut_cylinder = (diameter/2, height/4)

x, y, z = 0, 0, 0
position = (x, y, z)

roll, pitch, yaw = 0, 0, 0
orientation = (roll, pitch, yaw)

m03 = ((  bd.Cylinder(
            radius=large_cylinder[0]/2, 
            height=large_cylinder[1]) 
        - bd.Cylinder(
            radius=small_cut_cylinder[0]/2, 
            height=small_cut_cylinder[1])
            .moved(bd.Location((0, 0, large_cylinder[1]/2), orientation)))
        .moved(bd.Location(position, orientation)))

set_port(3939)
show(m03)