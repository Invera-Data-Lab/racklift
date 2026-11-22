"""Perforated Arch Zipper Plug tear-off inserts + small-bore bridge blockers for Ender 6 (0.4 mm nozzle, 0.20 mm layer).

Generates print-only tear-off meshes in `support_opt/meshes/supports/<part>_after_tearoff.stl`
(visible in `support_opt/view_compare.py` on port 8905, hidden in `sim/view_dashboard.py` on port 8860),
writes `support_opt/print/<part>.3mf` with OrcaSlicer support blockers (`paint_supports="8"`),
and re-slices the `.3mf` in OrcaSlicer so the 8905 UI's Tree preview matches the real `.3mf` print.
"""

import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
import numpy as np
import trimesh

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))
sys.path.insert(0, HERE)

import optimize_parts as OP
import view_compare as VC


def _box_mesh(x0, x1, y0, y1, z0, z1):
    ext = [abs(x1 - x0), abs(y1 - y0), abs(z1 - z0)]
    if min(ext) <= 1e-4:
        return None
    m = trimesh.creation.box(extents=ext)
    m.apply_translation([(x0 + x1) * 0.5, (y0 + y1) * 0.5, (z0 + z1) * 0.5])
    return m


def _extrude_xz_polygon(pts_xz, y0, y1):
    """Extrude a 2D polygon in (X, Z) along Y from y0 to y1."""
    from shapely.geometry import Polygon
    poly = Polygon(pts_xz)
    if not poly.is_valid:
        poly = poly.buffer(0)
    if poly.area < 1e-4:
        return None
    m = trimesh.creation.extrude_polygon(poly, height=abs(y1 - y0))
    # extrude_polygon puts (x, y) in XY and extrudes along +Z -> map (x, z_poly, y_ext) -> (x, y0 + y_ext, z_poly)
    V = m.vertices.copy()
    V_new = np.column_stack([V[:, 0], y0 + V[:, 2], V[:, 1]])
    m = trimesh.Trimesh(vertices=V_new, faces=m.faces, process=True)
    if m.volume < 0:
        m.invert()
    return m


def build_arch_zipper_plug_y(
    cx: float,
    cz: float,
    r: float,
    y0: float,
    y1: float,
    z_floor: float | None = None,
    wall: float = 0.80,
    crown_wall: float = 0.60,
    z_gap: float = 0.20,
    side_gap: float = 0.35,
    tack_w: float = 0.50,
    tack_pitch: float = 2.8,
    n_arc: int = 16,
) -> trimesh.Trimesh:
    """Build a self-supporting perforated Arch Zipper Plug inside a Y-axis circular bore/arch.

    - Outer upper arch sits `z_gap` (0.20 mm = 1 layer) below the circular bore crown, spanning +/-52 deg
      from top dead center (covering all >38 deg overhangs).
    - Side legs drop vertically with >= `side_gap` clearance to the bore walls (zero side fusion).
    - Inner ceiling of the hollow arch is a 45-deg V-roof so the plug itself needs zero internal support.
    - Bottom & top perforated breakaway tacks (`tack_w` every `tack_pitch` mm) shear cleanly like a zipper.
    - Flush inside-mouth grip bar at `y1` so needle-nose pliers can grab & pull with zero external protrusion.
    """
    parts = []
    # Span upper arch where overhang > 35 deg (angle from +Z: +/-55 deg)
    half_ang = math.radians(52.0)
    x_span = min((r - z_gap) * math.sin(half_ang), r - side_gap)
    z_leg_top = cz + math.sqrt(max((r - z_gap) ** 2 - x_span ** 2, 0.0))
    if z_floor is None:
        # Bottom sits on circular bore floor at +/- (x_span - wall/2)
        z_bot_outer = cz - math.sqrt(max(r * r - x_span * x_span, 0.0))
        z_bot = z_bot_outer + z_gap
    else:
        z_bot = z_floor + z_gap

    # Outer arch points (left leg -> upper arc -> right leg)
    angs = np.linspace(math.pi - (math.pi / 2 - half_ang), (math.pi / 2 - half_ang), n_arc)
    outer_pts = [(cx - x_span, z_bot)]
    for a in angs:
        outer_pts.append((cx + (r - z_gap) * math.cos(a), cz + (r - z_gap) * math.sin(a)))
    outer_pts.append((cx + x_span, z_bot))

    # Inner hollow cavity with 45-deg V-roof so the plug itself prints 100% support-free
    x_in = max(x_span - wall, 0.4)
    z_crown_in = cz + (r - z_gap) - crown_wall
    z_v_base = max(z_bot + 0.6, z_crown_in - x_in)  # 45-deg slope: dz == dx
    if x_in > 0.6 and z_v_base < z_crown_in - 0.3:
        inner_pts = [
            (cx + x_in, z_bot),
            (cx + x_in, z_v_base),
            (cx, z_crown_in),
            (cx - x_in, z_v_base),
            (cx - x_in, z_bot),
        ]
        pts = outer_pts + inner_pts
    else:
        pts = outer_pts

    shell = _extrude_xz_polygon(pts, y0, y1)
    if shell is not None:
        parts.append(shell)

    # Flush front grip crossbar (recessed 0.15 mm inside y1, connects left & right legs for pliers grip)
    if x_in > 0.6:
        z_bar0 = z_bot + 1.0
        z_bar1 = min(z_bar0 + 1.6, z_v_base - 0.4)
        if z_bar1 > z_bar0 + 0.6:
            bar = _box_mesh(cx - x_span + 0.1, cx + x_span - 0.1, y1 - 1.2, y1 - 0.15, z_bar0, z_bar1)
            if bar is not None:
                parts.append(bar)

    # Perforated breakaway zipper tacks (top crown + bottom feet) every `tack_pitch` mm
    length = abs(y1 - y0)
    n_tacks = max(2, int(round(length / tack_pitch)) + 1)
    ys = np.linspace(y0 + tack_w * 0.7, y1 - tack_w * 0.7, n_tacks)
    for yt in ys:
        # Top center + flanking crown tacks crossing the 0.20 mm Z-gap
        for ang_deg in (-30.0, 0.0, 30.0):
            if r < 8.0 and ang_deg != 0.0:
                continue
            rad = math.radians(90.0 + ang_deg)
            tx = cx + (r - z_gap * 0.5) * math.cos(rad)
            tz0 = cz + (r - z_gap - 0.15) * math.sin(rad)
            tz1 = cz + (r + 0.08) * math.sin(rad)
            t = _box_mesh(tx - tack_w * 0.5, tx + tack_w * 0.5, yt - tack_w * 0.5, yt + tack_w * 0.5, tz0, tz1)
            if t is not None:
                parts.append(t)
        # Bottom foot tacks under left & right legs
        for sgn in (-1.0, 1.0):
            fx = cx + sgn * (x_span - wall * 0.5)
            fz0 = (z_floor - 0.05) if z_floor is not None else (cz - math.sqrt(max(r * r - (fx - cx) ** 2, 0.0)) - 0.05)
            t = _box_mesh(fx - tack_w * 0.5, fx + tack_w * 0.5, yt - tack_w * 0.5, yt + tack_w * 0.5, fz0, z_bot + 0.15)
            if t is not None:
                parts.append(t)

    return trimesh.util.concatenate(parts)


