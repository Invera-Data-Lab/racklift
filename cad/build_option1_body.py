"""Option 1 Separate Body & Picker Assembly (3D-Printed Ribbed Tray + Y-Shape Structural Joints).

Builds the non-swivelling robot payload body decoupled from the legs:
  - Body Attachment Spine (B01): 3-sided U-collar + P07-BODY anti-crush plug + 4x M4 bolts/EPDM/nuts
    clamping onto the 40 x 25 x 2.0 mm hollow aluminium column mid-span (Z = 138..226 mm, strictly
    Y <= -145.6 so H1/H2 pods pass behind freely).
  - Right (+X) Y-Gusseted Tray Boom (B02) -> 5 kg Bar Load Cell -> Y-Spread Live Saddle -> 3D-Printed
    Ribbed PETG Tray Platform (B04, 180 x 175 mm, 1-piece printable on 220x220 bed, top Z = 178.0 mm):
      * Proportional prototype footprint (no plywood slab), paired with 2-stage telescopic arms (145 mm
        bars) + 4x flip fingers + 140 x 130 x 80 mm prototype basket + matching prototype rack bay.
  - Left (-X) Compact Counterweight Enclosure + Y-Fork Cradle (B03): slim 78 x 46 x 66 mm battery/PCB box
    firmly cupped by a dual-branch Y-shaped pocket wrapping front, bottom, and rear walls.

Usage:
  pixi run python cad/build_option1_body.py
"""

import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import build123d as bd                      # noqa: E402
import build_t_slot_option1 as O            # noqa: E402
import params_v3 as PV                      # noqa: E402
import build_option1_dual_legs as DL        # noqa: E402  (the finished legs + column: mirrored lower pod, HUB_BASE)

# Printed body part IDs (CLAUDE.md: R = robot body / tray / picker; the old B01..B05 used the batch letter)
BODY_IDS = {"collar": "R40", "boom": "R41", "battery_box": "R42", "battery_lid": "R43", "tray": "R44", "wishbone": "R45"}

OUT_DIR = os.path.abspath(os.path.join(HERE, "..", "models", "components", "option1_body"))
SIM_MESH_DIR = os.path.abspath(os.path.join(HERE, "..", "sim", "build", "meshes_option1_body"))

# --- Shared Robot & Column Constants (mm, world frame at poseX=0, poseZ=0) ---
JZ_LO = PV.JZ_LO                            # 90.0 mm
JZ_UP = PV.JZ_UP                            # 330.33 mm
CZ_HOME = PV.CZ_HOME                        # 210.165 mm
TRAY_TOP_Z = PV.LEVELS[0]                   # 178.0 mm (Shelf 1 top)
TRAY_RIB_Z0 = 168.0                         # bottom of printed perimeter frame / ribs (10 mm structural depth)
TRAY_DECK_T = 4.0                           # top flat 3D-printed skin Z = 174..178 mm

COL_W, COL_D, COL_WALL = 40.0, 25.0, 2.0
COL_Y1 = PV.COL_Y[1]                        # -145.5
COL_Y0 = COL_Y1 - COL_D                     # -170.5
COL_YC = (COL_Y0 + COL_Y1) / 2.0            # -158.0
COL_Z0, COL_Z1 = 10.165, 350.165

# Body Attachment Collar (R40) sits strictly in the leg-free mid-span
BODY_Z0, BODY_Z1 = 128.0, 226.0
BODY_COL_BOLTS_Z = (140.0, 214.0)
BODY_SIDE_BOLTS_Z = (146.0, 210.0)
BODY_R41_BOLTS_X = (32.5,)                   # 2x M4 locking bolts on +X (R41) wing; -X (R42) is 100% tool-less dovetail + snap-latch
DOVETAIL_LUGS_Z = ((140.0, 160.0), (182.0, 202.0))   # twin 20 mm drop-in 45-deg dovetail lugs (21 mm vertical engagement stroke)
DOVETAIL_X_RAMP = (38.0, 40.2)               # 45-deg dovetail flare (+2.2 mm in +-Y) from |X|=38.0 to 40.2..44.5
DOVETAIL_FLARE_Y = 2.2

# Compact Prototype Tray (B04: 180 x 175 mm printable flat deck) & Prototype Basket / Rack
BXR = 180.0                                 # prototype bay center X (trimmed to match compact 3D-printed tray)
TRAY_W = 180.0                              # X = 90.0 .. 270.0 mm
TRAY_D = 175.0                              # Y = -245.0 .. -70.0 mm
TRAY_X0, TRAY_X1 = BXR - TRAY_W / 2.0, BXR + TRAY_W / 2.0
TRAY_Y0, TRAY_Y1 = -245.0, -70.0

BASKET_W, BASKET_D, BASKET_H = 140.0, 130.0, 80.0
BASKET_TRAY_Y0 = -210.0                     # sits at Y = -210 .. -80 on the tray: centred between the fingers' inner faces
                                            # (-211 / -79 at rest, 1 mm each side; it was -215, 4 mm into the rear finger)
ARM_DX_IN, ARM_DX_OUT = 74.0, 87.0          # 13 mm wide telescopic bars at BXR ± (74..87), just outside 140 mm basket
ARM_W = ARM_DX_OUT - ARM_DX_IN              # 13.0 mm
ARM_L = 145.0                               # each bar 145 mm long
ARM_TIP0 = TRAY_Y1 - 5.0                    # -75.0 stowed tip
ARM_MID_Y0 = ARM_TIP0 - ARM_L               # -220.0
EXTEND_MAX = 212.0                          # reach stroke: basket centred between the fingers on the tray (-210..-80) is
                                            # put on the shelf at y 2..132, and picked with the tip finger 1 mm behind it
FS_ZT = 62.0                                # finger shaft center above tray top (clears 80 mm? Wait: 62 + 32 > 80 -> 94!)
FINGER_L, FINGER_T = 26.0, 4.0
REAR_OFF = BASKET_D + FINGER_T + 2.0        # 136.0 mm capture span for 130 mm basket
RACK_HALF_OPEN = 92.0                       # compact prototype rack bay clear opening half-width (post at BXR ± 92..130)


def _box(x0, x1, y0, y1, z0, z1):
    return bd.Box(x1 - x0, y1 - y0, z1 - z0, align=(bd.Align.MIN,) * 3).moved(bd.Location((x0, y0, z0)))


def _cyl_axis(r, c0, c1, axis, cx, cy):
    if axis == "z":
        return bd.Cylinder(r, c1 - c0, align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN)).moved(bd.Location((cx, cy, c0)))
    if axis == "y":
        return bd.Cylinder(r, c1 - c0, align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN)).moved(bd.Location((cx, c0, cy), (-90, 0, 0)))
    return bd.Cylinder(r, c1 - c0, align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN)).moved(bd.Location((c0, cx, cy), (0, 90, 0)))


def _extrude_xy_poly(pts, z0, z1):
    poly = pts if pts[-1] == pts[0] else [*pts, pts[0]]
    with bd.BuildPart() as bp:
        with bd.BuildSketch(bd.Plane.XY.offset(z0)):
            with bd.BuildLine():
                bd.Polyline(*poly)
            bd.make_face()
        bd.extrude(amount=z1 - z0)
    return bp.part


def _extrude_xz_poly(pts, y0, y1):
    poly = pts if pts[-1] == pts[0] else [*pts, pts[0]]
    # x_dir=(1,0,0), z_dir=(0,-1,0) -> y_dir = z_dir x x_dir = (0,0,+1), so sketch Y aligns with +Z
    with bd.BuildPart() as bp:
        with bd.BuildSketch(bd.Plane(origin=(0.0, y1, 0.0), x_dir=(1, 0, 0), z_dir=(0, -1, 0))):
            with bd.BuildLine():
                bd.Polyline(*poly)
            bd.make_face()
        bd.extrude(amount=y1 - y0)
    return bp.part


