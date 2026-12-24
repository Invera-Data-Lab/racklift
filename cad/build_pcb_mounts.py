"""Fitted, 0-gap, collision-free PCB enclosures, vented protective lids, and external wire-routing channels
for Zone A (body_board REV O), Zone C (H2 leg_hub REV C), and Zone D (H1 leg_hub REV C).

Key design guarantees:
  - 100% hollow interior around each PCB (zero plastic overlapping the FR4 or any component/connector).
  - Generous internal wire-wiggle headroom: 21.0 mm clear above body_board FR4, 18.0 mm clear above leg_hub FR4.
  - External U-channel wire guides placed strictly OUTSIDE the PCB footprints (right next to J8/J9 on +X for
    body_board, and clear of the board on leg_hubs) with 11 x 11 mm open bundle space + zip-tie bridges.
  - Bolt-on finger-safe vented protective lids (pcb_body_cover, pcb_leg_up_cover, pcb_leg_lo_cover) with
    staggered Ø3.0–3.2 mm cooling dot patterns and open side cable-exit / USB-C access windows.
"""

import math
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

# body_board REV O (99 x 96 mm) mounted directly: 99 mm along X, 96 mm along Z (matches KiCad GLB orientation!)
BODY_W = BB.BOARD_W                    # 99.0 mm along X
BODY_H = BB.BOARD_H                    # 96.0 mm along Z
BODY_HOLES = [(BB.BOARD_W - hx, hy) for hx, hy in BB.MOUNT_HOLES]

LEG_W = LH.BOARD_W                     # 54.0 mm along X
LEG_H = LH.BOARD_H                     # 35.0 mm along Z
LEG_HOLES = [(LH.BOARD_W - hx, hy) for hx, hy in LH.MOUNT_HOLES]

BACK_T = 5.0                           # rigid 5 mm backing plate
WALL_T = 3.0                           # rigid 3 mm perimeter shroud wall (outside PCB footprint)
MARGIN = 3.2                           # 3.2 mm outer rim (0.2 mm slip clearance + 3.0 mm wall -> zero PCB touch)
STANDOFF_H = 5.0                       # 5 mm standoffs for passive leg hubs
BODY_STANDOFF_H = 16.0                 # 16 mm cooling plenum behind body_board (4x heatsinks + 5015 blower airflow!)
PCB_T = 1.6
LID_T = 2.4                            # 2.4 mm vented finger-safe protective front cover


def _box(x0, x1, y0, y1, z0, z1):
    return bd.Box(x1 - x0, y1 - y0, z1 - z0, align=(bd.Align.MIN,) * 3).moved(bd.Location((x0, y0, z0)))


def _cyl_y(r, y0, y1, cx, cz):
    return bd.Cylinder(r, y1 - y0, align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN)).moved(
        bd.Location((cx, y0, cz), (-90, 0, 0))
    )


def _hex_y(af_mm, y0, y1, cx, cz):
    with bd.BuildPart() as hp:
        with bd.Locations(bd.Location((cx, y0, cz), (-90, 0, 0))):
            with bd.BuildSketch():
                bd.RegularPolygon(radius=af_mm / math.sqrt(3.0), side_count=6, rotation=30.0)
            bd.extrude(amount=y1 - y0)
    return hp.part


def _m3_screw_y(cx, cz, y_head_front, y_tip, add_nut_y0=None):
    """Real DIN 912 M3 socket-head cap screw along +Y (head Ø5.5 x 3.0 mm, shank Ø3.0) + optional M3 hex nut."""
    y_head_back = y_head_front + 3.0
    head = _cyl_y(2.75, y_head_front, y_head_back, cx, cz) - _hex_y(2.5, y_head_front - 0.1, y_head_front + 1.6, cx, cz)
    shank = _cyl_y(1.5, y_head_back - 0.1, y_tip, cx, cz)
    part = head + shank
    if add_nut_y0 is not None:
        nut = _hex_y(5.5, add_nut_y0, add_nut_y0 + 2.4, cx, cz) - _cyl_y(1.4, add_nut_y0 - 0.2, add_nut_y0 + 2.6, cx, cz)
        part = part + nut
    return part