def build_r46b_hole_zippers() -> tuple[trimesh.Trimesh, list[tuple[float, float, float, float, float, float]]]:
    """Build R46B tear-off hole zipper plugs + small M3 bridge-only blocker boxes."""
    SCREW_X, SCREW_Z = 180.0, 180.50
    plugs = [
        # 1) KP08 main arch cavity (r=13.8, flat pedestal floor Z=165.40, Y=-258.3..-245.65)
        build_arch_zipper_plug_y(
            cx=SCREW_X, cz=SCREW_Z, r=13.8, y0=-258.3, y1=-245.65,
            z_floor=165.40, wall=0.90, crown_wall=0.70, z_gap=0.20, side_gap=0.40, tack_w=0.50, tack_pitch=3.0,
        ),
        # 2) KP08 front collar lip (r=6.8, Y=-245.8..-245.15, stands on pedestal floor Z=165.40? No, floor is 173.70)
        build_arch_zipper_plug_y(
            cx=SCREW_X, cz=SCREW_Z, r=6.8, y0=-245.80, y1=-245.15,
            z_floor=None, wall=0.70, crown_wall=0.55, z_gap=0.20, side_gap=0.35, tack_w=0.45, tack_pitch=2.0,
        ),
        # 3) Bulkhead Ø23.0 mm motor-boss bore (r=11.5, Y=-295.3..-291.7)
        build_arch_zipper_plug_y(
            cx=SCREW_X, cz=SCREW_Z, r=11.5, y0=-295.3, y1=-291.7,
            z_floor=None, wall=0.80, crown_wall=0.60, z_gap=0.20, side_gap=0.35, tack_w=0.45, tack_pitch=2.5,
        ),
    ]
    # 4) Left & right KP08 foot-pocket ceiling zipper strips (X=153.2..165.0 & 195.0..206.8, Z=165.40..170.80)
    for fx0, fx1 in ((SCREW_X - 26.8, SCREW_X - 15.0), (SCREW_X + 15.0, SCREW_X + 26.8)):
        z0, z1 = 165.40 + 0.20, 170.80 - 0.20
        y0, y1 = -258.1, -245.9
        # Twin 0.8 mm vertical walls + top 0.6 mm bridge cap (leaves M5 hole at X=159/201 clear in the middle!)
        xm = 0.5 * (fx0 + fx1)
        for wx0, wx1 in ((fx0, fx0 + 0.8), (fx1 - 0.8, fx1)):
            plugs.append(_box_mesh(wx0, wx1, y0, y1, z0, z1))
        plugs.append(_box_mesh(fx0, fx1, y0, y1, z1 - 0.6, z1))
        for yt in np.linspace(y0 + 0.5, y1 - 0.5, 5):
            for tx in (fx0 + 0.4, xm, fx1 - 0.4):
                plugs.append(_box_mesh(tx - 0.25, tx + 0.25, yt - 0.25, yt + 0.25, z1 - 0.1, 170.88))
            for tx in (fx0 + 0.4, fx1 - 0.4):
                plugs.append(_box_mesh(tx - 0.25, tx + 0.25, yt - 0.25, yt + 0.25, 165.35, z0 + 0.1))

    # Small horizontal M3 seam holes (Ø2.9 mm at X=149.25 & 210.75, Z=194.0, Y=-255.5..-245.05) -> Bridge-Only Blocker (#4)
    # Plus the KP08 arch/collar/foot pocket ceilings covered by the tear-off zippers
    blocker_boxes = [
        (149.25 - 2.2, 149.25 + 2.2, -256.0, -244.8, 194.0 - 0.5, 194.0 + 2.2),
        (210.75 - 2.2, 210.75 + 2.2, -256.0, -244.8, 194.0 - 0.5, 194.0 + 2.2),
        (SCREW_X - 14.5, SCREW_X + 14.5, -259.0, -244.8, 180.5, 195.0),
        (SCREW_X - 28.0, SCREW_X + 28.0, -259.0, -245.0, 170.2, 171.3),
    ]
    return trimesh.util.concatenate(plugs), blocker_boxes


def _c_ring_zipper(
    cx: float, cy: float, r_in: float, r_out: float, z_floor: float, z_ceil: float,
    z_gap: float = 0.20, slit_deg: float = 22.0, n_seg: int = 28, n_tacks: int = 8, tack_w: float = 0.50,
) -> trimesh.Trimesh:
    """Perforated hollow C-ring sleeve (with vertical peel slit) standing between z_floor and z_ceil."""
    from shapely.geometry import Polygon
    z0, z1 = z_floor + z_gap, z_ceil - z_gap
    a0 = math.radians(slit_deg * 0.5)
    a1 = math.radians(360.0 - slit_deg * 0.5)
    angs = np.linspace(a0, a1, n_seg)
    pts = [(cx + r_out * math.cos(a), cy + r_out * math.sin(a)) for a in angs] + [
        (cx + r_in * math.cos(a), cy + r_in * math.sin(a)) for a in angs[::-1]
    ]
    poly = Polygon(pts)
    shell = trimesh.creation.extrude_polygon(poly, height=z1 - z0)
    shell.apply_translation([0.0, 0.0, z0])
    parts = [shell]
    rm = 0.5 * (r_in + r_out)
    for a in np.linspace(a0 + 0.15, a1 - 0.15, n_tacks):
        tx, ty = cx + rm * math.cos(a), cy + rm * math.sin(a)
        parts.append(_box_mesh(tx - tack_w * 0.5, tx + tack_w * 0.5, ty - tack_w * 0.5, ty + tack_w * 0.5, z1 - 0.10, z_ceil + 0.08))
        parts.append(_box_mesh(tx - tack_w * 0.5, tx + tack_w * 0.5, ty - tack_w * 0.5, ty + tack_w * 0.5, z_floor - 0.08, z0 + 0.10))
    return trimesh.util.concatenate(parts)


def build_p04_zippers() -> tuple[trimesh.Trimesh, list[tuple[float, float, float, float, float, float]]]:
    """Build P04 tear-off zippers (center axle-cone C-ring + twin cheek zipper walls) + M3 hole bridge blockers."""
    parts = [
        # 1) Center C-ring zipper sleeve standing on bottom bearing collar (Z=10.50) supporting 45-deg axle cone tip (Z=23.50)
        _c_ring_zipper(cx=0.0, cy=0.0, r_in=4.6, r_out=5.6, z_floor=10.50, z_ceil=23.50, z_gap=0.20, slit_deg=25.0, n_tacks=8),
    ]
    # 2) Twin slim perforated zipper walls on the flat base plate (Z=4.50) supporting both P01-sweep cheek ledges (Z=36.50)
    x0, x1 = -18.0, 1.4
    z_floor, z_ceil, z_gap = 4.50, 36.50, 0.20
    z0, z1 = z_floor + z_gap, z_ceil - z_gap
    for sgn in (-1.0, 1.0):
        # Main thin 0.90 mm zipper spine directly under the Z=36.50 inner cheek edge (Y = ±14.2..±15.1)
        y_in = sgn * 14.15
        y_out = sgn * 15.05
        parts.append(_box_mesh(x0, x1, min(y_in, y_out), max(y_in, y_out), z0, z1))
        # Two small perpendicular stabilizer fins (0.9 mm wide, 3.0 mm out along Y) so the tall 31.6 mm wall never wobbles
        for xf in (x0 + 2.5, x1 - 2.5):
            y_stab = sgn * 17.8
            parts.append(_box_mesh(xf - 0.45, xf + 0.45, min(y_in, y_stab), max(y_in, y_stab), z0, z0 + 10.0))
        # Perforated top & bottom zipper teeth every ~3.0 mm along X
        ym = 0.5 * (y_in + y_out)
        for xt in np.linspace(x0 + 0.6, x1 - 0.6, 7):
            parts.append(_box_mesh(xt - 0.25, xt + 0.25, ym - 0.25, ym + 0.25, z1 - 0.10, z_ceil + 0.10))
            parts.append(_box_mesh(xt - 0.25, xt + 0.25, ym - 0.25, ym + 0.25, z_floor - 0.08, z0 + 0.10))

    blocker_boxes = [
        # 2x Ø3.3 mm horizontal M3 servo mounting holes (X=-55.0, Y=±13..±19.5, Z=50..54.5) -> Bridge-Only Blocker (#4)
        (-57.5, -52.5, -19.5, 19.5, 50.0, 54.5),
        # Center axle cone tip covered by the C-ring sleeve (X=-8..+8, Y=-8..+8, Z=22.5..26.5)
        (-8.0, 8.0, -8.0, 8.0, 22.5, 26.5),
        # Twin cheek ledges covered by the slim zipper walls (X=-19..+3, Y=±13..±19.5, Z=35.5..41.0)
        (-19.0, 3.0, -19.5, -13.0, 35.5, 41.0),
        (-19.0, 3.0, 13.0, 19.5, 35.5, 41.0),
        # Small back wire-boot notch gable (X=-77..-69, Y=-6..+6, Z=22..28)
        (-77.0, -69.0, -6.0, 6.0, 22.0, 28.0),
    ]
    return trimesh.util.concatenate(parts), blocker_boxes