def build_column_stub_and_plug():
    """Reference 40 x 25 x 2.0 x 340 mm hollow aluminium column + P07-BODY internal anti-crush plug."""
    col = _box(-COL_W / 2, COL_W / 2, COL_Y0, COL_Y1, COL_Z0, COL_Z1) - _box(
        -COL_W / 2 + COL_WALL, COL_W / 2 - COL_WALL, COL_Y0 + COL_WALL, COL_Y1 - COL_WALL, COL_Z0 - 1.0, COL_Z1 + 1.0
    )
    for zp in (JZ_LO - 62.0, JZ_LO - 2.0, JZ_UP - 62.0, JZ_UP - 2.0, *BODY_COL_BOLTS_Z):
        for sx in (-12.0, 12.0):
            col = col - _cyl_axis(2.25, COL_Y0 - 1.0, COL_Y1 + 1.0, "y", sx, zp)
    col = O.engrave(col, "BODY ZONE", (0.0, COL_Y0, 232.0), (1, 0, 0), (0, -1, 0), 3.6)

    with bd.BuildPart() as plg:
        with bd.Locations((0.0, COL_YC, (BODY_Z0 + BODY_Z1) / 2.0)):
            bd.Box(COL_W - 2 * COL_WALL - 0.2, COL_D - 2 * COL_WALL - 0.2, BODY_Z1 - BODY_Z0)
        for zp in BODY_COL_BOLTS_Z:
            for sx in (-12.0, 12.0):
                with bd.Locations(bd.Location((sx, COL_Y0, zp), (-90, 0, 0))):
                    bd.Cylinder(2.25, COL_D + 2.0, align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN), mode=bd.Mode.SUBTRACT)
                with bd.Locations(bd.Location((sx, COL_Y1 - 9.0, zp), (-90, 0, 0))):
                    with bd.BuildSketch():
                        bd.RegularPolygon(radius=7.3 / math.sqrt(3.0), side_count=6, rotation=30.0)
                    bd.extrude(amount=3.5, mode=bd.Mode.SUBTRACT)
                with bd.Locations((sx, COL_Y1 - 7.25, zp)):
                    bd.Box(7.3, 3.5, 16.0, align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN), mode=bd.Mode.SUBTRACT)
    plug = O.engrave(plg.part, f"P07-B{O.BATCH[1:]}", (0.0, COL_Y0 + COL_WALL + 0.1, 187.0), (1, 0, 0), (0, -1, 0), 4.0)
    return col, plug


def _dovetail_lug(sx: int, z0: float, z1: float, clr: float = 0.0) -> bd.Part:
    """45-deg XY dovetail lug on R40 wing (+-X) with 45-deg underside support chamfer (0.00 g support)."""
    x_in = DOVETAIL_X_RAMP[0] - clr
    x_mid = DOVETAIL_X_RAMP[1] - clr
    x_out = 44.5 + clr
    dy = DOVETAIL_FLARE_Y + clr
    y0, y1 = -164.0, -145.6
    # XY dovetail polygon (protruding in both -Y and +Y at |X| = x_in..x_out)
    pts_front = [(sx * x_in, y0 + 0.1), (sx * x_mid, y0 - dy), (sx * x_out, y0 - dy), (sx * x_out, y0 + 0.1)]
    pts_rear = [(sx * x_in, y1 - 0.1), (sx * x_mid, y1 + dy), (sx * x_out, y1 + dy), (sx * x_out, y1 - 0.1)]
    if sx < 0:
        pts_front = list(reversed(pts_front))
        pts_rear = list(reversed(pts_rear))
    lug = _extrude_xy_poly(pts_front, z0 - clr, z1 + clr) + _extrude_xy_poly(pts_rear, z0 - clr, z1 + clr)
    # 45-deg underside chamfer under each lug (Z = z0 - dy .. z0) for 0.00 g support
    xa, xb = (sx * x_in, sx * x_out) if sx > 0 else (sx * x_out, sx * x_in)
    for y_base, y_tip in ((y0, y0 - dy), (y1, y1 + dy)):
        with bd.BuildPart() as ch:
            with bd.BuildSketch(bd.Plane.YZ.offset(xa)):
                with bd.BuildLine():
                    bd.Polyline((y_base, z0 - clr), (y_tip, z0 - clr), (y_base, z0 - clr - dy), (y_base, z0 - clr))
                bd.make_face()
            bd.extrude(amount=xb - xa)
        lug = lug + ch.part
    return lug


def _dovetail_pocket_cut(sx: int, clr: float = 0.25) -> bd.Part:
    """Matching drop-in dovetail pockets + 21 mm entry channels (with 45-deg ceilings) for R41 (+X) and R42 (-X)."""
    x_inner = COL_W / 2 + 6.5  # 26.5
    xa = x_inner if sx > 0 else -(44.5 + clr)
    xb = (44.5 + clr) if sx > 0 else -x_inner
    dy = DOVETAIL_FLARE_Y + clr
    y0, y1 = -164.0, -145.6
    cuts = []
    # 1) Locked dovetail pockets at seated Z = DOVETAIL_LUGS_Z (with 45-deg top ceiling for 0.00 g support)
    for z0, z1 in DOVETAIL_LUGS_Z:
        cuts.append(_dovetail_lug(sx, z0, z1, clr=clr))
        # 45-deg top roof above pocket (z1 + clr .. z1 + clr + dy)
        x_in = DOVETAIL_X_RAMP[0] - clr
        x_out = 44.5 + clr
        px0, px1 = (x_in, x_out) if sx > 0 else (-x_out, -x_in)
        for y_base, y_tip in ((y0, y0 - dy), (y1, y1 + dy)):
            with bd.BuildPart() as rf:
                with bd.BuildSketch(bd.Plane.YZ.offset(px0)):
                    with bd.BuildLine():
                        bd.Polyline((y_base, z1 + clr), (y_tip, z1 + clr), (y_base, z1 + clr + dy), (y_base, z1 + clr))
                    bd.make_face()
                bd.extrude(amount=px1 - px0)
            cuts.append(rf.part)
    # 2) Wide 21 mm drop-in entry channels (Z = 131.5..140.0 for lower lug, Z = 160.2..182.0 for upper lug)
    for ez0, ez1 in ((131.5, 140.0), (160.2, 182.0)):
        cuts.append(_box(xa, xb, y0 - dy, y0 + 0.1, ez0, ez1))
        cuts.append(_box(xa, xb, y1 - 0.1, y1 + dy, ez0, ez1))
        for y_base, y_tip in ((y0, y0 - dy), (y1, y1 + dy)):
            with bd.BuildPart() as erf:
                with bd.BuildSketch(bd.Plane.YZ.offset(xa)):
                    with bd.BuildLine():
                        bd.Polyline((y_base, ez1), (y_tip, ez1), (y_base, ez1 + dy), (y_base, ez1))
                    bd.make_face()
                bd.extrude(amount=xb - xa)
            cuts.append(erf.part)
    out = cuts[0]
    for c in cuts[1:]:
        out = out + c
    return out