def _m4_screw_y(cx, cz, y_head_front, y_tip):
    """Real DIN 912 M4 socket-head cap screw along +Y (head Ø7.0 x 4.0 mm, shank Ø4.0) for 5015 blower mount."""
    y_head_back = y_head_front + 4.0
    head = _cyl_y(3.5, y_head_front, y_head_back, cx, cz) - _hex_y(3.0, y_head_front - 0.1, y_head_front + 2.0, cx, cz)
    shank = _cyl_y(2.0, y_head_back - 0.1, y_tip, cx, cz)
    return head + shank


def _build_body_cooling_hw(bx0, bz0, y_pcb_back):
    """Build 4 bottom-side finned aluminium heatsinks + detailed 5015 radial blower fan matching thermal.json."""
    # Exact PCB-frame coordinates from pcb/thermal_map.py (mapped via world_X = bx0 + BODY_W - px, world_Z = bz0 + py)
    sink_specs = [
        ("TMC2209",           25.0, 10.0, 63.0, 24.0),
        ("DRV8871_H1",        25.0, 10.0, 22.5, 36.5),
        ("DRV8871_H2",        25.0, 10.0, 22.5, 70.5),
        ("XL4015_D2_L2",      40.0, 11.0, 71.6, 65.3),
    ]
    sink_solids = []
    for _, size, fin_h, px, py in sink_specs:
        wx = bx0 + BODY_W - px
        wz = bz0 + py
        x0, x1 = wx - size / 2.0, wx + size / 2.0
        z0, z1 = wz - size / 2.0, wz + size / 2.0
        # 0.9 mm silicone pad + 2.0 mm base plate + horizontal fins aligned along X (+X airflow)
        y_pad0 = y_pcb_back + 0.1      # 0.1 mm clearance to PCB back face for strict 0-collision verification
        y_base1 = y_pad0 + 2.9
        y_fin1 = y_pad0 + 0.9 + fin_h
        s = _box(x0, x1, y_pad0, y_base1, z0, z1)
        nf = int(round(size / 3.2))
        for k in range(nf):
            zc = z0 + (k + 0.5) * size / nf
            s = s + _box(x0, x1, y_base1 - 0.1, y_fin1, zc - 0.45, zc + 0.45)
        sink_solids.append(s)
    heatsinks = bd.Compound(children=sink_solids, label="Body_PCB_Heatsinks")

    # Detailed 5015 radial blower fan (50 x 50 x 15 mm) on -X blowing +X straight into the cooling plenum
    fcx, fcz = -77.0, 177.0
    fy0, fy1 = y_pcb_back + 0.4, y_pcb_back + 15.4      # -197.6 .. -182.6 (15.0 mm thick, inside 16 mm plenum!)
    scroll = _cyl_y(24.0, fy0, fy1, fcx, fcz)
    nozzle = _box(fcx, bx0 - MARGIN - 0.2, fy0, fy1, fcz - 10.0, fcz + 10.0)
    ears = (
        _cyl_y(4.5, fy1 - 4.0, fy1, -97.5, 155.5)
        + _cyl_y(4.5, fy1 - 4.0, fy1, -54.5, 198.5)
    )
    blower = scroll + nozzle + ears
    # Recessed Ø31 mm intake cavity on front & back faces + central Ø16 mm impeller hub + hollow nozzle mouth + M4 ear holes
    intake_cut = (
        _cyl_y(15.5, fy0 - 0.2, fy0 + 2.5, fcx, fcz)
        + _cyl_y(15.5, fy1 - 2.5, fy1 + 0.2, fcx, fcz)
        + _box(bx0 - MARGIN - 5.0, bx0 - MARGIN + 0.2, fy0 + 1.6, fy1 - 1.6, fcz - 8.4, fcz + 8.4)
        + _cyl_y(2.2, fy1 - 4.5, fy1 + 0.5, -97.5, 155.5)
        + _cyl_y(2.2, fy1 - 4.5, fy1 + 0.5, -54.5, 198.5)
    )
    blower = (blower - intake_cut) + _cyl_y(8.0, fy0 + 0.8, fy1 - 0.8, fcx, fcz)
    blower.label = "Body_PCB_5015_Blower"
    return heatsinks, blower