def build_p08_zippers():
    """P08: Bridge-only blockers (#4) on the Ø3.4 mm horizontal M3 screw hole + 2.5 mm side-entry M3 nut slot."""
    return None, [
        (-11.0, 3.0, 17.0, 27.0, -28.0, -24.0),
        (-6.0, 7.0, 12.0, 25.0, -41.5, -38.0),
    ]


def build_p03_zippers():
    """P03: Bridge-only blockers (#4) on the 3x Ø6.0 mm vertical M3 counterbore shelves."""
    return None, [
        (28.0, 38.0, -20.0, -10.0, 5.5, 8.5),
        (68.0, 77.0, -32.0, -14.0, 1.5, 4.5),
    ]


def build_r44_fk_zippers():
    """R44-FK: Bridge-only blockers (#4) on all 12x Ø2.9 mm horizontal M3 perimeter skirt screw holes (Z=173.0)."""
    return None, [
        (89.5, 98.5, -245.5, -69.5, 172.8, 175.0),
        (261.5, 270.5, -245.5, -69.5, 172.8, 175.0),
        (89.5, 270.5, -245.5, -236.5, 172.8, 175.0),
        (89.5, 270.5, -78.5, -69.5, 172.8, 175.0),
    ]


def build_r53_zippers():
    """R53: 2x perforated C-ring sleeves inside Ø10.2 mm KP08 M5 nut pockets + #4 blockers on M2/M3 counterbores."""
    SCREW_X = 180.0
    kp_yc = -252.0
    rings = [
        _c_ring_zipper(cx=bx, cy=kp_yc, r_in=3.7, r_out=4.6, z_floor=152.0, z_ceil=155.80,
                       z_gap=0.20, slit_deg=30.0, n_seg=24, n_tacks=6, tack_w=0.45)
        for bx in (SCREW_X - 21.0, SCREW_X + 21.0)
    ]
    blockers = [
        # 2x M5 KP08 nut pockets covered by C-rings
        (SCREW_X - 27.0, SCREW_X - 15.0, kp_yc - 6.0, kp_yc + 6.0, 155.2, 156.4),
        (SCREW_X + 15.0, SCREW_X + 27.0, kp_yc - 6.0, kp_yc + 6.0, 155.2, 156.4),
        # 2x M2 Home switch counterbores (Y=-225.4, Z=164.2)
        (146.0, 162.0, -228.5, -222.0, 163.5, 164.8),
        # 2x M3 front counterbores (Y=-234.5, Z=158.3)
        (SCREW_X - 25.0, SCREW_X - 17.0, -238.5, -230.5, 157.6, 159.0),
        (SCREW_X + 17.0, SCREW_X + 25.0, -238.5, -230.5, 157.6, 159.0),
        # 2x M3 rear counterbores (Y=-275.0, Z=155.1)
        (SCREW_X - 25.0, SCREW_X - 17.0, -279.0, -271.0, 154.4, 155.8),
        (SCREW_X + 17.0, SCREW_X + 25.0, -279.0, -271.0, 154.4, 155.8),
    ]
    return trimesh.util.concatenate(rings), blockers


def _cross_pillar_zipper(cx: float, cy: float, span: float, z_floor: float, z_ceil: float,
                         wall: float = 0.90, z_gap: float = 0.20, tack_w: float = 0.50,
                         bed_z: float | None = None) -> trimesh.Trimesh:
    """Slim + shaped perforated zipper pillar (zero wobble even when tall, snaps cleanly off at top/bottom)."""
    on_bed = (bed_z is not None and abs(z_floor - bed_z) < 0.05)
    z0 = z_floor if on_bed else (z_floor + z_gap)
    z1 = z_ceil - z_gap
    hs, hw = span * 0.5, wall * 0.5
    parts = [
        _box_mesh(cx - hs, cx + hs, cy - hw, cy + hw, z0, z1),
        _box_mesh(cx - hw, cx + hw, cy - hs, cy + hs, z0, z1),
        # Top perforated tacks
        _box_mesh(cx - tack_w * 0.5, cx + tack_w * 0.5, cy - tack_w * 0.5, cy + tack_w * 0.5, z1 - 0.1, z_ceil + 0.08),
    ]
    for dx, dy in ((-hs + 0.5, 0), (hs - 0.5, 0), (0, -hs + 0.5), (0, hs - 0.5)):
        parts.append(_box_mesh(cx + dx - tack_w * 0.5, cx + dx + tack_w * 0.5,
                               cy + dy - tack_w * 0.5, cy + dy + tack_w * 0.5, z1 - 0.1, z_ceil + 0.08))
    if not on_bed:
        for dx, dy in ((0, 0), (-hs + 0.5, 0), (hs - 0.5, 0), (0, -hs + 0.5), (0, hs - 0.5)):
            parts.append(_box_mesh(cx + dx - tack_w * 0.5, cx + dx + tack_w * 0.5,
                                   cy + dy - tack_w * 0.5, cy + dy + tack_w * 0.5, z_floor - 0.08, z0 + 0.1))
    return trimesh.util.concatenate([p for p in parts if p is not None])


def _arc_zipper(cx: float, cy: float, r_in: float, r_out: float, a_deg0: float, a_deg1: float,
                z_floor: float, z_ceil: float, z_gap: float = 0.20, n_seg: int = 24,
                n_tacks: int = 10, tack_w: float = 0.50, bed_z: float | None = None) -> trimesh.Trimesh:
    """Curved perforated C-arc wall supporting a circular rim."""
    from shapely.geometry import Polygon
    on_bed = (bed_z is not None and abs(z_floor - bed_z) < 0.05)
    z0 = z_floor if on_bed else (z_floor + z_gap)
    z1 = z_ceil - z_gap
    angs = np.linspace(math.radians(a_deg0), math.radians(a_deg1), n_seg)
    pts = [(cx + r_out * math.cos(a), cy + r_out * math.sin(a)) for a in angs] + [
        (cx + r_in * math.cos(a), cy + r_in * math.sin(a)) for a in angs[::-1]
    ]
    shell = trimesh.creation.extrude_polygon(Polygon(pts), height=z1 - z0)
    shell.apply_translation([0.0, 0.0, z0])
    parts = [shell]
    rm = 0.5 * (r_in + r_out)
    for a in np.linspace(math.radians(a_deg0 + 4), math.radians(a_deg1 - 4), n_tacks):
        tx, ty = cx + rm * math.cos(a), cy + rm * math.sin(a)
        parts.append(_box_mesh(tx - tack_w * 0.5, tx + tack_w * 0.5, ty - tack_w * 0.5, ty + tack_w * 0.5, z1 - 0.1, z_ceil + 0.08))
        if not on_bed:
            parts.append(_box_mesh(tx - tack_w * 0.5, tx + tack_w * 0.5, ty - tack_w * 0.5, ty + tack_w * 0.5, z_floor - 0.08, z0 + 0.1))
    return trimesh.util.concatenate(parts)