def build_body_column_collar():
    """R40 Body Attachment Closed-Box Collar: wraps all 4 faces over upper mid-span (Z=175..226 rear strap
    with 45-deg bevel clearing H2<=168.8), plus flush-bottom +/-44.5 mm 45-deg gable wings with twin drop-in
    dovetail lugs (-X tool-less snap-latch for R42; +X dovetail + 2x M4 locking bolts for R41).
    """
    gap = 0.15
    x_out = COL_W / 2 + 6.5                              # 26.5
    x_wing = 44.5                                        # widened wing (+/-26.5 .. +/-44.5)
    y_out0, y_out1 = COL_Y0 - 6.5, COL_Y1 - 0.1          # -177.0 .. -145.6

    with bd.BuildPart() as bp:
        with bd.Locations((0.0, (y_out0 + y_out1) / 2.0, BODY_Z0)):
            bd.Box(2 * x_out, y_out1 - y_out0, BODY_Z1 - BODY_Z0, align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN))
        # Closed-box upper rear strap (Z = 175..226, Y = -145.65..-139.0): keeps Z<175 open for H2 while closing torsion loop
        with bd.Locations((0.0, (-145.65 + -139.0) / 2.0, 175.0)):
            bd.Box(2 * x_out, -139.0 - (-145.65), BODY_Z1 - 175.0, align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN))
        # 45-deg self-supporting bevel under rear strap (Z=175 -> 168.90, clears H2<=168.8)
        with bd.BuildSketch(bd.Plane.YZ.offset(-x_out)):
            with bd.BuildLine():
                bd.Polyline((-145.70, 175.05), (-139.0, 175.05), (-145.70, 168.90), (-145.70, 175.05))
            bd.make_face()
        bd.extrude(amount=2 * x_out)
        # Side wings extended flush to BODY_Z0 (128.0) on build plate (Y = -164.0 .. -145.6)
        for sx in (-1, 1):
            fx0 = sx * x_out if sx > 0 else -x_wing
            fx1 = x_wing if sx > 0 else -x_out
            with bd.Locations(((fx0 + fx1) / 2, (-164.0 + y_out1) / 2.0, BODY_Z0)):
                bd.Box(abs(fx1 - fx0), y_out1 - (-164.0), (BODY_Z1 - 4.0) - BODY_Z0, align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN))
        with bd.Locations((0.0, COL_YC, BODY_Z0 - 1.0)):
            bd.Box(COL_W + 2 * gap, COL_D + 2 * gap, BODY_Z1 - BODY_Z0 + 2.0, align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN), mode=bd.Mode.SUBTRACT)
        for zp in BODY_COL_BOLTS_Z:
            for sx in (-12.0, 12.0):
                with bd.Locations(bd.Location((sx, y_out0 - 1.0, zp), (-90, 0, 0))):
                    bd.Cylinder(2.25, 16.0, align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN), mode=bd.Mode.SUBTRACT)
        # access holes (11 mm: head + EPDM / steel washers + socket) for the mirrored lower pod's own column bolts
        for zp in [DL.JZ_LO + DL.HUB_SIGN["lower"] * z for z in (-62.0, -2.0)] + [DL.JZ_UP + DL.HUB_SIGN["upper"] * z for z in (-62.0, -2.0)]:
            if BODY_Z0 - 6.0 <= zp <= BODY_Z1 + 6.0:
                for sx in (-12.0, 12.0):
                    with bd.Locations(bd.Location((sx, y_out0 - 1.0, zp), (-90, 0, 0))):
                        bd.Cylinder(5.5, COL_Y0 + 0.2 - (y_out0 - 1.0), align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN), mode=bd.Mode.SUBTRACT)
        # +X wing (R41): 2x M4 circular locking bolt bores (down from 4x)
        for bx in BODY_R41_BOLTS_X:
            for zp in BODY_SIDE_BOLTS_Z:
                with bd.Locations(bd.Location((bx, -166.0, zp), (-90, 0, 0))):
                    bd.Cylinder(2.25, 22.0, align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN), mode=bd.Mode.SUBTRACT)

    collar = bp.part
    # Bevel both wing tops at 45 deg (Z = 212.80..222.0, peak Y = -154.80) to mate R41/R42 gable U-slot ceilings
    for sx in (-1, 1):
        wx0 = x_out if sx > 0 else -x_wing
        wx1 = x_wing if sx > 0 else -x_out
        for y_edge in (-164.0, -145.6):
            with bd.BuildPart() as wcut:
                with bd.BuildSketch(bd.Plane.YZ.offset(wx0 - 0.1)):
                    with bd.BuildLine():
                        bd.Polyline((y_edge, 212.80), (-154.80, 222.05), (y_edge, 222.50), (y_edge, 212.80))
                    bd.make_face()
                bd.extrude(amount=(wx1 - wx0) + 0.2)
            collar = collar - wcut.part
        # Twin 45-deg drop-in dovetail lugs on both -X (R42) and +X (R41) wings
        for lz0, lz1 in DOVETAIL_LUGS_Z:
            collar = collar + _dovetail_lug(sx, lz0, lz1, clr=0.0)

    # -X wing (R42): front catch notch for R42's tool-less PETG snap-latch (with 45-deg roof -> 0.00 g support)
    collar = collar - _box(-37.5, -30.9, -164.2, -161.6, 137.6, 143.4)
    with bd.BuildPart() as nrf:
        with bd.BuildSketch(bd.Plane.YZ.offset(-37.5)):
            with bd.BuildLine():
                bd.Polyline((-164.2, 143.4), (-161.6, 143.4), (-164.2, 146.0), (-164.2, 143.4))
            bd.make_face()
        bd.extrude(amount=6.6)
    collar = collar - nrf.part

    collar = O.engrave(collar, f"{BODY_IDS['collar']}-{O.BATCH}", (0.0, y_out0, 187.0), (1, 0, 0), (0, -1, 0), 4.2)

    fast_list = []
    for zp in BODY_COL_BOLTS_Z:
        for sx in (-12.0, 12.0):
            epdm = _cyl_axis(4.5, y_out0 - 1.2, y_out0, "y", sx, zp)
            wash = _cyl_axis(4.5, y_out0 - 2.0, y_out0 - 1.2, "y", sx, zp)
            head = _cyl_axis(3.5, y_out0 - 6.0, y_out0 - 2.0, "y", sx, zp)
            shank = _cyl_axis(2.0, y_out0 - 2.0, COL_Y1 - 5.8, "y", sx, zp)
            with bd.BuildPart() as hn:
                with bd.Locations(bd.Location((sx, COL_Y1 - 8.9, zp), (-90, 0, 0))):
                    with bd.BuildSketch():
                        bd.RegularPolygon(radius=7.0 / math.sqrt(3.0), side_count=6, rotation=30.0)
                    bd.extrude(amount=3.1)
            fast_list.append(epdm + wash + head + shank + hn.part)
    # Only 2x M4 locking bolts + hex nuts on +X wing (R41); -X wing (R42) is 100% tool-less!
    for bx in BODY_R41_BOLTS_X:
        for zp in BODY_SIDE_BOLTS_Z:
            y_end = -139.0
            bolt = _cyl_axis(3.5, -180.0, -176.0, "y", bx, zp) + _cyl_axis(2.0, -176.0, y_end + 4.0, "y", bx, zp)
            with bd.BuildPart() as wn:
                with bd.Locations(bd.Location((bx, y_end, zp), (-90, 0, 0))):
                    with bd.BuildSketch():
                        bd.RegularPolygon(radius=7.0 / math.sqrt(3.0), side_count=6, rotation=30.0)
                    bd.extrude(amount=3.1)
            fast_list.append(bolt + wn.part)
    return collar, bd.Compound(children=fast_list, label="Body_Attachment_Fasteners")


