"""Fitted, 0-gap PCB casings, wire-routing channels, and board models for Zone A (body_board), Zone C (H2 leg_hub), and Zone D (H1 leg_hub).

What it is: reusable CAD builder for the three electronics mounts (flush against R40, P10-UP, and P10-LO with
0 gaps, rigid >= 4.0 mm walls, 8 mm U-channel wire guides + zip-tie strain-relief bridges for the 12-wire
JST-XH swivel umbilical, and zero new holes in printed parts).
How to use: import `build_pcb_mounts()` from `build_forklift_robot_full.py` (or run standalone to inspect).
What it expects: `cad/build_option1_body.py` (column/collar dimensions) and `pcb/{body_board,leg_hub}/*.py`
(exact BOARD_W, BOARD_H, MOUNT_HOLES).
"""

import os
import sys

import build123d as bd

CAD_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(CAD_DIR)
for p in (CAD_DIR, os.path.join(REPO_ROOT, "pcb", "body_board"), os.path.join(REPO_ROOT, "pcb", "leg_hub")):
    if p not in sys.path:
        sys.path.insert(0, p)

import build_option1_body as OB
import body_board as BB
import leg_hub as LH

# body_board (126 x 96 mm) is mounted vertically (rotated 90 deg: 96 mm along X, 126 mm along Z)
BODY_W = BB.BOARD_H                    # 96.0 mm along X
BODY_H = BB.BOARD_W                    # 126.0 mm along Z
BODY_HOLES = [(hy, hx) for hx, hy in BB.MOUNT_HOLES]

LEG_W = LH.BOARD_W                     # 44.0 mm
LEG_H = LH.BOARD_H                     # 34.0 mm
LEG_HOLES = list(LH.MOUNT_HOLES)

BACK_T = 5.0                           # rigid 5 mm backing plate (not bendable by hand)
WALL_T = 4.0
MARGIN = 3.0                           # 3.0 mm clearance on all 4 sides around PCB
STANDOFF_H = 5.0
PCB_T = 1.6


def _box(x0, x1, y0, y1, z0, z1):
    return bd.Box(x1 - x0, y1 - y0, z1 - z0, align=(bd.Align.MIN,) * 3).moved(bd.Location((x0, y0, z0)))


def _cyl_y(r, y0, y1, cx, cz):
    return bd.Cylinder(r, y1 - y0, align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN)).moved(
        bd.Location((cx, y0, cz), (-90, 0, 0))
    )


def _wire_guide_v(x0, y_back, z0, z1, ch_w=9.0, ch_d=9.0):
    """Vertical 8-9 mm U-channel wire guide + zip-tie strain-relief bridge (>= 4.0 mm walls)."""
    w = ch_w + 2.0 * WALL_T
    outer = _box(x0, x0 + w, y_back - ch_d - WALL_T, y_back, z0, z1)
    slot = _box(x0 + WALL_T, x0 + WALL_T + ch_w, y_back - ch_d - WALL_T - 0.5, y_back - WALL_T, z0 - 0.5, z1 + 0.5)
    # Zip-tie retention bridges across the open -Y face at 25% and 75% height
    h = z1 - z0
    b1 = _box(x0, x0 + w, y_back - ch_d - WALL_T, y_back - ch_d, z0 + 0.2 * h, z0 + 0.2 * h + 8.0)
    b2 = _box(x0, x0 + w, y_back - ch_d - WALL_T, y_back - ch_d, z0 + 0.7 * h, z0 + 0.7 * h + 8.0)
    return (outer - slot) + b1 + b2


def _pcb_casing_and_board(x0, z0, y_flush, w, h, holes, comp_h, label_prefix):
    """Build a 0-gap flush backing plate + standoffs + CAD collision envelope for the PCB."""
    ox0, ox1 = x0 - MARGIN, x0 + w + MARGIN
    oz0, oz1 = z0 - MARGIN, z0 + h + MARGIN
    y_inner_back = y_flush - BACK_T

    casing = _box(ox0, ox1, y_inner_back, y_flush, oz0, oz1)

    # Internal M3 standoffs protruding from y_inner_back toward -Y
    y_pcb_back = y_inner_back - STANDOFF_H
    for hx, hy in holes:
        cx, cz = x0 + hx, z0 + hy
        st = _cyl_y(3.2, y_pcb_back, y_inner_back + 0.2, cx, cz) - _cyl_y(1.4, y_pcb_back - 0.5, y_inner_back + 0.3, cx, cz)
        casing = casing + st

    # PCB FR4 + component collision envelope
    y_pcb_front = y_pcb_back - PCB_T
    fr4 = _box(x0, x0 + w, y_pcb_front, y_pcb_back, z0, z0 + h)
    inset = min(10.0, w * 0.2, h * 0.2)
    comp = _box(x0 + inset, x0 + w - inset, y_pcb_front - comp_h, y_pcb_front, z0 + inset, z0 + h - inset)
    board = bd.Compound(children=[fr4, comp], label=f"{label_prefix}_Board")
    return casing, board