def _ray_floor(part: trimesh.Trimesh, pts_xy: list[tuple[float, float]], z_ceil: float, bed_z: float) -> float:
    """Find highest surface of `part` strictly below `z_ceil - 0.8` across `pts_xy` (or `bed_z` if clear)."""
    orig = np.array([[x, y, z_ceil - 0.5] for x, y in pts_xy], dtype=float)
    dirs = np.tile([0.0, 0.0, -1.0], (len(orig), 1))
    locs, _, _ = part.ray.intersects_location(orig, dirs)
    if len(locs) == 0:
        return bed_z
    hits = locs[:, 2]
    hits = hits[hits < z_ceil - 0.8]
    return float(max(bed_z, hits.max())) if len(hits) else bed_z


def _safe_pillar(part: trimesh.Trimesh, cx: float, cy: float, span: float, z_ceil: float,
                 bed_z: float, wall: float = 0.90) -> trimesh.Trimesh | None:
    hs = span * 0.5 + 0.35
    pts = [(cx, cy), (cx - hs, cy), (cx + hs, cy), (cx, cy - hs), (cx, cy + hs),
           (cx - hs, cy - hs), (cx + hs, cy + hs), (cx - hs, cy + hs), (cx + hs, cy - hs)]
    zf = _ray_floor(part, pts, z_ceil, bed_z)
    if z_ceil - zf < 1.2:
        return None
    return _cross_pillar_zipper(cx, cy, span, zf, z_ceil, wall=wall, bed_z=bed_z)


def build_p02_zippers():
    """P02: Back wall is now flush at Y=39.45 (0 back support needed!); only 3 slim ear zipper columns + #4 M3 hole blockers."""
    p2 = trimesh.load(os.path.join(VC.MESH_DIR, "after", "P02.stl"), force="mesh")
    bed = -8.38
    parts = [
        _safe_pillar(p2, 33.5, 25.5, 2.8, 71.0, bed),
        _safe_pillar(p2, 33.0, 21.0, 2.8, 51.5, bed),
        _safe_pillar(p2, 71.2, 25.5, 2.8, 55.0, bed),
    ]
    parts = [p for p in parts if p is not None]
    blockers = [
        # Ear overhangs covered by the 3 slim zipper columns
        (30.0, 75.0, 13.0, 40.0, 40.5, 56.0),
        (30.0, 38.0, 22.0, 29.0, 69.5, 72.5),
        # All horizontal M3 bolt holes (Ø3.4 mm) including bottom-right M3 hole (Z~7.6) -> Bridge-Only Blockers (#4)
        (29.0, 79.5, 11.5, 30.0, -5.5, 9.5),
        (72.0, 79.5, 11.5, 21.0, 31.5, 41.5),
        (29.0, 79.5, 22.0, 30.0, 58.0, 62.5),
        (29.0, 79.5, 22.0, 30.0, 74.0, 78.0),
    ]
    return trimesh.util.concatenate(parts), blockers