def build_tray_boom_and_loadcell():
    """B02 Y-Gusseted Boom + Sturdy Sub-Base + OP0019 Twin-Wishbone Load Cell Assembly centered at BXR = 180."""
    x_flange = COL_W / 2 + 6.5                      # 26.5
    lc_x0, lc_x1 = 140.0, 220.0                     # 80 mm TAL220 centered squarely under B04 (BXR = 180.0)
    lc_yc = -158.0
    lc_z0, lc_z1 = 145.5, 158.2                     # 7.5 mm gap above sturdy base (138.0), ~9.8 mm under B04 (168.0)

    # 1. R41: Double-shear wrap with 45-deg gable ceiling + drop-in dovetail pockets + 2x M4 locking bolts + 45-deg truss
    flange = _box(x_flange + 0.15, 51.5, -176.0, -164.15, BODY_Z0 + 4.0, BODY_Z1 - 3.8)
    top_cap_hood = _box(x_flange + 0.15, 51.5, -176.0, -139.0, BODY_Z1 - 3.85, BODY_Z1)
    rear_lip = _box(x_flange + 0.15, 51.5, -145.45, -139.0, 132.0, BODY_Z1 - 3.8)
    outer_spine = _box(44.65, 51.5, -176.0, -139.0, 132.0, BODY_Z1 - 3.8)
    # Pointed 45-deg gable peak inside U-slot ceiling (Y=-164.20..-145.40, apex Y=-154.80, Z=222.20)
    with bd.BuildPart() as g1:
        with bd.BuildSketch(bd.Plane.YZ.offset(x_flange + 0.15)):
            with bd.BuildLine():
                bd.Polyline((-164.20, 222.20), (-154.80, 222.20), (-164.20, 212.75), (-164.20, 222.20))
            bd.make_face()
        bd.extrude(amount=51.5 - (x_flange + 0.15))
    with bd.BuildPart() as g2:
        with bd.BuildSketch(bd.Plane.YZ.offset(x_flange + 0.15)):
            with bd.BuildLine():
                bd.Polyline((-145.40, 222.20), (-154.80, 222.20), (-145.40, 212.75), (-145.40, 222.20))
            bd.make_face()
        bd.extrude(amount=51.5 - (x_flange + 0.15))
    # Tapered Y-boom floor (Z = 132..138) + deep U-channel side truss flanges (Z = 132..147, 4-6x stiffer than flat plate!)
    boom_arm = _extrude_xy_poly(
        [(44.65, -176.0), (124.0, -190.0), (124.0, -126.0), (44.65, -144.0)],
        132.0, 138.0
    )
    u_flange_front = _extrude_xy_poly(
        [(44.65, -176.0), (124.0, -190.0), (134.0, -190.0), (134.0, -184.0), (124.0, -184.0), (44.65, -170.0)],
        138.0, 147.0
    )
    u_flange_rear = _extrude_xy_poly(
        [(44.65, -144.0), (124.0, -126.0), (134.0, -126.0), (134.0, -132.0), (124.0, -132.0), (44.65, -150.0)],
        138.0, 147.0
    )
    # 45-deg pointed triangular truss window, symmetric around COL_YC=-158.0 and widened to 16 mm (Y=-166..-150)
    diag_gusset = _extrude_xz_poly(
        [(44.65, 222.2), (51.5, 222.2), (92.0, 164.0), (132.0, 140.0), (132.0, 132.0), (44.65, 132.0)],
        -166.0, -150.0
    ) - _extrude_xz_poly(
        [(51.5, 193.5), (51.5, 145.0), (86.0, 145.0)],
        -167.0, -149.0
    )
    # Sturdy rectangular base platform centered under tray (X = 122..228, Y = -215..-101, Z = 132..138)
    base_plate = _box(122.0, 228.0, -215.0, -101.0, 132.0, 138.0)
    # Integrated OP0019 lower wishbone pedestal clamping fixed left end (X = 138..167, Z = 138..145.4) + wide spread Y-buttress ribs
    pedestal_wish = _extrude_xy_poly(
        [(136.0, -208.0), (154.0, -208.0), (166.0, -168.0), (166.0, -148.0), (154.0, -108.0), (136.0, -108.0), (144.0, -148.0), (144.0, -168.0)],
        138.0, lc_z0 - 0.1
    )
    b02_raw = (flange + top_cap_hood + rear_lip + outer_spine + g1.part + g2.part
               + boom_arm + u_flange_front + u_flange_rear + diag_gusset + base_plate + pedestal_wish)
    # Cut matching +X drop-in dovetail pockets + 2x M4 circular locking bolt bores
    b02_raw = b02_raw - _dovetail_pocket_cut(+1, clr=0.25)
    for wx in BODY_R41_BOLTS_X:
        for zp in BODY_SIDE_BOLTS_Z:
            b02_raw = b02_raw - _cyl_axis(2.25, -180.0, -135.0, "y", wx, zp)
    # Two M5 thru-bores going UP from under sturdy base (X = 145, 160) into TAL220 fixed end + counterbore pockets
    for hx in (145.0, 160.0):
        b02_raw = b02_raw - _cyl_axis(2.65, 131.0, lc_z0 + 1.0, "z", hx, lc_yc)
    b02_part = O.engrave(b02_raw, f"{BODY_IDS['boom']}-{O.BATCH}", (80.0, -174.0, 135.0), (1, 0, 0), (0, -1, 0), 3.0)

    # 2. Exact TAL220 5 kg Bar Load Cell (80 x 12.7 x 12.7 mm, X = 140..220, centered at BXR = 180)
    with bd.BuildPart() as lc:
        with bd.Locations((lc_x0, lc_yc - 6.35, lc_z0)):
            bd.Box(lc_x1 - lc_x0, 12.7, 12.7, align=(bd.Align.MIN, bd.Align.MIN, bd.Align.MIN))
        for hx in (145.0, 160.0):                     # 2x M5 fixed end
            with bd.Locations((hx, lc_yc, lc_z0 - 1.0)):
                bd.Cylinder(2.55, 14.7, align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN), mode=bd.Mode.SUBTRACT)
        for hx in (200.0, 215.0):                     # 2x M4 live end
            with bd.Locations((hx, lc_yc, lc_z0 - 1.0)):
                bd.Cylinder(2.05, 14.7, align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN), mode=bd.Mode.SUBTRACT)
        for hx in (173.0, 187.0):                     # twin shear-beam bores
            with bd.Locations(bd.Location((hx, lc_yc - 7.0, (lc_z0 + lc_z1) / 2), (-90, 0, 0))):
                bd.Cylinder(3.9, 14.0, align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN), mode=bd.Mode.SUBTRACT)
        with bd.Locations((173.0, lc_yc - 7.0, (lc_z0 + lc_z1) / 2 - 2.3)):
            bd.Box(14.0, 14.0, 4.6, align=(bd.Align.MIN, bd.Align.MIN, bd.Align.MIN), mode=bd.Mode.SUBTRACT)
    potting = _box(170.0, 190.0, lc_yc - 4.0, lc_yc + 4.0, lc_z1, lc_z1 + 0.6)

    # 3. B05 Upper OP0019-Style Live Wishbone Spider (bolts onto TAL220 live end 200/215, spreads to 4 corners under B04)
    # Pedestal drop ONLY over live right end (X = 195..221, Z = 158.3..162.0) leaving >3.5 mm over shear zone/fixed end
    live_pad = _box(195.0, 221.0, lc_yc - 7.0, lc_yc + 7.0, lc_z1 + 0.10, 162.0)
    wish_arms = _extrude_xy_poly(
        [(131.0, -209.0), (144.0, -209.0), (195.0, -166.0), (202.0, -181.0), (215.0, -181.0), (221.0, -166.0),
         (221.0, -150.0), (215.0, -135.0), (202.0, -135.0), (195.0, -150.0), (144.0, -107.0), (131.0, -107.0),
         (186.0, -150.0), (186.0, -166.0)],
        161.8, TRAY_RIB_Z0 - 0.15
    )
    b05_raw = live_pad + wish_arms
    for hx in (200.0, 215.0):                         # 2x M4 bolts DOWN from top of B05 into TAL220 live holes (+ head counterbore)
        b05_raw = b05_raw - _cyl_axis(2.20, lc_z1, TRAY_RIB_Z0, "z", hx, lc_yc) - _cyl_axis(3.80, 164.6, TRAY_RIB_Z0 + 0.2, "z", hx, lc_yc)
    live_pts = ((137.5, -202.0), (137.5, -114.0), (208.5, -174.0), (208.5, -142.0))
    for tx, ty in live_pts:
        # 4x M4 thru-bores connecting B05 live wishbone UP into captive M4 hex nuts in B04 underside
        b05_raw = b05_raw - _cyl_axis(2.20, 161.0, TRAY_RIB_Z0, "z", tx, ty)
    b05_part = O.engrave(b05_raw, f"{BODY_IDS['wishbone']}-{O.BATCH}", (221.0, -158.0, 164.8), (0, 1, 0), (1, 0, 0), 2.6)

    # 4. Fastening Hardware: 2x M5x20 UP into TAL220 fixed end + 2x M4x16 DOWN into live end + 4x M4x14 UP into B04 nuts
    lc_hw = []
    for hx in (145.0, 160.0):
        lc_hw.append(_cyl_axis(4.25, 128.0, 131.95, "z", hx, lc_yc) + _cyl_axis(2.45, 132.0, lc_z1 - 0.5, "z", hx, lc_yc))
    for hx in (200.0, 215.0):
        lc_hw.append(_cyl_axis(3.5, 164.8, 167.8, "z", hx, lc_yc) + _cyl_axis(1.95, lc_z0 + 0.5, 164.8, "z", hx, lc_yc))
    for tx, ty in live_pts:
        bolt_u = _cyl_axis(3.4, 159.2, 161.75, "z", tx, ty) + _cyl_axis(1.95, 161.8, TRAY_RIB_Z0 + 5.6, "z", tx, ty)
        with bd.BuildPart() as n4:
            with bd.Locations((tx, ty, TRAY_RIB_Z0 + 2.4)):
                with bd.BuildSketch():
                    bd.RegularPolygon(radius=7.0 / math.sqrt(3.0), side_count=6, rotation=0.0)
                bd.extrude(amount=3.1)
        lc_hw.append(bolt_u + (n4.part - _cyl_axis(2.0, TRAY_RIB_Z0 + 2.0, TRAY_RIB_Z0 + 6.0, "z", tx, ty)))

    return b02_part, b05_part, bd.Compound(children=[lc.part, potting], label="LoadCell_5kg"), bd.Compound(children=lc_hw, label="LoadCell_OP0019_Hardware")