def build_pcb_mounts():
    """Return dict of 0-gap fitted casings (with 3D wire-routing channels) and PCB envelopes."""
    # 1. Zone A: body_board (96 x 126 mm rotated) flush on R40 back face (Y = -177.0, 0 gap)
    bx0 = -46.0                        # -46.0 .. +50.0 (casing -49.0 .. +53.0; 2.5 mm clear of R42 at X=-51.5)
    bz0 = 115.0                        # 115.0 .. 241.0 (clear of P10-LO <= 105 and P10-UP >= 255)
    body_case, body_board = _pcb_casing_and_board(
        bx0, bz0, y_flush=-177.0, w=BODY_W, h=BODY_H, holes=BODY_HOLES, comp_h=14.0, label_prefix="Body_PCB"
    )
    # Counterbored clearance pockets for R40's 4x M4 column bolts (X=+-12, Z=140, 214) + R41's 2x M4 bolts (X=32.5, Z=146, 210)
    for sx in (-12.0, 12.0):
        for sz in OB.BODY_COL_BOLTS_Z:
            body_case = body_case - _cyl_y(5.2, -183.5, -176.5, sx, sz)
    for sz in (146.0, 210.0):
        body_case = body_case - _cyl_y(4.2, -183.5, -176.5, 32.5, sz)
    # Side wrap lip hugging R40's -X edge (X=-44.6) + wire-routing U-channel & zip-tie bridges on -X side for H1/H2 umbilicals
    body_case = body_case + _box(-48.6, -44.6, -182.0, -172.0, 128.0, 226.0)
    body_case = body_case + _wire_guide_v(-49.0, -182.0, 195.0, 241.0)   # H1 upper umbilical guide
    body_case = body_case + _wire_guide_v(-49.0, -182.0, 115.0, 161.0)   # H2 lower umbilical guide
    body_case.label = "PCB_Body_Casing_ZoneA"

    # 2. Zone D: H1 (upper) passive leg_hub (44 x 34 mm) flush on P10-UP strap (Y = -173.8, Z between M4 bolts)
    ux0 = -LEG_W / 2.0                 # -22.0 .. +22.0
    uz0 = 282.0                        # 282.0 .. 316.0 (between H1 M4 bolts Z=268.33 & 328.33)
    up_case, up_board = _pcb_casing_and_board(
        ux0, uz0, y_flush=-173.8, w=LEG_W, h=LEG_H, holes=LEG_HOLES, comp_h=12.0, label_prefix="H1_Leg_Hub"
    )
    # Wire-routing U-channel + zip-tie anchor guiding the 12-wire sleeve down from J1 toward the body swivel loop
    up_case = up_case + _wire_guide_v(-25.0, -178.8, 256.0, 282.0)
    up_case.label = "PCB_H1_Leg_Hub_ZoneD"

    # 3. Zone C: H2 (lower) passive leg_hub (44 x 34 mm) flush on P10-LO strap (Y = -173.8, clear below M4 bolt Z=92.0)
    lx0 = -LEG_W / 2.0                 # -22.0 .. +22.0
    lz0 = 46.0                         # 46.0 .. 80.0 (below H2 M4 bolt Z=92.0)
    lo_case, lo_board = _pcb_casing_and_board(
        lx0, lz0, y_flush=-173.8, w=LEG_W, h=LEG_H, holes=LEG_HOLES, comp_h=12.0, label_prefix="H2_Leg_Hub"
    )
    # Wire-routing U-channel + zip-tie anchor guiding the 12-wire sleeve up from J1 toward the body swivel loop
    lo_case = lo_case + _wire_guide_v(-25.0, -178.8, 80.0, 106.0)
    lo_case.label = "PCB_H2_Leg_Hub_ZoneC"

    return {
        "pcb_body_mount": body_case,
        "pcb_body_board": body_board,
        "pcb_leg_up_mount": up_case,
        "pcb_leg_up_board": up_board,
        "pcb_leg_lo_mount": lo_case,
        "pcb_leg_lo_board": lo_board,
    }


if __name__ == "__main__":
    out = build_pcb_mounts()
    for k, v in out.items():
        print(f"{k:20s}: {v.bounding_box()}")