def build_p01_zippers():
    """P01: Full-perimeter 5.2 mm PETG-safe base zipper tray + concentric 40T gear & upper-ring C-rings + arm/clamp zippers."""
    p1 = trimesh.load(os.path.join(VC.MESH_DIR, "after", "P01.stl"), force="mesh")
    bed = -8.38
    parts = []
    # 1) Base-plate bottom (Z=3.00): full-height outer perimeter walls flush with ALL outer edges
    #    (X=-26.0..+37.0 for Y=-26.0..+6.8, and X=-26.0..+32.5 for Y=+6.8..+26.0 clearing the X>=33.3 carriage wall!)
    #    + dense ~5.2 mm pitch internal zipper ribs (<=4.3 mm clear PETG bridge span)
    x0_b, x1_hi, x1_lo = -25.55, 32.50, 36.55
    y0_b, y1_b, y_step = -25.55, 25.55, 6.60
    z0_b, z1_b = bed, 3.00 - 0.20
    # Main X-ribs across X=-25.55..+32.50, Y=-25.55..+25.55 (12 ribs -> 5.28 mm pitch)
    for xr in np.linspace(x0_b, x1_hi, 12):
        parts.append(_box_mesh(xr - 0.45, xr + 0.45, y0_b, y1_b, z0_b, z1_b))
        for yt in np.linspace(y0_b + 0.6, y1_b - 0.6, 14):
            parts.append(_box_mesh(xr - 0.25, xr + 0.25, yt - 0.25, yt + 0.25, z1_b - 0.1, 3.08))
    # Right-wing outer edge wall at X=+36.55 (outer face flush at X=37.00!) for Y=-25.55..+6.60
    parts.append(_box_mesh(x1_lo - 0.45, x1_lo + 0.45, y0_b, y_step, z0_b, z1_b))
    for yt in np.linspace(y0_b + 0.6, y_step - 0.6, 10):
        parts.append(_box_mesh(x1_lo - 0.25, x1_lo + 0.25, yt - 0.25, yt + 0.25, z1_b - 0.1, 3.08))
    # Full-height -Y outer perimeter wall (Y=-25.55, flush at -26.00!) spanning ALL the way to X=+36.55
    parts.append(_box_mesh(x0_b - 0.45, x1_lo + 0.45, y0_b - 0.45, y0_b + 0.45, z0_b, z1_b))
    for xt in np.linspace(x0_b + 1.5, x1_lo - 1.5, 18):
        parts.append(_box_mesh(xt - 0.25, xt + 0.25, y0_b - 0.25, y0_b + 0.25, z1_b - 0.1, 3.08))
    # Full-height +Y outer perimeter wall (Y=+25.55, flush at +26.00!) across X=-25.55..+32.50
    parts.append(_box_mesh(x0_b - 0.45, x1_hi + 0.45, y1_b - 0.45, y1_b + 0.45, z0_b, z1_b))
    for xt in np.linspace(x0_b + 1.5, x1_hi - 1.5, 16):
        parts.append(_box_mesh(xt - 0.25, xt + 0.25, y1_b - 0.25, y1_b + 0.25, z1_b - 0.1, 3.08))
    # Short step-tie wall at Y=+6.60 connecting X=32.50 to X=36.55 right in front of the carriage wall
    parts.append(_box_mesh(x1_hi, x1_lo + 0.45, y_step - 0.45, y_step + 0.45, z0_b, z1_b))
    parts.append(_box_mesh(0.5 * (x1_hi + x1_lo) - 0.25, 0.5 * (x1_hi + x1_lo) + 0.25, y_step - 0.25, y_step + 0.25, z1_b - 0.1, 3.08))

    # 2) Two concentric perforated C-ring sleeves between base plate top (Z=8.50) and 40T gear bottom (Z=18.00)
    #    Inner C-ring (R=16.8..17.7) clears the central R=15.5 hub;
    #    Outer C-ring (R=22.5..23.4) + 45-deg outward flare to R=25.9 with 5-deg peel slit rotated 4.5 deg into a tooth VALLEY!
    parts.append(_c_ring_zipper(0.0, 0.0, 16.8, 17.7, 8.50, 18.00, z_gap=0.20, slit_deg=25.0, n_seg=32, n_tacks=12))
    c_out = _c_ring_zipper(0.0, 0.0, 22.5, 23.4, 8.50, 18.00, z_gap=0.20, slit_deg=5.0, n_seg=48, n_tacks=20)
    c_out.apply_transform(trimesh.transformations.rotation_matrix(math.radians(4.5), [0, 0, 1]))
    parts.append(c_out)
    # Self-supporting 45-deg stepped flare rings (Z=15.0..17.8) carrying all 40 tooth tips out to R=25.9 (slit centered at +4.5 deg valley!)
    from shapely.geometry import Polygon as _Poly
    a_fl = np.linspace(math.radians(4.5 + 2.5), math.radians(4.5 + 357.5), 56)
    for z_lo, r_i, r_o in ((15.0, 22.5, 24.3), (15.9, 23.4, 25.1), (16.8, 24.2, 25.9)):
        pts_fl = [(r_o * math.cos(a), r_o * math.sin(a)) for a in a_fl] + [
            (r_i * math.cos(a), r_i * math.sin(a)) for a in a_fl[::-1]
        ]
        fl = trimesh.creation.extrude_polygon(_Poly(pts_fl), height=17.80 - z_lo)
        fl.apply_translation([0.0, 0.0, z_lo])
        parts.append(fl)
    # 40 tiny 0.45 mm breakaway tacks at R=25.4 (one directly under every single 40T gear tooth at 0, 9, 18, ... deg!)
    for k_t in range(40):
        ang = math.radians(k_t * 9.0)
        tx, ty = 25.4 * math.cos(ang), 25.4 * math.sin(ang)
        parts.append(_box_mesh(tx - 0.22, tx + 0.22, ty - 0.22, ty + 0.22, 17.70, 18.08))

    # 3) Single perforated C-ring sleeve between 40T gear hub top (Z=27.00) and upper axle ring (Z=61.00)
    #    + self-supporting 45-deg outward flare (Z=56.2..60.8) out to R=14.6 so the OUTERMOST blue perimeter (R=14.5) sits solidly on support!
    parts.append(_c_ring_zipper(0.0, 0.0, 9.4, 10.3, 27.00, 61.00, z_gap=0.20, slit_deg=22.0, n_seg=32, n_tacks=12))
    a_up = np.linspace(math.radians(22.0), math.radians(338.0), 40)
    for z_lo, r_i, r_o in ((56.2, 9.4, 11.4), (57.3, 10.3, 12.5), (58.4, 11.4, 13.6), (59.5, 12.5, 14.6)):
        pts_u = [(r_o * math.cos(a), r_o * math.sin(a)) for a in a_up] + [
            (r_i * math.cos(a), r_i * math.sin(a)) for a in a_up[::-1]
        ]
        uf = trimesh.creation.extrude_polygon(_Poly(pts_u), height=60.80 - z_lo)
        uf.apply_translation([0.0, 0.0, z_lo])
        parts.append(uf)
    for k_u in range(18):
        ang = math.radians(k_u * 20.0 + 10.0)
        if abs(((math.degrees(ang) + 180) % 360) - 180) < 24.0:
            continue
        tx, ty = 14.0 * math.cos(ang), 14.0 * math.sin(ang)
        parts.append(_box_mesh(tx - 0.22, tx + 0.22, ty - 0.22, ty + 0.22, 60.70, 61.08))

    # 4) Raycast-safe arm & motor-clamp underside zipper pillars (zero clipping!)
    for cx, cy, sp, zc in (
        (14.0, 10.5, 3.2, 47.8),
        (43.0, 18.0, 3.2, 39.8),
        (52.5, 19.5, 3.2, 39.8),
        (62.0, 18.0, 3.2, 39.8),
        (71.2, 22.5, 3.0, 54.0),
    ):
        pil = _safe_pillar(p1, cx, cy, sp, zc, bed)
        if pil is not None:
            parts.append(pil)

    # 5) Perforated Arch Zipper Plugs inside P01's front-wall Ø13.0 mm motor-boss counterbore + Ø8.0 mm shaft bore (X=52.5, Z=5.5)
    parts.append(build_arch_zipper_plug_y(
        cx=52.5, cz=5.5, r=6.3, y0=11.00, y1=12.70,
        z_floor=None, wall=0.70, crown_wall=0.55, z_gap=0.20, side_gap=0.35, tack_w=0.45, tack_pitch=1.8,
    ))
    parts.append(build_arch_zipper_plug_y(
        cx=52.5, cz=5.5, r=4.0, y0=10.25, y1=10.95,
        z_floor=None, wall=0.60, crown_wall=0.50, z_gap=0.20, side_gap=0.35, tack_w=0.45, tack_pitch=1.5,
    ))

    blockers = [
        # Full base plate bottom (Z=3.0) + 4 corner V-wheel counterbores (Z=5.8) strictly matching our full-perimeter tray
        (-26.5, 37.2, -26.5, 7.2, 2.0, 6.4),
        (-26.5, 33.2, 7.0, 26.5, 2.0, 6.4),
        # 40T gear underside + upper axle ring strictly covered by our 45-deg flared outer C-rings
        (-26.8, 26.8, -26.8, 26.8, 15.0, 19.5),
        (-15.2, 15.2, -15.2, 15.2, 59.5, 62.5),
        # Self-supporting 45-deg motor-can chamfer cone (already printed support-free in PETG)
        (37.0, 68.0, 6.0, 23.5, 38.0, 43.2),
        # Small M3 horizontal screw holes & slots across P01 -> Bridge-Only Blockers (#4)
        # (NOTE: concave arm tip at Z=47.8 is intentionally NOT over-blocked so Orca catches any uncovered curved edge!)
        (29.0, 79.0, 6.0, 25.0, -3.0, 14.0),
        (29.0, 79.0, 6.0, 25.0, 15.5, 31.0),
        (29.0, 79.0, 20.0, 25.0, 58.0, 78.0),
    ]
    return trimesh.util.concatenate(parts), blockers