def build_battery_pod():
    """R42 4S2P Battery Enclosure (86 x 58 x 90.35 mm) + Double-Shear Wrap Hood + Flush Top Lid R43 (Z=226.0).
    Inner cavity: 73.0 x 51.6 x 85.35 mm (47.35 mm clear Y between R43 snap-barb & tongue), sized for 4S2P 18650
    (66.5 x 37.6 x 74.8 mm) + 4S 40A BMS (60 x 45 x 4 mm) + rear (-Y) wire-exit slot for 16 AWG VBAT/GND leads."""
    bx0, bx1 = -137.5, -51.5                       # 86 mm wide (-X grown 5 mm for 73 mm inner length)
    by0, by1 = -180.0, -122.0                       # 58 mm deep (-Y grown 12 mm -> 51.6 mm inner width, 47.35 mm between barbs)
    bz0, bz1 = BODY_Z0 + 4.0, BODY_Z1 - 3.65        # 132.0 .. 222.35 (hollowed down to 135.5 inner floor; R43 flush at Z=226.0)
    x_flange = -(COL_W / 2 + 6.5)                   # -26.5

    with bd.BuildPart() as b03:
        with bd.Locations((bx0, by0, bz0)):
            bd.Box(bx1 - bx0, by1 - by0, bz1 - bz0, align=(bd.Align.MIN,) * 3)
        with bd.Locations((bx0 + 6.5, by0 + 3.2, bz0 + 3.5)):
            bd.Box((bx1 - bx0) - 13.0, (by1 - by0) - 6.4, bz1 - bz0, align=(bd.Align.MIN,) * 3, mode=bd.Mode.SUBTRACT)

    # Region 2: Full-height double-shear wrap-around pocket + 45-deg gable ceiling + flat cuboid base (0.00 g support)
    wing_plate = _box(-51.5, x_flange - 0.15, -176.0, -164.15, BODY_Z0 + 4.0, BODY_Z1 - 3.8)
    top_cap_hood = _box(-51.5, x_flange - 0.15, -176.0, -139.0, BODY_Z1 - 3.85, BODY_Z1)
    rear_lip = _box(-51.5, x_flange - 0.15, -145.45, -139.0, BODY_Z0 + 4.0, BODY_Z1 - 3.8)
    bridge_spine = (
        _box(-51.5, -44.65, -176.0, -139.0, BODY_Z0 + 4.0, BODY_Z1 - 3.8)
        + _box(-51.5, -44.65, -139.5, by1, BODY_Z0 + 4.0, bz1)
    )
    # Flat-bottomed cuboid base (Z = 132..154) sitting flush on build plate + 45-deg gable U-slot ceiling & floor chamfers
    cuboid_base = _box(bx0, -45.5, by0, by1, BODY_Z0 + 4.0, bz0 + 1.0)
    with bd.BuildPart() as bp1:
        with bd.BuildSketch(bd.Plane.YZ.offset(-51.5)):
            with bd.BuildLine():
                bd.Polyline((-164.20, 222.20), (-154.80, 222.20), (-164.20, 212.75), (-164.20, 222.20))
            bd.make_face()
        bd.extrude(amount=(x_flange - 0.15) - (-51.5))
    with bd.BuildPart() as bp2:
        with bd.BuildSketch(bd.Plane.YZ.offset(-51.5)):
            with bd.BuildLine():
                bd.Polyline((-145.40, 222.20), (-154.80, 222.20), (-145.40, 212.75), (-145.40, 222.20))
            bd.make_face()
        bd.extrude(amount=(x_flange - 0.15) - (-51.5))
    b03_full = b03.part + wing_plate + top_cap_hood + rear_lip + bridge_spine + cuboid_base + bp1.part + bp2.part
    # Tool-less snap-fit pockets in R42 front (-Y) & rear (+Y) walls (100% clear of the +X column spine!):
    # - +Y rear wall (-125.2..-122.0): horizontal slide-in mortise slot for R43's alignment tongue
    # - -Y front wall (-168.0..-164.8): thumb-release latch window for R43's compliant PETG snap-barb (well above R42-B01 @ Z=187)
    b03_full = b03_full - _box(-100.2, -83.8, by1 - 3.4, by1 - 1.0, bz1 - 5.2, bz1 - 2.4)
    b03_full = b03_full - _box(-99.2, -84.8, by0 - 0.2, by0 + 3.4, bz1 - 9.0, bz1 - 4.4)
    b03_full = b03_full - _box(bx0 + 6.5, bx1 - 6.5, by0 + 3.2, by1 - 3.2, bz0 + 3.5, bz1 + 2.0)
    # Cut matching -X drop-in dovetail pockets (0 wing bolts!)
    b03_full = b03_full - _dovetail_pocket_cut(-1, clr=0.25)
    # Integrated compliant PETG thumb-release snap-latch on R42 front wing flange (X = -37.2..-31.2, Z = 132.5..166.0):
    # Leaves a thick 3.15 mm solid edge pillar (X = -29.8..-26.65) so there is zero thin sliver!
    b03_full = b03_full - _box(-38.6, -29.8, -173.0, -164.0, 131.5, 166.0)
    b03_full = b03_full - _box(-38.6, -37.2, -176.2, -164.0, 131.5, 166.0)
    b03_full = b03_full - _box(-31.2, -29.8, -176.2, -164.0, 131.5, 166.0)
    # - Add inward catch barb (sits cleanly inside R40's front notch Z = 137.6..143.4, roof to 146.0) with 45-deg slopes (0.00 g support)
    with bd.BuildPart() as _w_barb:
        with bd.BuildSketch(bd.Plane.YZ.offset(-37.2)):
            with bd.BuildLine():
                bd.Polyline(
                    (-173.2, 137.8), (-173.2, 145.0), (-164.15, 145.0),
                    (-162.0, 142.85), (-162.0, 139.95), (-164.15, 137.8),
                    (-173.2, 137.8),
                )
            bd.make_face()
        bd.extrude(amount=6.0)
    b03_full = b03_full + _w_barb.part
    # Open-top U-slot for VBAT/GND 16 AWG leads + 5015 blower power (X=-58..-44, Z=208..228, replaces old duplicate window)
    b03_full = b03_full - _box(-58.0, -44.0, -182.0, -158.0, 208.0, 228.0)
    b03_part = O.engrave(b03_full, f"{BODY_IDS['battery_box']}-{O.BATCH}", (-94.5, by0, 187.0), (1, 0, 0), (0, -1, 0), 4.0)

    # Tool-less snap-fit Battery Pod Lid R43 (prints upside-down at Z=226.0 with 0.00 g support!):
    # - +Y rear slide-in tongue engages R42's rear mortise; press -Y front thumb-latch and pull straight forward (-Y) clear of spine!
    with bd.BuildPart() as _t_bp:
        with bd.BuildSketch(bd.Plane.YZ.offset(-99.6)):
            with bd.BuildLine():
                bd.Polyline(
                    (by1 - 5.4, bz1 + 0.25), (by1 - 3.4, bz1 + 0.25), (by1 - 3.4, bz1 - 2.65),
                    (by1 - 1.3, bz1 - 2.65), (by1 - 1.3, bz1 - 4.95), (by1 - 3.4, bz1 - 4.95),
                    (by1 - 5.4, bz1 - 2.95), (by1 - 5.4, bz1 + 0.25),
                )
            bd.make_face()
        bd.extrude(amount=15.2)
    with bd.BuildPart() as _l_bp:
        with bd.BuildSketch(bd.Plane.YZ.offset(-98.6)):
            with bd.BuildLine():
                bd.Polyline(
                    (by0 + 3.45, bz1 + 0.25), (by0 + 5.25, bz1 + 0.25), (by0 + 5.25, bz1 - 8.75),
                    (by0 + 3.45, bz1 - 8.75), (by0 + 1.95, bz1 - 7.25), (by0 + 1.95, bz1 - 4.70),
                    (by0 + 3.45, bz1 - 4.70), (by0 + 3.45, bz1 + 0.25),
                )
            bd.make_face()
        bd.extrude(amount=13.2)
    lid = (
        _box(bx0, bx1 - 0.15, by0, by1, bz1 + 0.15, bz1 + 3.65)
        + _box(bx1 - 0.5, -44.65, -138.85, by1, bz1 + 0.15, bz1 + 3.65)
        + _box(bx0 + 6.7, bx1 - 6.7, by0 + 3.4, by1 - 3.4, bz1 - 1.5, bz1 + 0.25)
        + _t_bp.part
        + _l_bp.part
    )
    lid_part = O.engrave(lid, f"{BODY_IDS['battery_lid']}-{O.BATCH}", (-94.5, -149.0, bz1 + 3.65), (1, 0, 0), (0, 1, 0), 4.0)

    # 4S2P 18650 pack (2x4 lying along X: 66.5 x 37.6 x 74.8 mm) + 4S 40A BMS (60 x 45 x 4 mm) on top
    cx = 0.5 * ((bx0 + 6.5) + (bx1 - 6.5))
    cy = 0.5 * ((by0 + 5.25) + (by1 - 5.4))         # centered in the 47.35 mm clear zone between R43 barb & tongue
    fz = bz0 + 3.5 + 0.5                            # 0.5 mm foam pad on floor (Z=136.0)
    bat_pack = _box(cx - 33.25, cx + 33.25, cy - 18.8, cy + 18.8, fz, fz + 74.8)
    ctrl_pcb = _box(cx - 30.0, cx + 30.0, cy - 22.5, cy + 22.5, fz + 75.5, fz + 79.5)
    return b03_part, lid_part, bd.Compound(children=[bat_pack, ctrl_pcb], label="Battery_Pack_And_PCB")