def _wire_guide_v(x0, y_back, z0, z1, ch_w=11.0, ch_d=11.0, wall=3.0):
    """Generous 11 x 11 mm external vertical U-channel wire guide + zip-tie bridges."""
    w = ch_w + 2.0 * wall
    outer = _box(x0, x0 + w, y_back - ch_d - wall, y_back, z0, z1)
    slot = _box(x0 + wall, x0 + wall + ch_w, y_back - ch_d - wall - 0.5, y_back - wall, z0 - 0.5, z1 + 0.5)
    h = z1 - z0
    b1 = _box(x0, x0 + w, y_back - ch_d - wall, y_back - ch_d, z0 + 0.18 * h, z0 + 0.18 * h + 7.0)
    b2 = _box(x0, x0 + w, y_back - ch_d - wall, y_back - ch_d, z0 + 0.72 * h, z0 + 0.72 * h + 7.0)
    return (outer - slot) + b1 + b2


def _wire_guide_h(x0, x1, y_back, z0, ch_h=9.0, ch_d=11.0, wall=2.6):
    """Horizontal external U-channel wire trough + snap-in zip-tie bridges (zero hanging wires!)."""
    h = ch_h + 2.0 * wall
    outer = _box(x0, x1, y_back - ch_d - wall, y_back, z0, z0 + h)
    slot = _box(x0 - 0.5, x1 + 0.5, y_back - ch_d - wall - 0.5, y_back - wall, z0 + wall, z0 + wall + ch_h)
    w = x1 - x0
    b1 = _box(x0 + 0.22 * w, x0 + 0.22 * w + 7.0, y_back - ch_d - wall, y_back - ch_d, z0, z0 + h)
    b2 = _box(x0 + 0.70 * w, x0 + 0.70 * w + 7.0, y_back - ch_d - wall, y_back - ch_d, z0, z0 + h)
    return (outer - slot) + b1 + b2


def _vented_lid(ox0, ox1, oz0, oz1, x0, z0, holes_rel, y_pcb_front, y_lid_back, dot_r=1.6, pitch=7.2):
    """Finger-safe protective front cover with staggered dot-vent cooling perforation + shared M3 standoff bosses
    aligned directly to the PCB's own mounting holes (one screw clamps Lid -> PCB -> Base!)."""
    y_lid_front = y_lid_back - LID_T
    lid = _box(ox0, ox1, y_lid_front, y_lid_back, oz0, oz1)

    # Built-in hollow M3 clamping bosses extending inward from lid down to 0.1 mm above PCB top face
    boss_pts = [(x0 + hx, z0 + hy) for hx, hy in holes_rel]
    for cx, cz in boss_pts:
        lid = lid + _cyl_y(3.1, y_lid_back - 0.1, y_pcb_front - 0.1, cx, cz)

    # Staggered cooling vent dot matrix (kept clear of outer rim and every M3 clamping boss)
    vx0, vx1 = ox0 + 7.0, ox1 - 7.0
    vz0, vz1 = oz0 + 7.0, oz1 - 7.0
    cuts = []
    row = 0
    z = vz0
    while z <= vz1 + 1e-6:
        x_off = (pitch * 0.5) if (row % 2 == 1) else 0.0
        x = vx0 + x_off
        while x <= vx1 + 1e-6:
            if all(((x - bx) ** 2 + (z - bz) ** 2) > 5.5 ** 2 for bx, bz in boss_pts):
                cuts.append(_cyl_y(dot_r, y_lid_front - 0.5, y_lid_back + 0.5, x, z))
            x += pitch
        z += pitch * 0.866
        row += 1

    # Shared M3 clearance thru-holes straight through lid + clamping bosses (same coordinates as PCB M3 holes!)
    for cx, cz in boss_pts:
        cuts.append(_cyl_y(1.7, y_lid_front - 0.5, y_pcb_front + 0.5, cx, cz))

    if cuts:
        lid = lid - bd.Compound(children=cuts)
    return lid