def apply_part(part: str, builder_fn, n_inserts: int):
    tear_mesh, blocker_boxes = builder_fn()
    tf = os.path.join(VC.MESH_DIR, "supports", f"{part}_after_tearoff.stl")
    if tear_mesh is not None:
        tear_mesh.export(tf)
        print(f"[{part}] Wrote tear-off zippers -> {tf} ({len(tear_mesh.faces)} tris, {tear_mesh.volume:.1f} mm^3)")
    elif os.path.isfile(tf):
        os.remove(tf)

    after_stl = os.path.join(VC.MESH_DIR, "after", f"{part}.stl")
    R = np.eye(3)
    t = np.zeros(3)
    U = trimesh.load(after_stl, force="mesh")
    V2, F2 = trimesh.remesh.subdivide_to_size(U.vertices, U.faces, max_edge=2.5, max_iter=12)
    U = trimesh.Trimesh(V2, F2, process=False)
    c = U.triangles_center
    nz = U.face_normals[:, 2]

    covered = np.zeros(len(U.faces), dtype=bool)
    if tear_mesh is not None:
        from scipy.spatial import cKDTree
        # Strict proximity to actual zipper top surfaces (<= 1.4 mm XY, <= 0.7 mm Z) so uncovered outer edges are NEVER silently blocked!
        top_mask = tear_mesh.face_normals[:, 2] > 0.5
        top_pts = tear_mesh.triangles_center[top_mask] if top_mask.any() else tear_mesh.vertices
        d, _ = cKDTree(top_pts * [1.0, 1.0, 2.5]).query(c * [1.0, 1.0, 2.5] - [0.0, 0.0, 0.5])
        covered |= (nz < -0.2) & (d <= 1.6)
    for x0, x1, y0, y1, z0, z1 in blocker_boxes:
        in_box = (
            (c[:, 0] >= x0) & (c[:, 0] <= x1) &
            (c[:, 1] >= y0) & (c[:, 1] <= y1) &
            (c[:, 2] >= z0) & (c[:, 2] <= z1)
        )
        covered |= (nz < -0.2) & in_box

    paint = np.where(covered, "8", "")
    extra = (
        [(tear_mesh.vertices, tear_mesh.faces, f"{part} tear-off zippers (peel off)",
          np.full(len(tear_mesh.faces), "8"))]
        if tear_mesh is not None else None
    )
    os.makedirs(VC.PRINT_DIR, exist_ok=True)
    p3 = os.path.join(VC.PRINT_DIR, f"{part}.3mf")
    VC._write_3mf(p3, U.vertices, U.faces, R, t, part, extra, paint=paint, support_on=True)
    print(f"[{part}] Wrote {p3} (blocked faces: {int(covered.sum())})")

    tree_stl = os.path.join(VC.MESH_DIR, "supports", f"{part}_after_tree.stl")
    norm_stl = os.path.join(VC.MESH_DIR, "supports", f"{part}_after_normal.stl")
    resid_stl = os.path.join(VC.MESH_DIR, "supports", f"{part}_after_residual.stl")
    tree_m = slice_3mf_supports(p3, after_stl, "tree(auto)", tree_stl)
    norm_m = slice_3mf_supports(p3, after_stl, "normal(auto)", norm_stl)
    shutil.copy2(tree_stl, resid_stl)
    print(f"[{part}] Orca .3mf slice -> Tree: {tree_m} | Normal: {norm_m}")

    mpath = os.path.join(VC.MESH_DIR, "metrics.json")
    with open(mpath) as f:
        metrics = json.load(f)
    if part in metrics:
        base_model_g = float(metrics[part].get("before_orca", {}).get("tree", {}).get("model_g", tree_m["model_g"]))
        base_tree_g = float(metrics[part].get("before_orca", {}).get("tree", {}).get("support_g", 0.0))
        metrics[part]["after_orca"] = {"tree": tree_m, "normal": norm_m}
        if tear_mesh is not None:
            metrics[part]["tearoff"] = {
                "tear_g": round(max(0.0, float(tree_m["model_g"]) - base_model_g), 2),
                "orca_tree_g": base_tree_g,
                "residual_uncovered_g": float(tree_m["support_g"]),
                "hole_inserts": n_inserts,
                "zones": 0,
                "saved": True,
            }
        else:
            metrics[part].pop("tearoff", None)
        with open(mpath, "w") as f:
            json.dump(metrics, f, indent=2)
        print(f"[{part}] Updated {mpath}")

    fpath = os.path.join(VC.MESH_DIR, "features", f"{part}.json")
    if os.path.isfile(fpath):
        with open(fpath) as f:
            reg = json.load(f)
        reg["possible"] = []
        if tear_mesh is not None:
            reg["removable"] = [{
                "id": "S1",
                "title": f"Perforated tear-off zippers ({n_inserts} inserts, {metrics[part]['tearoff']['tear_g']} g) + hole blockers -> {tree_m['support_g']} g Orca tree support",
                "details": {
                    "file": f"support_opt/meshes/supports/{part}_after_tearoff.stl",
                    "sliced": metrics[part]["tearoff"],
                    "print": f"Print support_opt/print/{part}.3mf (hybrid: blockers painted on covered roofs + small holes)",
                    "remove": "Pinch & twist off with needle-nose pliers; never part of models/",
                },
                "ops": [],
            }]
        else:
            reg["removable"] = [{
                "id": "S1",
                "title": f"Small-hole bridge blockers in print/{part}.3mf -> {tree_m['support_g']} g Orca tree support (0 g tear-off plastic)",
                "details": {"print": f"Print support_opt/print/{part}.3mf"},
                "ops": [],
            }]
        with open(fpath, "w") as f:
            json.dump(reg, f, indent=2)
        print(f"[{part}] Cleaned stale possible fills in {fpath}")


def audit_gcode_overhangs(gcode_path: str, warn_mm: float = 12.0) -> dict:
    """Parse ;TYPE:Overhang wall chains in OrcaSlicer G-code to flag long unsupported outer perimeters."""
    in_ov = False
    cur_z = 0.0
    x = y = None
    chain_len = 0.0
    max_len = 0.0
    long_chains = []
    with open(gcode_path, "r", errors="ignore") as f:
        for line in f:
            if line.startswith(";TYPE:"):
                if in_ov and chain_len > 0.1:
                    max_len = max(max_len, chain_len)
                    if chain_len >= warn_mm:
                        long_chains.append((round(cur_z, 2), round(chain_len, 1)))
                in_ov = line.startswith(";TYPE:Overhang wall")
                chain_len = 0.0
                continue
            if line.startswith(("G0 ", "G1 ")):
                nx, ny, nz, has_e = x, y, cur_z, False
                for tok in line.split()[1:]:
                    if tok.startswith(";"):
                        break
                    k, v = tok[0], tok[1:]
                    if k == "X":
                        nx = float(v)
                    elif k == "Y":
                        ny = float(v)
                    elif k == "Z":
                        nz = float(v)
                    elif k == "E":
                        has_e = float(v) > 0
                cur_z = nz
                if in_ov and has_e and x is not None and y is not None and nx is not None and ny is not None:
                    chain_len += math.hypot(nx - x, ny - y)
                elif in_ov and not has_e and chain_len > 0.1:
                    max_len = max(max_len, chain_len)
                    if chain_len >= warn_mm:
                        long_chains.append((round(cur_z, 2), round(chain_len, 1)))
                    chain_len = 0.0
                x, y = nx, ny
    if in_ov and chain_len > 0.1:
        max_len = max(max_len, chain_len)
        if chain_len >= warn_mm:
            long_chains.append((round(cur_z, 2), round(chain_len, 1)))
    long_chains.sort(key=lambda t: -t[1])
    return {"max_ov_chain_mm": round(max_len, 1), "chains_over_12mm": len(long_chains), "top": long_chains[:5]}


def slice_3mf_supports(threemf_path: str, ref_stl_path: str, support_type: str, out_stl: str) -> dict:
    """Slice a .3mf file directly in OrcaSlicer and export the generated support preview STL in ref_stl coordinates."""
    wdir = tempfile.mkdtemp(prefix="orca_3mf_")
    try:
        ddir = os.path.join(wdir, "datadir")
        os.makedirs(os.path.join(ddir, "system"), exist_ok=True)
        m_json = os.path.join(wdir, "machine.json")
        p_json = os.path.join(wdir, "process.json")
        with open(m_json, "w") as f:
            json.dump({
                "type": "machine", "name": "Ender6", "from": "User", "version": "2.5.1",
                "printable_area": ["0x0", "250x0", "250x250", "0x250"],
                "printable_height": "400", "use_relative_e_distances": "0",
            }, f)
        with open(p_json, "w") as f:
            json.dump({
                "type": "process", "name": "Ender6_020", "from": "User", "version": "2.5.1",
                "enable_support": "1", "support_type": support_type,
                "support_on_build_plate_only": "1", "support_threshold_angle": "30",
                "layer_height": "0.2", "sparse_infill_density": "25%",
                "wall_loops": "3", "elefant_foot_compensation": "0.15",
                "brim_type": "auto_brim", "brim_width": "6",
            }, f)
        cmd = [
            OP.ORCA_BIN, "--datadir", ddir, "--logfile", os.path.join(wdir, "orca.log"),
            "--slice", "0", "--export-statistics", "--outputdir", wdir,
            "--load-settings", f"{m_json};{p_json}", threemf_path,
        ]
        res = subprocess.run(cmd, cwd=wdir, capture_output=True, text=True)
        if res.returncode != 0:
            raise RuntimeError(f"OrcaSlicer failed for {threemf_path}: {res.stderr or res.stdout}")
        with open(os.path.join(wdir, "plate_1.statistics.json")) as f:
            sdata = json.load(f)["summary"]
        fil = sdata["filaments"][0]
        xc, yc, zmin = OP._stl_bounds(ref_stl_path)
        gcode_p = os.path.join(wdir, "plate_1.gcode")
        ntris = OP._gcode_support_to_stl(gcode_p, out_stl, xc, yc, zmin)
        ov_audit = audit_gcode_overhangs(gcode_p) if support_type == "tree(auto)" else None
        out = {
            "time_s": round(float(sdata["time"]), 1),
            "total_g": round(float(fil["weight"]), 2),
            "model_g": round(float(fil["model"]["weight"]), 2),
            "support_g": round(float(fil["support"]["weight"]), 2),
            "tris": int(ntris),
        }
        if ov_audit is not None:
            print(f"    [G-code overhang audit] max_chain={ov_audit['max_ov_chain_mm']} mm, >12mm={ov_audit['chains_over_12mm']}, top={ov_audit['top']}")
        return out
    finally:
        shutil.rmtree(wdir, ignore_errors=True)