def build_tray_and_picker():
    """B04 Compact 3D-Printed Ribbed PETG Tray (180 x 175 mm) + 2-Stage Telescopic Arms + Flip Fingers."""
    z_t = TRAY_TOP_Z

    # 3D-printed ribbed PETG tray (replaces heavy plywood slab; prints 1-piece on 220x220 bed!)
    with bd.BuildPart() as b04:
        # Top flat 4.0 mm deck plate (Z = 174..178 mm)
        with bd.Locations((TRAY_X0, TRAY_Y0, z_t - TRAY_DECK_T)):
            bd.Box(TRAY_W, TRAY_D, TRAY_DECK_T, align=(bd.Align.MIN,) * 3)
        # Perimeter stiffening skirt (8 mm wide x 8 mm deep, Z = 166..174.1 mm)
        for rx0, rx1, ry0, ry1 in (
            (TRAY_X0, TRAY_X1, TRAY_Y0, TRAY_Y0 + 8.0),
            (TRAY_X0, TRAY_X1, TRAY_Y1 - 8.0, TRAY_Y1),
            (TRAY_X0, TRAY_X0 + 8.0, TRAY_Y0 + 8.0, TRAY_Y1 - 8.0),
            (TRAY_X1 - 8.0, TRAY_X1, TRAY_Y0 + 8.0, TRAY_Y1 - 8.0),
        ):
            with bd.Locations((rx0, ry0, TRAY_RIB_Z0)):
                bd.Box(rx1 - rx0, ry1 - ry0, (z_t - TRAY_DECK_T) - TRAY_RIB_Z0 + 0.1, align=(bd.Align.MIN,) * 3)
        # Structural X & Y cross-ribs spreading load smoothly from the Y-fork load-cell mount (X = 100..136, Y = -188..-128)
        for ry_c in (COL_YC, -110.0, -205.0):
            with bd.Locations((TRAY_X0 + 8.0, ry_c - 3.0, TRAY_RIB_Z0)):
                bd.Box(TRAY_W - 16.0, 6.0, (z_t - TRAY_DECK_T) - TRAY_RIB_Z0 + 0.1, align=(bd.Align.MIN,) * 3)
        for rx_c in (114.0, BXR, TRAY_X1 - 35.0):
            with bd.Locations((rx_c - 3.0, TRAY_Y0 + 8.0, TRAY_RIB_Z0)):
                bd.Box(6.0, TRAY_D - 16.0, (z_t - TRAY_DECK_T) - TRAY_RIB_Z0 + 0.1, align=(bd.Align.MIN,) * 3)
        # OP0019 Live Wishbone mounting pads under B04 (4x wide points: (137.5, ±) & (208.5, ±))
        for tx, ty in ((137.5, -202.0), (137.5, -114.0), (208.5, -174.0), (208.5, -142.0)):
            with bd.Locations((tx, ty, TRAY_RIB_Z0)):
                bd.Cylinder(8.0, (z_t - TRAY_DECK_T) - TRAY_RIB_Z0 + 0.1, align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN))
            with bd.Locations((tx, ty, TRAY_RIB_Z0 - 0.5)):
                bd.Cylinder(2.20, 7.0, align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN), mode=bd.Mode.SUBTRACT)
            with bd.Locations((tx, ty, TRAY_RIB_Z0 + 2.35)):
                with bd.BuildSketch():
                    bd.RegularPolygon(radius=7.30 / math.sqrt(3.0), side_count=6, rotation=0.0)
                bd.extrude(amount=3.3, mode=bd.Mode.SUBTRACT)
            slot_dy = -12.0 if ty < -158.0 else 12.0
            with bd.Locations((tx - 3.65, min(ty, ty + slot_dy), TRAY_RIB_Z0 + 2.35)):
                bd.Box(7.30, abs(slot_dy), 3.3, align=(bd.Align.MIN,) * 3, mode=bd.Mode.SUBTRACT)
        # Built-in rear/front raised lip stops (no separate screws needed)
        for sx in (-46.0, 46.0):
            with bd.Locations((BXR + sx - 7.0, BASKET_TRAY_Y0 - 6.0, z_t)):
                bd.Box(14.0, 6.0, 12.0, align=(bd.Align.MIN,) * 3)
    tray = O.engrave(b04.part, f"{BODY_IDS['tray']}-{O.BATCH}", (BXR, TRAY_Y0, 170.0), (1, 0, 0), (0, -1, 0), 3.4)

    tray_hw = _box(BXR - 54.0, BXR - 36.0, BASKET_TRAY_Y0, BASKET_TRAY_Y0 + 6.4, z_t + 0.05, z_t + 10.05)

    outer_parts, mid_parts, in_parts, belts_list, servo_parts = [], [], [], [], []
    fingers_local = {-1: [], 1: []}
    out_z0, out_z1 = z_t + 22.0, z_t + 30.0
    mid_z0, mid_z1 = z_t + 34.0, z_t + 42.0
    in_z0, in_z1 = z_t + 46.0, z_t + 54.0
    zc_fs = z_t + FS_ZT

    for sgn in (-1, 1):
        xa = BXR + sgn * ARM_DX_IN if sgn > 0 else BXR - ARM_DX_OUT
        xb = xa + ARM_W
        # Fixed outer 13 x 8 bar + support posts on B04 printed deck
        outer_parts.append(_box(xa, xb, ARM_MID_Y0, ARM_TIP0, out_z0, out_z1))
        outer_parts.append(_box(xa, xb, ARM_MID_Y0, ARM_MID_Y0 + 14.0, z_t, out_z0))
        outer_parts.append(_box(xa, xb, ARM_TIP0 - 12.0, ARM_TIP0, z_t, out_z0))
        outer_parts.append(_box(xa, xb, TRAY_Y0, TRAY_Y0 + 6.0, z_t, zc_fs + 8.0))
        # Stage 1 GT2 belt side loop
        bx0 = (xb + 0.5) if sgn > 0 else (xa - 4.5)
        belts_list.append(_box(bx0, bx0 + 4.0, TRAY_Y0 - 6.0, ARM_TIP0, z_t + 10.0, z_t + 28.0))

        # Middle sliding bar + PTFE pads
        mid_parts.append(_box(xa, xb, ARM_MID_Y0, ARM_TIP0, mid_z0, mid_z1))
        mid_parts.append(_box(xa, xb, ARM_MID_Y0, ARM_TIP0, out_z1, mid_z0))

        # Inner extending bar + telescoping finger rod
        in_parts.append(_box(xa, xb, ARM_MID_Y0, ARM_TIP0, in_z0, in_z1))
        in_parts.append(_box(xa, xb, ARM_MID_Y0, ARM_TIP0, mid_z1, in_z0))
        xc_arm = (xa + xb) / 2.0
        in_parts.append(_box(xa, xb, ARM_TIP0 - 10.0, ARM_TIP0 - 4.0, in_z1, zc_fs + 7.0))
        in_parts.append(_box(xa, xb, ARM_MID_Y0, ARM_MID_Y0 + 6.0, in_z1, zc_fs + 7.0))
        in_parts.append(_box(xc_arm - 4.0, xc_arm + 4.0, ARM_MID_Y0 - 6.0, ARM_TIP0 + 4.0, zc_fs - 4.0, zc_fs + 4.0))

        for fy in (ARM_TIP0 - FINGER_T, ARM_TIP0 - REAR_OFF - FINGER_T):
            fingers_local[sgn].append(_box(-4.0, 4.0, fy, fy + FINGER_T, -4.0, FINGER_L))

    # Cross shaft + Servo 1 under printed tray front + Servo 2 on left front post
    outer_parts.append(_cyl_axis(4.0, TRAY_X0 - 4.0, TRAY_X1 + 4.0, "x", TRAY_Y0 - 6.0, z_t + 18.0))
    sx0 = BXR - 36.0
    servo_parts.append(_box(sx0, sx0 + 20.0, TRAY_Y0 - 26.0, TRAY_Y0 + 14.0, TRAY_RIB_Z0 - 34.0, TRAY_RIB_Z0))
    fx = BXR - ARM_DX_IN - ARM_W / 2.0 - 21.0
    servo_parts.append(_box(fx - 6.0, fx + 17.0, TRAY_Y0 - 26.0, TRAY_Y0 + 2.0, zc_fs - 6.0, zc_fs + 6.0))
    belts_list.append(_box(fx, BXR + ARM_DX_IN + ARM_W / 2.0, TRAY_Y0 + 7.0, TRAY_Y0 + 11.0, zc_fs - 7.0, zc_fs + 7.0))

    return {
        "tray_deck": tray,
        "tray_stops": tray_hw,
        "arms_outer": bd.Compound(children=outer_parts, label="Picker_Outer_Fixed_Stage"),
        "arms_mid": bd.Compound(children=mid_parts, label="Picker_Middle_Stage"),
        "arms_in": bd.Compound(children=in_parts, label="Picker_Inner_Stage"),
        "fingers_left": bd.Compound(children=fingers_local[-1], label="Picker_Left_Fingers"),
        "fingers_right": bd.Compound(children=fingers_local[1], label="Picker_Right_Fingers"),
        "picker_belts": bd.Compound(children=belts_list, label="Picker_GT2_Belts"),
        "picker_servos": bd.Compound(children=servo_parts, label="Picker_Servos_1_2"),
    }


