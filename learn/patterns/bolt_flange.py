# Lesson 5: Bolt-Hole Circle (PCD + for loop) & Automated 3D Collision Check

import math
import build123d as bd
from ocp_vscode import show, set_port

# --- Parameters (mm) ---
flange_od = 40.0
center_bore_d = 12.0
thickness = 5.0

pcd = 28.0          # Pitch Circle Diameter (circle passing through all bolt centers)
num_bolts = 6       # 6x M3 bolts evenly spaced every 60 deg
m3_hole_d = 3.3     # M3 clearance hole (3.0 mm bolt + 0.3 mm PETG clearance)

# 1. Base flange disc minus center bore
flange = (
    bd.Cylinder(radius=flange_od / 2, height=thickness)
    - bd.Cylinder(radius=center_bore_d / 2, height=thickness + 2)
)

# 2. Drill 6x M3 holes around the 28 mm PCD using a for loop!
hole_positions = []
for i in range(num_bolts):
    ang = math.radians(i * (360 / num_bolts))
    hx = (pcd / 2) * math.cos(ang)
    hy = (pcd / 2) * math.sin(ang)
    hole_positions.append((hx, hy))
    flange = flange - bd.Cylinder(radius=m3_hole_d / 2, height=thickness + 2).moved(
        bd.Location((hx, hy, 0))
    )

# 3. Build a real M3x10 bolt (Ø3.0 shaft + Ø5.5 head) seated cleanly in hole #0!
bx, by = hole_positions[0]
bolt_good = (
    bd.Cylinder(radius=3.0 / 2, height=10.0)
    + bd.Cylinder(radius=5.5 / 2, height=3.0).moved(bd.Location((0, 0, thickness / 2 + 1.55)))
).moved(bd.Location((bx, by, 0)))

# 4. Build an OVERSIZED Ø3.6 mm bolt in hole #3 (opposite side) to watch the collision test catch it!
bx2, by2 = hole_positions[3]
bolt_too_big = bd.Cylinder(radius=3.6 / 2, height=10.0).moved(bd.Location((bx2, by2, 0)))

# 5. Automated 3D collision check using `&` (intersection)!
def collision_volume(part_a, part_b) -> float:
    clash = part_a & part_b
    return sum(s.volume for s in clash.solids()) if clash.solids() else 0.0

v_good = collision_volume(flange, bolt_good)
v_bad = collision_volume(flange, bolt_too_big)
print(f"M3 (Ø3.0) in Ø3.3 hole -> collision = {v_good:.2f} mm³  ({'PASS' if v_good < 0.01 else 'CLASH!'})")
print(f"Oversized (Ø3.6) bolt  -> collision = {v_bad:.2f} mm³  ({'PASS' if v_bad < 0.01 else 'CLASH CAUGHT!'})")

set_port(3939)
show(flange, bolt_good, bolt_too_big)