def apply_r46b():
    part = "R46B"
    tear_mesh, blocker_boxes = build_r46b_hole_zippers()
    tf = os.path.join(VC.MESH_DIR, "supports", f"{part}_after_tearoff.stl")
    tear_mesh.export(tf)
    print(f"Wrote tear-off hole zippers -> {tf} ({len(tear_mesh.faces)} tris, {tear_mesh.volume:.1f} mm^3)")

    # Write print/R46B.3mf with painted blockers on tear-off covered faces + small M3 hole roofs
    after_stl = os.path.join(VC.MESH_DIR, "after", f"{part}.stl")
    R = np.eye(3)
    t = np.zeros(3)
    U = trimesh.load(after_stl, force="mesh")
    V2, F2 = trimesh.remesh.subdivide_to_size(U.vertices, U.faces, max_edge=2.5, max_iter=12)
    U = trimesh.Trimesh(V2, F2, process=False)
    c = U.triangles_center
    nz = U.face_normals[:, 2]

    from scipy.spatial import cKDTree
    d, _ = cKDTree(tear_mesh.vertices * [1, 1, 4]).query(c * [1, 1, 4] - [0, 0, 3.0])
    covered = (nz < -0.2) & (d <= 6.0)
    for x0, x1, y0, y1, z0, z1 in blocker_boxes:
        in_box = (
            (c[:, 0] >= x0) & (c[:, 0] <= x1) &
            (c[:, 1] >= y0) & (c[:, 1] <= y1) &
            (c[:, 2] >= z0) & (c[:, 2] <= z1)
        )
        covered |= (nz < -0.2) & in_box

    paint = np.where(covered, "8", "")
    extra = [(tear_mesh.vertices, tear_mesh.faces, f"{part} tear-off hole zippers (peel off)",
              np.full(len(tear_mesh.faces), "8"))]
    os.makedirs(VC.PRINT_DIR, exist_ok=True)
    p3 = os.path.join(VC.PRINT_DIR, f"{part}.3mf")
    VC._write_3mf(p3, U.vertices, U.faces, R, t, part, extra, paint=paint, support_on=True)
    print(f"Wrote {p3} (blocked faces: {int(covered.sum())})")

    # Slice the .3mf itself in OrcaSlicer so 8905 Tree/Normal previews match the real .3mf print!
    tree_stl = os.path.join(VC.MESH_DIR, "supports", f"{part}_after_tree.stl")
    norm_stl = os.path.join(VC.MESH_DIR, "supports", f"{part}_after_normal.stl")
    resid_stl = os.path.join(VC.MESH_DIR, "supports", f"{part}_after_residual.stl")
    tree_m = slice_3mf_supports(p3, after_stl, "tree(auto)", tree_stl)
    norm_m = slice_3mf_supports(p3, after_stl, "normal(auto)", norm_stl)
    shutil.copy2(tree_stl, resid_stl)
    print(f"Orca .3mf slice -> Tree: {tree_m} | Normal: {norm_m}")

    # Update metrics.json so 8905 enables the Tear-off view and shows exact .3mf support weights
    mpath = os.path.join(VC.MESH_DIR, "metrics.json")
    with open(mpath) as f:
        metrics = json.load(f)
    if part in metrics:
        base_model_g = float(metrics[part].get("before_orca", {}).get("tree", {}).get("model_g", 126.13))
        base_tree_g = float(metrics[part].get("before_orca", {}).get("tree", {}).get("support_g", 1.97))
        metrics[part]["after_orca"] = {"tree": tree_m, "normal": norm_m}
        metrics[part]["tearoff"] = {
            "tear_g": round(max(0.0, float(tree_m["model_g"]) - base_model_g), 2),
            "orca_tree_g": base_tree_g,
            "residual_uncovered_g": float(tree_m["support_g"]),
            "hole_inserts": 4,
            "zones": 0,
            "saved": True,
        }
        with open(mpath, "w") as f:
            json.dump(metrics, f, indent=2)
        print(f"Updated {mpath} for {part} (tearoff enabled: {metrics[part]['tearoff']})")

    # Clear stale fill-candidate artifacts ("possible") in features/<part>.json so old red/brown chunks don't render in Tear-off view
    fpath = os.path.join(VC.MESH_DIR, "features", f"{part}.json")
    if os.path.isfile(fpath):
        with open(fpath) as f:
            reg = json.load(f)
        reg["possible"] = []
        reg["removable"] = [{
            "id": "S1",
            "title": f"Perforated hole zipper plugs (4 inserts, {metrics[part]['tearoff']['tear_g']} g) + M3 bridge blockers -> 0.0 g Orca tree support",
            "details": {
                "file": f"support_opt/meshes/supports/{part}_after_tearoff.stl",
                "sliced": metrics[part]["tearoff"],
                "print": f"Print support_opt/print/{part}.3mf (hybrid: blockers painted on covered roofs + M3 holes)",
                "remove": "Pinch flush inside-mouth grip bar with needle-nose pliers & peel out; never part of models/",
            },
            "ops": [],
        }]
        with open(fpath, "w") as f:
            json.dump(reg, f, indent=2)
        print(f"Cleaned stale possible fills in {fpath}")


def build_arch_zipper_plug_x(
    cy: float,
    cz: float,
    r: float,
    x0: float,
    x1: float,
    z_floor: float | None = None,
    wall: float = 0.80,
    crown_wall: float = 0.60,
    z_gap: float = 0.20,
    side_gap: float = 0.35,
    tack_w: float = 0.50,
    tack_pitch: float = 2.8,
) -> trimesh.Trimesh:
    """Same as build_arch_zipper_plug_y, rotated 90 deg around Z for an X-axis horizontal bore."""
    m = build_arch_zipper_plug_y(
        cx=cy, cz=cz, r=r, y0=x0, y1=x1,
        z_floor=z_floor, wall=wall, crown_wall=crown_wall,
        z_gap=z_gap, side_gap=side_gap, tack_w=tack_w, tack_pitch=tack_pitch,
    )
    V = m.vertices.copy()
    m = trimesh.Trimesh(vertices=np.column_stack([V[:, 1], V[:, 0], V[:, 2]]), faces=m.faces[:, ::-1], process=True)
    if m.volume < 0:
        m.invert()
    return m