def build_reference_env():
    """Reference compact prototype basket (140 x 130 x 80 mm) + matched Shelf 1 prototype rack bay."""
    basket = _box(BXR - BASKET_W / 2, BXR + BASKET_W / 2, BASKET_TRAY_Y0, BASKET_TRAY_Y0 + BASKET_D,
                  TRAY_TOP_Z + 1.0, TRAY_TOP_Z + 1.0 + BASKET_H)
    rack_solids = [
        _box(BXR - RACK_HALF_OPEN - 38.0, BXR - RACK_HALF_OPEN, 0.0, 38.0, 0.0, 500.0),
        _box(BXR + RACK_HALF_OPEN, BXR + RACK_HALF_OPEN + 38.0, 0.0, 38.0, 0.0, 500.0),
        _box(BXR - RACK_HALF_OPEN - 38.0, BXR + RACK_HALF_OPEN + 38.0, 0.0, 180.0, TRAY_TOP_Z - 3.0, TRAY_TOP_Z),
    ]
    return basket, bd.Compound(children=rack_solids, label="Ref_Prototype_Shelf1_Rack_Bay")


def check_body_clearances(parts: dict):
    """Verify 0 collisions across body attachment parts AND against H1/H2 pods & rails."""
    import build_option1_dual_legs as DL

    def overlap(a, b):
        ba, bb = a.bounding_box(), b.bounding_box()
        if (ba.min.X > bb.max.X or bb.min.X > ba.max.X or ba.min.Y > bb.max.Y or bb.min.Y > ba.max.Y
                or ba.min.Z > bb.max.Z or bb.min.Z > ba.max.Z):
            return 0.0
        inter = a.intersect(b)
        return sum(s.volume for s in inter.solids()) if inter is not None and hasattr(inter, "solids") else 0.0

    bad = []
    pairs = [
        ("body_collar", "column_stub"),
        ("body_collar", "anti_crush_plug"),
        ("body_collar", "tray_boom"),
        ("body_collar", "battery_pod"),
        ("tray_boom", "load_cell"),
        ("tray_boom", "live_wishbone"),
        ("tray_boom", "tray_deck"),
        ("load_cell", "live_wishbone"),
        ("load_cell", "tray_deck"),
        ("live_wishbone", "tray_deck"),
        ("battery_pod", "battery_pack"),
        ("battery_pod", "battery_lid"),
        ("battery_lid", "battery_pack"),
        ("tray_deck", "arms_outer"),
        ("arms_outer", "arms_mid"),
        ("arms_mid", "arms_in"),
        ("tray_deck", "picker_servos"),
    ]
    for ka, kb in pairs:
        v = overlap(parts[ka], parts[kb])
        if v > 1e-3:
            bad.append((ka, kb, v))

    # the real legs: lower pod MIRRORED (DL.HUB_BASE), every pod part incl. its column bolts / nuts / washers, the fixed
    # parts once, the turning parts over the whole swivel 0 .. -90 deg
    pod_parts = O.build_assembled_parts()
    body_solid_keys = ("body_collar", "body_fasteners", "tray_boom", "live_wishbone", "load_cell", "tray_deck", "battery_pod", "battery_lid", "picker_servos")
    fixed_pk = ("body_mount", "bearing_bot", "bearing_top", "m8_hardware", "servo_body", "fasteners_fixed", "gear_20t", "alum_horn",
                "servo_spline", "fasteners_gear")
    turn_pk = ("gantry_plate", "v_wheels", "motor_housing", "motor_shaft", "pinion", "retainer", "bearing_pinion", "carriage_pod",
               "motor_cap", "pinion_cover", "fasteners_turn", "screws_cap", "screw_pinion")
    for tag, key, zc in (("H2_lower", "lower", JZ_LO), ("H1_upper", "upper", JZ_UP)):
        base = DL.HUB_BASE[key]
        for sw_deg in (0.0, -15.0, -30.0, -45.0, -60.0, -75.0, -90.0):
            loc = DL.hub_world_loc(zc, base + sw_deg, 0.0)
            pks = [(pk, DL.hub_world_loc(zc, base, 0.0)) for pk in fixed_pk if sw_deg == 0.0] + [(pk, loc) for pk in turn_pk]
            for pk, lc in pks:
                if pk not in pod_parts:
                    continue
                ps = DL.to_hub(pod_parts[pk], lc)
                for bk in body_solid_keys:
                    v = overlap(parts[bk], ps)
                    if v > 1e-3:
                        bad.append((bk, f"{tag}_sw{int(sw_deg)}_{pk}", v))

    # picker reach: put-back leaves the basket at y 2..132 on the shelf; at full stroke the tip finger is behind it and the
    # rear finger in front of it, 1 mm each side; at rest the basket sits between the fingers with 1 mm each side
    tip_in = ARM_TIP0 - FINGER_T                         # tip finger's inner face at rest (-79)
    rear_in = ARM_TIP0 - REAR_OFF                        # rear finger's inner face at rest (-211)
    b0, b1 = BASKET_TRAY_Y0, BASKET_TRAY_Y0 + BASKET_D
    shelf0 = b0 + EXTEND_MAX
    reach = [("basket on the tray between the fingers (1 mm each side)", b1 <= tip_in - 0.9 and b0 >= rear_in + 0.9),
             ("put-back: basket fully on the shelf (front y >= 1)", shelf0 >= 1.0),
             ("pick: tip finger behind the basket on the shelf", tip_in + EXTEND_MAX >= shelf0 + BASKET_D + 0.9),
             ("pick: rear finger in front of it", rear_in + EXTEND_MAX <= shelf0 - 0.9),
             ("inner bar keeps >= 30 mm overlap in the middle bar", ARM_L - EXTEND_MAX / 2.0 >= 30.0)]
    for txt, good in reach:
        print(f"  reach: {txt}: {'ok' if good else 'FAIL'}")
        if not good:
            bad.append(("picker reach", txt, 0.0))

    rail_zone = _box(-200.0, 500.0, -60.0, -40.0, 0.0, 500.0)
    for bk in body_solid_keys + ("arms_outer",):
        v = overlap(parts[bk], rail_zone)
        if v > 1e-3:
            bad.append((bk, "rail_zone_Y_-60..-40", v))
    for bk in body_solid_keys + ("arms_outer",):
        v = overlap(parts[bk], parts["ref_rack_bay"])
        if v > 1e-3:
            bad.append((bk, "ref_rack_bay", v))

    if bad:
        for item in bad:
            print("  COLLISION:", item)
    else:
        print("RESULT: OK - 0 collisions across B01/B02/B03/B04 printed body, load cell, picker, rails, rack, and H1/H2 pods")
    return len(bad) == 0


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    os.makedirs(SIM_MESH_DIR, exist_ok=True)

    col_stub, plug = build_column_stub_and_plug()
    collar, fast_col = build_body_column_collar()
    boom, live_wish, load_cell, lc_hw = build_tray_boom_and_loadcell()
    bat_box, bat_lid, bat_pack = build_battery_pod()
    picker = build_tray_and_picker()
    basket, rack = build_reference_env()
    for lbl, part in (("B01_collar", collar), ("B02_boom", boom), ("B03_bat", bat_box), ("B03L_lid", bat_lid), ("B04_tray", picker["tray_deck"]), ("B05_wishbone", live_wish)):
        assert len(part.solids()) == 1, f"{lbl} expected 1 solid, got {len(part.solids())}"
        assert part.bounding_box().min.Z >= 126.0, f"{lbl} stray below-body geometry Zmin={part.bounding_box().min.Z}"
    fast = bd.Compound(children=[*fast_col.solids(), *lc_hw.solids()], label="Body_And_LoadCell_Fasteners")

    export_map = {
        "column_stub": col_stub,
        "anti_crush_plug": plug,
        "body_collar": collar,
        "body_fasteners": fast,
        "tray_boom": boom,
        "live_wishbone": live_wish,
        "load_cell": load_cell,
        "battery_pod": bat_box,
        "battery_lid": bat_lid,
        "battery_pack": bat_pack,
        **picker,
        "ref_basket": basket,
        "ref_rack_bay": rack,
    }
    for k, shape in export_map.items():
        bd.export_stl(shape, os.path.join(SIM_MESH_DIR, f"{k}.stl"), tolerance=0.05, angular_tolerance=0.2)

    bd.export_stl(collar, os.path.join(OUT_DIR, f"opt1_body_column_collar_{BODY_IDS['collar']}.stl"), tolerance=0.01, angular_tolerance=0.1)
    bd.export_stl(boom, os.path.join(OUT_DIR, f"opt1_body_tray_boom_{BODY_IDS['boom']}.stl"), tolerance=0.01, angular_tolerance=0.1)
    bd.export_stl(bat_box, os.path.join(OUT_DIR, f"opt1_body_battery_pod_{BODY_IDS['battery_box']}.stl"), tolerance=0.01, angular_tolerance=0.1)
    bd.export_stl(bat_lid, os.path.join(OUT_DIR, f"opt1_body_battery_lid_{BODY_IDS['battery_lid']}.stl"), tolerance=0.01, angular_tolerance=0.1)
    bd.export_stl(picker["tray_deck"], os.path.join(OUT_DIR, f"opt1_body_printed_tray_{BODY_IDS['tray']}.stl"), tolerance=0.01, angular_tolerance=0.1)
    bd.export_stl(live_wish, os.path.join(OUT_DIR, f"opt1_body_live_wishbone_{BODY_IDS['wishbone']}.stl"), tolerance=0.01, angular_tolerance=0.1)
    bd.export_stl(plug, os.path.join(OUT_DIR, "opt1_body_anticrush_plug_P07B.stl"), tolerance=0.01, angular_tolerance=0.1)
    print(f"Exported {len(export_map)} body viewer meshes to {SIM_MESH_DIR}")

    step_path = os.path.join(OUT_DIR, "opt1_body_assembly.step")
    bd.export_step(bd.Compound(children=list(export_map.values()), label="Option1_Body_Assembly"), step_path)
    print(f"Exported STEP assembly -> {step_path}")

    ok = check_body_clearances(export_map)
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