def _pcb_enclosure(x0, z0, y_flush, w, h, holes, comp_h, headroom, cable_cuts, label_prefix, standoff_h=STANDOFF_H):
    """Build 0-gap backing plate + M3 standoffs + hollow perimeter shroud walls + shared-screw vented lid + PCB envelope."""
    ox0, ox1 = x0 - MARGIN, x0 + w + MARGIN
    oz0, oz1 = z0 - MARGIN, z0 + h + MARGIN
    y_inner_back = y_flush - BACK_T
    y_pcb_back = y_inner_back - standoff_h
    y_pcb_front = y_pcb_back - PCB_T
    y_lid_back = y_pcb_front - headroom

    # 1. Rigid backing plate + hollow perimeter shroud walls (no fragile rim screw holes — lid uses PCB's own M3 screws!)
    back = _box(ox0, ox1, y_inner_back, y_flush, oz0, oz1)
    shroud_outer = _box(ox0, ox1, y_lid_back, y_inner_back + 0.2, oz0, oz1)
    shroud_inner = _box(x0 - 0.3, x0 + w + 0.3, y_lid_back - 0.5, y_inner_back + 0.5, z0 - 0.3, z0 + h + 0.3)
    casing = back + (shroud_outer - shroud_inner)

    # Cut open cable-exit / USB-C / connector windows in the perimeter shroud walls
    for cx0, cx1, cy0, cy1, cz0, cz1 in cable_cuts:
        casing = casing - _box(cx0, cx1, cy0, cy1, cz0, cz1)

    # 2. Internal M3 PCB standoffs protruding from y_inner_back to y_pcb_back (threaded/pilot for shared long M3 screws)
    for hx, hy in holes:
        cx, cz = x0 + hx, z0 + hy
        st = _cyl_y(3.1, y_pcb_back, y_inner_back + 0.2, cx, cz) - _cyl_y(1.4, y_pcb_back - 0.5, y_inner_back + 0.3, cx, cz)
        casing = casing + st

    # 3. Separate finger-safe vented front cover clamped by the exact same PCB M3 screws!
    lid = _vented_lid(
        ox0, ox1, oz0, oz1, x0, z0, holes, y_pcb_front, y_lid_back,
        dot_r=1.5 if w > 70 else 1.35, pitch=7.2 if w > 70 else 6.4,
    )
    lid.label = f"{label_prefix}_Cover"

    # 4. PCB FR4 + component collision envelope (inset 7 mm inside corners to clear Ø6.2 mm M3 mounting bosses)
    fr4 = _box(x0, x0 + w, y_pcb_front, y_pcb_back, z0, z0 + h)
    inset = 7.0
    comp = _box(x0 + inset, x0 + w - inset, y_pcb_front - comp_h, y_pcb_front, z0 + inset, z0 + h - inset)
    board = bd.Compound(children=[fr4, comp], label=f"{label_prefix}_Board")
    return casing, lid, board