def detect_holes_auto(mesh: trimesh.Trimesh) -> tuple[list[trimesh.Trimesh], list[tuple[float, float, float, float, float, float]], dict]:
    """Automatically classify overhang patches on any mesh into:
    - Small bridgeable holes/counterbores/slots (min_span <= 5.6 mm) -> #4 Bridge-Only Blockers
    - Large horizontal circular bores (6.0 <= Ø <= 26.0 mm along X or Y) -> #1 Perforated Arch Zipper Plugs + Blockers
    """
    z_min = float(mesh.bounds[0, 2])
    nz = mesh.face_normals[:, 2]
    ov_idx = np.where((nz < -0.35) & (mesh.triangles_center[:, 2] > z_min + 0.5))[0]
    if len(ov_idx) == 0:
        return [], [], {"small_blocked": 0, "large_plugs": 0}

    adj = mesh.face_adjacency
    mask_adj = np.isin(adj[:, 0], ov_idx) & np.isin(adj[:, 1], ov_idx)
    edges = adj[mask_adj]
    comps = trimesh.graph.connected_components(edges, nodes=ov_idx, min_len=1)

    plugs = []
    blockers = []
    stats = {"small_blocked": 0, "large_plugs": 0}

    for comp in comps:
        f_idx = np.asarray(comp, dtype=int)
        pts = mesh.vertices[np.unique(mesh.faces[f_idx])]
        lo, hi = pts.min(axis=0), pts.max(axis=0)
        dx, dy, dz = float(hi[0] - lo[0]), float(hi[1] - lo[1]), float(hi[2] - lo[2])
        min_xy = min(dx, dy)

        # Case 1: Small bridgeable hole / counterbore / narrow slot (<= 5.6 mm span) -> #4 Bridge-Only Blocker
        if min_xy <= 5.6 and dz <= 3.6:
            pad = 0.6
            blockers.append((lo[0] - pad, hi[0] + pad, lo[1] - pad, hi[1] + pad, lo[2] - 0.5, hi[2] + 0.5))
            stats["small_blocked"] += 1
            continue

        # Case 2: Large horizontal circular bore (6.0 <= Ø <= 26.0 mm) along Y or X
        if 5.6 < min_xy <= 26.5 and dz >= 1.2:
            fn = mesh.face_normals[f_idx]
            nx_mean = float(np.abs(fn[:, 0]).mean())
            ny_mean = float(np.abs(fn[:, 1]).mean())
            if nx_mean > ny_mean * 1.5 and 5.6 < dx <= 26.5 and dy >= 1.2:
                cx = 0.5 * (lo[0] + hi[0])
                r_est = 0.5 * dx
                cz = hi[2] - r_est
                rad_err = np.abs(np.hypot(pts[:, 0] - cx, pts[:, 2] - cz) - r_est).mean()
                if rad_err < 0.22 * r_est and r_est >= 3.0:
                    # Raycast actual floor beneath both leg footprints so plug NEVER floats in a tall U-slot!
                    ym = 0.5 * (lo[1] + hi[1])
                    x_leg = min((r_est - 0.20) * math.sin(math.radians(52.0)), r_est - 0.35)
                    zf_real = _ray_floor(mesh, [(cx - x_leg, ym), (cx + x_leg, ym)], lo[2], z_min)
                    z_fl_arg = zf_real if zf_real < (cz - r_est - 0.5) else None
                    plug = build_arch_zipper_plug_y(
                        cx=cx, cz=cz, r=r_est, y0=lo[1] + 0.15, y1=hi[1] - 0.15,
                        z_floor=z_fl_arg, wall=0.75, crown_wall=0.55, z_gap=0.20, side_gap=0.35, tack_w=0.45, tack_pitch=2.5,
                    )
                    if plug is not None and plug.volume > 1.0 and mesh.contains(plug.sample(150)).sum() <= 6:
                        plugs.append(plug)
                        blockers.append((lo[0] - 0.8, hi[0] + 0.8, lo[1] - 0.5, hi[1] + 0.5, lo[2] - 0.5, hi[2] + 0.6))
                        stats["large_plugs"] += 1
            elif ny_mean > nx_mean * 1.5 and 5.6 < dy <= 26.5 and dx >= 1.2:
                cy = 0.5 * (lo[1] + hi[1])
                r_est = 0.5 * dy
                cz = hi[2] - r_est
                rad_err = np.abs(np.hypot(pts[:, 1] - cy, pts[:, 2] - cz) - r_est).mean()
                if rad_err < 0.22 * r_est and r_est >= 3.0:
                    xm = 0.5 * (lo[0] + hi[0])
                    y_leg = min((r_est - 0.20) * math.sin(math.radians(52.0)), r_est - 0.35)
                    zf_real = _ray_floor(mesh, [(xm, cy - y_leg), (xm, cy + y_leg)], lo[2], z_min)
                    z_fl_arg = zf_real if zf_real < (cz - r_est - 0.5) else None
                    plug = build_arch_zipper_plug_x(
                        cy=cy, cz=cz, r=r_est, x0=lo[0] + 0.15, x1=hi[0] - 0.15,
                        z_floor=z_fl_arg, wall=0.75, crown_wall=0.55, z_gap=0.20, side_gap=0.35, tack_w=0.45, tack_pitch=2.5,
                    )
                    if plug is not None and plug.volume > 1.0 and mesh.contains(plug.sample(150)).sum() <= 6:
                        plugs.append(plug)
                        blockers.append((lo[0] - 0.5, hi[0] + 0.5, lo[1] - 0.8, hi[1] + 0.8, lo[2] - 0.5, hi[2] + 0.6))
                        stats["large_plugs"] += 1

    return plugs, blockers, stats


def build_auto_part(part: str):
    after_stl = os.path.join(VC.MESH_DIR, "after", f"{part}.stl")
    m = trimesh.load(after_stl, force="mesh")
    plugs, blockers, stats = detect_holes_auto(m)
    print(f"[{part}] auto-detected: {stats['small_blocked']} small-hole blockers, {stats['large_plugs']} large-bore zipper plugs")
    tear = trimesh.util.concatenate(plugs) if plugs else None
    return tear, blockers, stats


if __name__ == "__main__":
    targets = sys.argv[1:] or ["R46B"]
    dispatch = {
        "R46B": (build_r46b_hole_zippers, 4),
        "P04": (build_p04_zippers, 3),
        "P08": (build_p08_zippers, 0),
        "P03": (build_p03_zippers, 0),
        "R44-FK": (build_r44_fk_zippers, 0),
        "R53": (build_r53_zippers, 2),
        "P02": (build_p02_zippers, 3),
        "P01": (build_p01_zippers, 9),
    }
    if targets == ["--all-auto"]:
        auto_parts = [
            "R40", "R41", "R42", "P07B", "R50", "R56", "R51", "R52",
            "R47", "R48", "R58", "XP-RCK", "XP-ROT", "RET", "R45", "P09", "P06", "R57",
        ]
        for pid in auto_parts:
            tear, blockers, stats = build_auto_part(pid)
            if stats["small_blocked"] == 0 and stats["large_plugs"] == 0:
                print(f"[{pid}] skipped (no auto holes detected)")
                continue
            apply_part(pid, lambda t=tear, b=blockers: (t, b), stats["large_plugs"])
    else:
        for pid in targets:
            if pid in dispatch:
                fn, cnt = dispatch[pid]
                apply_part(pid, fn, cnt)
            else:
                tear, blockers, stats = build_auto_part(pid)
                apply_part(pid, lambda t=tear, b=blockers: (t, b), stats["large_plugs"])