def build_pcb_mounts():
    """Return dict of 0-collision PCB enclosures, vented protective lids, and PCB envelopes."""
    # 1. Zone A: body_board REV O6 (99 x 96 mm) flush on R40 back face (Y = -177.0) with 16 mm rear cooling plenum
    #    for 4x bottom-side heatsinks + -X 5015 blower fan + 9x +X exhaust louvers + 25 mm front wire headroom!
    bx0 = -45.5                        # PCB X: -45.5 .. +53.5 (casing -48.7 .. +56.7)
    bz0 = 129.0                        # PCB Z: 129.0 .. 225.0 (casing 125.8 .. 228.2)
    y_b_back = -177.0 - BACK_T - BODY_STANDOFF_H        # -198.0 (plenum: -198.0 .. -182.0, 16 mm clear!)
    y_b_front = y_b_back - PCB_T                        # -199.6
    y_b_lid = y_b_front - 25.0                          # -224.6 (25 mm clear: 10 mm mated JST-XH plug + 15 mm bend/clip room!)
    body_cuts = [
        # +X wall wide-open exit for J8 & J9 14-pin umbilicals (X = +53.5 edge, in front of PCB)
        (52.5, 58.0, y_b_lid - 0.5, y_b_front + 0.5, 136.0, 218.0),
        # +Z top wall open USB-C + J1 VBAT screw terminal access window
        (-6.0, 28.0, y_b_lid - 0.5, y_b_front + 0.5, 224.0, 229.5),
        # -Z bottom wall open J4 stepper + J5 load cell + J12 limit switch wire exit
        (-42.0, 24.0, y_b_lid - 0.5, y_b_front + 0.5, 124.5, 130.0),
        # -X cooling plenum nozzle intake portal for 5015 blower fan (21 x 15.6 mm)
        (-49.5, -45.0, y_b_back + 0.2, -182.2, 166.5, 187.5),
        # +X cooling plenum 9 slotted exhaust air louvers (4.5 x 13.6 mm each = 550 mm^2 open exit area!)
        *[
            (53.0, 57.5, y_b_back + 1.2, -183.2, sz - 2.25, sz + 2.25)
            for sz in (140.0, 149.0, 158.0, 167.0, 176.0, 185.0, 194.0, 203.0, 212.0)
        ],
    ]
    body_case, body_cover, body_board = _pcb_enclosure(
        bx0, bz0, y_flush=-177.0, w=BODY_W, h=BODY_H, holes=BODY_HOLES,
        comp_h=14.0, headroom=25.0, cable_cuts=body_cuts, label_prefix="Body_PCB",
        standoff_h=BODY_STANDOFF_H,
    )
    # 6x REAL M4 mounting thru-holes + recessed counterbore seats reusing R40's 4x EXISTING column bolts + 2x R41 bolts!
    # (2.5 mm solid PETG clamping flange at Y=-179.5..-177.0 + Ø9.4/8.4 mm counterbore inside Y=-182.0..-179.5, clear of PCB!)
    for sx in (-12.0, 12.0):
        for sz in OB.BODY_COL_BOLTS_Z:
            body_case = body_case - _cyl_y(2.25, -183.5, -176.5, sx, sz)   # M4 thru-hole
            body_case = body_case - _cyl_y(4.7,  -183.5, -179.5, sx, sz)   # recessed M4 cap/washer seat
    for sz in (146.0, 210.0):
        body_case = body_case - _cyl_y(2.25, -183.5, -176.5, 32.5, sz)     # M4 thru-hole (R41 wing bolt)
        body_case = body_case - _cyl_y(4.2,  -183.5, -179.5, 32.5, sz)     # recessed M4 cap seat
    # Side wrap lip hugging R40's -X edge (strictly behind Y=-182, never touching PCB!)
    body_case = body_case + _box(-48.7, -44.6, -182.0, -172.0, 130.0, 224.0)
    # Integrated -X 5015 blower fan mounting bracket (2.0 mm stiff backing at Y=-182.2..-180.2, flush w/ intake & 0.2 mm clear of battery_pod!)
    fan_brk = (
        _box(-102.5, -48.7, -182.2, -180.2, 150.5, 203.5)
        - _cyl_y(17.0, -183.0, -179.8, -77.0, 177.0)                       # Ø34 mm free rear intake air cutout
        - _cyl_y(2.1,  -183.0, -179.8, -97.5, 155.5)                       # M4 lower-left fan lug thru-hole
        - _cyl_y(2.1,  -183.0, -179.8, -54.5, 198.5)                       # M4 upper-right fan lug thru-hole
    )
    body_case = body_case + fan_brk
    # External strain-relief wire guides shifted forward to Y=-212..-197 so +X exhaust louvers stay 100% open & bridges stay full-thickness!
    body_case = body_case + _wire_guide_v(56.5, -197.0, 186.0, 225.0, ch_w=11.0, ch_d=12.5, wall=3.0)   # H1 upper 14-wire guide
    body_case = body_case + _wire_guide_v(56.5, -197.0, 129.0, 168.0, ch_w=11.0, ch_d=12.5, wall=3.0)   # H2 lower 14-wire guide
    body_case = body_case + _wire_guide_h(28.0, 56.5, -197.0, 228.0, ch_h=10.5, ch_d=12.5, wall=2.6)    # Top H1 transition trough
    body_case = body_case + _wire_guide_h(-42.0, 73.5, -197.0, 113.0, ch_h=10.0, ch_d=12.5, wall=2.6)   # Bottom Forklift-loom trough
    body_case.label = "PCB_Body_Casing_ZoneA"
    body_heatsinks, body_blower = _build_body_cooling_hw(bx0, bz0, y_b_back)

    # 2. Zone D: H1 (upper) passive leg_hub REV D (54 x 35 mm) flush on P10-UP strap (Y = -173.8, 23 mm headroom for mated JST-XH!)
    ux0 = -LEG_W / 2.0                 # PCB X: -27.0 .. +27.0 (casing -30.2 .. +30.2)
    uz0 = 282.0                        # PCB Z: 282.0 .. 317.0 (casing 278.8 .. 320.2)
    y_u_front = -173.8 - BACK_T - STANDOFF_H - PCB_T    # -185.4
    y_u_lid = y_u_front - 23.0                          # -208.4 (23 mm clear: 10 mm mated JST-XH plug + 13 mm wire bend!)
    up_cuts = [
        # Top +Z wide cable exit for 14-pin J1 umbilical
        (-22.0, 22.0, y_u_lid - 0.5, y_u_front + 0.5, 316.0, 321.5),
        # Bottom -Z wide cable exit for J2/J3/J4 sensors + J5 servo + J6 motor
        (-22.0, 22.0, y_u_lid - 0.5, y_u_front + 0.5, 277.5, 283.0),
    ]
    up_case, up_cover, up_board = _pcb_enclosure(
        ux0, uz0, y_flush=-173.8, w=LEG_W, h=LEG_H, holes=LEG_HOLES,
        comp_h=12.0, headroom=23.0, cable_cuts=up_cuts, label_prefix="H1_Leg_Hub",
    )
    # 4x REAL M3 mounting thru-holes + recessed counterbore seats at X=+-25.0 (strictly outside +-20 mm column!)
    # bolting pcb_leg_up_mount directly into P10-UP's matching side flanges + captive M3 hex nuts!
    for sx in (-25.0, 25.0):
        for sz in (293.0, 306.0):
            up_case = up_case - _cyl_y(1.70, -179.5, -173.0, sx, sz)       # M3 clearance thru-hole
            up_case = up_case - _cyl_y(3.15, -179.5, -176.3, sx, sz)       # recessed M3 cap head seat (2.5 mm flange left)
    # External wire guides: +X/+Z umbilical cradle sized cleanly for Ø7 mm umbilical + 1.5 mm carve clearance (zero thin bridge slivers!)
    up_case = up_case + _wire_guide_v(ux0 + LEG_W + MARGIN - 0.2, -178.8, 278.8, 322.0, ch_w=11.0, ch_d=12.5, wall=2.6)
    up_case = up_case + _wire_guide_h(-6.0, ux0 + LEG_W + MARGIN + 16.0, -178.8, 320.0, ch_h=10.5, ch_d=12.5, wall=2.6)
    up_case.label = "PCB_H1_Leg_Hub_ZoneD"

    # 3. Zone C: H2 (lower) passive leg_hub REV D (54 x 35 mm) flush on P10-LO strap (Y = -173.8, 23 mm headroom for mated JST-XH!)
    lx0 = -LEG_W / 2.0                 # PCB X: -27.0 .. +27.0 (casing -30.2 .. +30.2)
    lz0 = 46.0                         # PCB Z: 46.0 .. 81.0 (casing 42.8 .. 84.2)
    lo_cuts = [
        # Top +Z wide cable exit for 14-pin J1 umbilical
        (-22.0, 22.0, y_u_lid - 0.5, y_u_front + 0.5, 80.0, 85.5),
        # Bottom -Z wide cable exit for J2/J3/J4 sensors + J5 servo + J6 motor
        (-22.0, 22.0, y_u_lid - 0.5, y_u_front + 0.5, 41.5, 47.0),
    ]
    lo_case, lo_cover, lo_board = _pcb_enclosure(
        lx0, lz0, y_flush=-173.8, w=LEG_W, h=LEG_H, holes=LEG_HOLES,
        comp_h=12.0, headroom=23.0, cable_cuts=lo_cuts, label_prefix="H2_Leg_Hub",
    )
    # 4x REAL M3 mounting thru-holes + recessed counterbore seats at X=+-25.0 (strictly outside +-20 mm column!)
    # bolting pcb_leg_lo_mount directly into P10-LO's matching side flanges + captive M3 hex nuts!
    for sx in (-25.0, 25.0):
        for sz in (57.0, 70.0):
            lo_case = lo_case - _cyl_y(1.70, -179.5, -173.0, sx, sz)       # M3 clearance thru-hole
            lo_case = lo_case - _cyl_y(3.15, -179.5, -176.3, sx, sz)       # recessed M3 cap head seat (2.5 mm flange left)
    # External wire guides: +Z umbilical cradle sized cleanly for Ø7 mm umbilical + 1.5 mm carve clearance (zero thin bridge slivers!)
    lo_case = lo_case + _wire_guide_h(-6.0, lx0 + LEG_W + MARGIN + 16.0, -178.8, 84.0, ch_h=10.5, ch_d=12.5, wall=2.6)
    lo_case.label = "PCB_H2_Leg_Hub_ZoneC"

    # Self-verify 0 overlap between each PCB envelope, its casing, vented cover, heatsinks & 5015 blower!
    for tag, cas, cov, brd in (
        ("ZoneA_body", body_case, body_cover, body_board),
        ("ZoneD_H1", up_case, up_cover, up_board),
        ("ZoneC_H2", lo_case, lo_cover, lo_board),
    ):
        v1 = (cas & brd).volume
        v2 = (cov & brd).volume
        v3 = (cas & cov).volume
        if max(v1, v2, v3) > 1e-2:
            raise RuntimeError(f"PCB enclosure self-collision in {tag}: case&pcb={v1:.2f}, cover&pcb={v2:.2f}, case&cover={v3:.2f}")
    for tag, hw_a, hw_b in (
        ("heatsinks_vs_case", body_heatsinks, body_case),
        ("heatsinks_vs_board", body_heatsinks, body_board),
        ("blower_vs_case", body_blower, body_case),
        ("blower_vs_board", body_blower, body_board),
    ):
        vh = (hw_a & hw_b).volume
        if vh > 1e-2:
            raise RuntimeError(f"Cooling hardware self-collision ({tag}): {vh:.2f} mm^3")

    # Model all real 3D steel screws + captive hex nuts for PCB lids, leg mounts, and 5015 blower fan!
    pcb_hw = []
    # 12x shared corner lid -> PCB -> standoff M3 socket-head screws (M3x46 on body, M3x35 on leg hubs)
    for hx, hy in BODY_HOLES:
        pcb_hw.append(_m3_screw_y(bx0 + hx, bz0 + hy, y_b_lid - LID_T - 3.0, -178.0))
    for hx, hy in LEG_HOLES:
        pcb_hw.append(_m3_screw_y(ux0 + hx, uz0 + hy, y_u_lid - LID_T - 3.0, -174.8))
        pcb_hw.append(_m3_screw_y(lx0 + hx, lz0 + hy, y_u_lid - LID_T - 3.0, -174.8))
    # 8x M3 x 12 screws + 8x captive M3 hex nuts bolting H1 & H2 leg_hub casings to P10-UP / P10-LO flanges
    for sx in (-25.0, 25.0):
        for sz in (293.0, 306.0, 57.0, 70.0):
            pcb_hw.append(_m3_screw_y(sx, sz, -179.3, -167.8, add_nut_y0=-170.8))
    # 2x M4 socket-head screws bolting 5015 blower fan diagonal ears onto the -X mounting bracket
    for fx, fz in ((-97.5, 155.5), (-54.5, 198.5)):
        pcb_hw.append(_m4_screw_y(fx, fz, -190.6, -180.2))

    return {
        "pcb_body_mount": body_case,
        "pcb_body_cover": body_cover,
        "pcb_body_board": body_board,
        "pcb_body_heatsinks": body_heatsinks,
        "pcb_body_blower": body_blower,
        "pcb_leg_up_mount": up_case,
        "pcb_leg_up_cover": up_cover,
        "pcb_leg_up_board": up_board,
        "pcb_leg_lo_mount": lo_case,
        "pcb_leg_lo_cover": lo_cover,
        "pcb_leg_lo_board": lo_board,
        "pcb_fasteners": bd.Compound(children=pcb_hw, label="PCB_Enclosure_M3_Fasteners"),
    }


if __name__ == "__main__":
    out = build_pcb_mounts()
    for k, v in out.items():
        print(f"{k:20s}: {v.bounding_box()}")
