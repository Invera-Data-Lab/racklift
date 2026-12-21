"""Option 1 Upgrade: Dual 608ZZ Ball-Bearing Swivel + M8 Bolt + 1:2 Gear Reduction (50 kg*cm).

Solves every load/strength limitation of the direct-drive plastic collar:
  1. Structural Pivot (at X=0, Y=0 on MT0134):
       - Two 608ZZ steel ball bearings (8 x 22 x 7 mm, Rs. 85 on tronic.lk) 55 mm apart (straddle mount):
         bottom one in the Carriage Pod's tower (Z = 9..16, locating), top one in a hub on the pod's new top
         arm (Z = 64..71, floating) right under the Body Mount's top plate - i.e. right under the column.
       - ONE common 8 mm steel axle (69 mm) through both bearings, held by the Body Mount's cap (middle) and boss (top),
         locked by an M4 screw in each tapped end (bottom one pushes the bearing stack up to the cap).
       - Carries 100% of radial shear, axial pull-out, and cantilever tilting moments.
  2. 1:2 Torque-Doubling Gear Drive (MOD=1.25, PA=20 deg):
       - 40T Driven Gear (R_pitch=25.0 mm, Z=18.0..26.0) integrated onto the Carriage Pod hub.
       - 20T Driver Pinion (R_pitch=12.5 mm, Z=18.0..26.0) bolted with 4x M3 to the Ø20 mm CNC
         Aluminum 25T Servo Horn on the stationary TD-8125MG at X = -37.5 mm.
       - Full 180-deg TD-8125MG travel produces exactly 90-deg carriage swivel with ~50 kg*cm torque
         and zero structural weight on the servo shaft.
  3. Accurate T-Slot 2020 + MT0134 + Delrin V-Wheels + Sideways 4632-370 (100 RPM) Pod.
"""

import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import build123d as bd
import build_4632_370 as M
import build_4632_370_kit as K
import build_td8125mg as S
import build_openbuilds_gantry as G
import build_t_slot_swivel_carriage as T

OUT_DIR = os.path.abspath(os.path.join(HERE, "..", "models", "components", "t_slot_option1"))
SIM_MESH_DIR = os.path.abspath(os.path.join(HERE, "..", "sim", "build", "meshes_t_slot_option1"))

# --- 608ZZ Bearing & M8 Pivot constants (mm) ---
B608_OD = 22.0
B608_ID = 8.0
B608_W = 7.0
B_BOT_Z0 = 9.0                     # bottom 608ZZ: Z = 9.0 .. 16.0 in the carriage pod's tower (LOCATING: both races held)
TOWER_TOP_Z = 27.0                 # top of the bearing tower (unchanged; the 40T gear is on it)
BOLT_TOP_Z = 33.0                  # top of stationary Body Mount spindle cap
# Top bearing (straddle mount): the second 608ZZ sits 55 mm above the bottom one, in a hub on a new ARM of the carriage pod
# that reaches over from the motor sleeve to the swivel axis just under the body mount's top plate.  Its inner race is
# clamped to a boss on the underside of that plate (the column is bolted right above it) by an M8 x 20 bolt from below
# into a nut in a side slot of the boss.  The top bearing FLOATS (outer race in a light press fit, no axial stop above),
# so print tolerances along the axis cannot make the two bearings fight.  Bearing spread 11 -> 55 mm: ~5x lower bearing
# loads under the tipping moment, and the load goes almost straight into the plate under the column.
B_TOP_Z0 = 64.0                    # top 608ZZ:    Z = 64.0 .. 71.0
ARM_Z = (62.0, 71.5)               # the carriage pod's top arm (beam) height; its hub Z 61.0 .. 71.5, r 15
ARM_HUB_R = 15.0
ARM_END = (31.5, 16.0)             # the beam runs from the axis to the top of the ARM POST (on the pod, beside the gearbox)
ARM_W = 12.0
ARM_POST = (29.0, 35.3, 10.2, 22.0)  # X0, X1, Y0, Y1 of the post: deck (Z 3) -> arm (Z 71.5), part of the printed pod, so the
                                     # top bearing's load never goes through the motor cap's screws
# Motor housing in two parts (the gearbox was boxed in on all sides - it could not be fitted).  The split is the plane of
# the gearbox's mounting face: the face's bosses, shaft collar and ribs sit in pockets in the front wall, so the motor can
# only go on square to that wall (along -Y), never slide along it.
#   base (printed with the pod): front wall (the gearbox screws to it, 4 x M3 from the pinion side), -X side wall + arm
#     post, deck
#   MOTOR CAP (separate print): back wall, +X wall, bottom, lid and the can's sleeve - pulls straight off along +Y (the lid
#     and sleeve are already open toward the front wall around the can), held by 4 x M3 x 12 thread-forming screws along
#     -Y into bosses on the base: two on an ear beside the front wall (+X), two on columns above it
#   Fitting: push the 4632-370 square onto the front wall, screw it from the pinion side, slide the cap on, 4 screws.
CAP_Y0 = T.GB_FACE_Y                                # 12.8: the joint plane (gearbox mounting face)
CAP_X0 = 35.5                                       # the cap starts here in X (the -X wall + arm post stay on the base)
# Former 4x CAP_SCREWS (ear + upper tabs) & lower +X CLAMP_BOLT replaced by twin compliant PETG snap-clips on +X!
# Keep _CAP_EAR_Z / _CAP_TAB_POS geometry anchors so ear & upper guide tabs stay identical, with zero screw holes.
CAP_SCREWS = []
_CAP_EAR_X = 75.0
_CAP_EAR_Z = (6.0, 38.0)
_CAP_TAB_R = (69.0, 50.0, T.GB_FACE_Y)
_CAP_TAB_L = (32.25, 50.0, 22.0)
CAP_BOSS_R = 3.75
CAP_BASE_Y0 = 6.0                                   # base bosses / ear: Y 6.0 .. 12.8 (6.8 deep)
CAP_TAB_Y1 = 16.0                                   # cap tabs: Y 13.0 .. 16.0
# Pinion cover (same idea): front plate (retainer-screw access hole), top and side walls around the climb pinion, open at
# the bottom where it meshes the rack; pulls off along -Y (away from the front wall) after 3 x M3 screws along +Y - one into
# the arm post, two into the ear beside the front wall.  Fitting: motor on -> pinion onto the shaft -> cover on.
PC_FRONT = (-9.6, -6.6)                             # front plate Y
PC_BACK_Y = 10.0                                    # cover stops 0.2 mm short of the front wall (Y 10.2)
PC_Z = (0.3, 22.3)                                  # bottom (above the rail top -2.5) .. top
PC_X = (37.2, 68.2)                                 # side walls' outer faces (pinion tip X 40.5 .. 64.5)
# Motor can CLAMP: the sleeve's open (front) half closed by a half-shell grown out of P01's front wall; both halves run up to Z 78 (can top 75.1,
# open at the top for the wires) and are bolted through flanges on both edges (split plane Y = can centre): 2 bolts on the
# +X edge (Z 58.5, 75.1) and 1 on the -X edge above the arm post (Z 75.1; the post fills the space below).  Undo the 3
# bolts + 4 cap screws, the cap comes off along +Y.
CLAMP_TOP_Z = 78.0                                  # below the body mount's top plate (78.5) the pods sweep past
CLAMP_BOLTS = [(71.4, 75.1), (33.6, 75.1)]          # 2x top M3 x 10 + M3 nut (down from 3x; lower +X uses PETG snap-clip!)
CLAMP_FL_T = 3.0                                    # each flange 3 mm thick (Y)
# P03 pinion cover is now 100% tool-less: twin opposing PETG snap-clips (-X @ Z=9.0..17.2, +X @ Z=4.0..12.8)
# + 2x front-wall shear alignment tenons (carrying 623ZZ radial load directly into P01)!
PC_SCREWS = []
_PC_TAB_L = (32.0, 15.0, ARM_POST[2])
_PC_TAB_R = ((73.0, 16.0, CAP_BASE_Y0), (73.0, 28.0, CAP_BASE_Y0))
AXLE_COL_Z1 = 59.5                 # green axle column (cap -> up the axle), r 12: 1.5 mm under the arm hub (Z 61)
AXLE_COL_R = 12.0
BEAM_DEEP_Z0 = 48.0                # arm beam deepened down to here (outside r 13.5 of the axis), 1.5 mm over the cheeks
BOSS_Z0 = 72.5                     # body mount boss under the top plate: Z 72.5 .. 78.5, r 11
BOSS_R = 11.0

# --- 1:2 Swivel Gear Drive (MOD = 1.25, C = 25.0 + 12.5 = 37.5 mm) ---
SW_MOD = 1.25
SW_PA = 20.0
GEAR_40T_Z = 40
GEAR_20T_Z = 20
SERVO_PIVOT_X = -37.5              # center distance = 12.5 + 25.0 = 37.5 mm on -X side
GEAR_Z0 = 18.0
GEAR_W = 8.0

HORN_Z0 = 26.4                     # 25T aluminum horn sits above 20T gear (Z = 26.4 .. 29.9)
HORN_H = 3.5
SPLINE_TIP_Z = 27.0
SPLINE_BASE_Z = SPLINE_TIP_Z + S.SPLINE_H  # 31.5 mm
SERVO_CAP_Z = SPLINE_BASE_Z + S.BOSS_H     # 33.0 mm
SERVO_TOP_Z = SERVO_CAP_Z + S.BOT_H + S.MID_H + S.TOP_BASE_H + S.RIDGE_H  # 73.5 mm
SERVO_X_OFF = SERVO_PIVOT_X - S.SHAFT_X    # -47.5 mm so 25T spline sits at X = -37.5 mm


def involute_gear_pts(z: int, m: float = SW_MOD, pa: float = SW_PA, backlash: float = 0.08):
    """Return 2D polygon points for an involute spur gear with tooth thinning for print clearance."""
    rp = m * z / 2.0
    rb = rp * math.cos(math.radians(pa))
    ra = rp + m * 0.95
    rf = rp - 1.25 * m
    inv = lambda a: math.tan(a) - a
    a0 = math.radians(pa)
    dth = backlash / rp

    def th(r):
        ar = math.acos(min(1.0, rb / r))
        return math.pi / (2.0 * z) - dth + inv(a0) - inv(ar)

    pts = []
    n_inv, n_arc = 8, 3
    radii = [rb + (ra - rb) * (i / n_inv) ** 1.3 for i in range(n_inv + 1)]
    for k in range(z):
        ang = 2.0 * math.pi * k / z
        for i in range(n_arc):
            t = ang - math.pi / z + (math.pi / z - th(rb)) * i / n_arc
            pts.append((rf * math.cos(t), rf * math.sin(t)))
        for r in radii:
            t = ang - th(r)
            pts.append((r * math.cos(t), r * math.sin(t)))
        for r in reversed(radii):
            t = ang + th(r)
            pts.append((r * math.cos(t), r * math.sin(t)))
        for i in range(1, n_arc):
            t = ang + th(rb) + (math.pi / z - th(rb)) * i / n_arc
            pts.append((rf * math.cos(t), rf * math.sin(t)))
    return pts


def build_608zz_bearing(z0: float) -> bd.Part:
    """Standard 608ZZ deep-groove ball bearing (8 x 22 x 7 mm)."""
    with bd.BuildPart() as br:
        with bd.Locations((0, 0, z0)):
            bd.Cylinder(radius=B608_OD / 2.0, height=B608_W, align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN))
            bd.Cylinder(radius=B608_ID / 2.0, height=B608_W + 1.0, align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN), mode=bd.Mode.SUBTRACT)
    part = br.part
    part.label = "Bearing_608ZZ"
    part.color = bd.Color(0.75, 0.77, 0.80)
    return part


# Common axle: ONE 8 mm steel rod through both 608ZZ (they stay exactly coaxial - two separate bolts relied on the print).
# Bright mild / silver steel (not a hardened linear rod: both ends are drilled + tapped M4 x 10), cut to AXLE_Z.
#   bottom 608 (tower) -> 12 mm spacer -> green cap + axle column (rod passes, Z 28..59.5) -> 4.5 mm spacer -> top 608 (arm) ->
#   1.5 mm spacer -> green boss (rod passes, top support) ; rod top end inside the boss, Z 78
#   M4 x 10 socket cap + M4 x 12 washer (DIN 9021, bears on the inner race only) in the bottom end pushes the stack up
#   against the cap; M4 x 10 socket cap + M4 washer in the top end, in a counterbore in the top plate (flush, under the
#   column), pulls the rod up against the plate -> the rod is locked to the body mount both ways, the bottom 608's inner
#   race is clamped.  Fit before the pod goes onto the MT0134 plate (the bottom screw is reached from below) and before the
#   column is bolted on (the top screw).  Trim the 4.5 mm spacer so the top stack is snug.
AXLE_R = 4.0
AXLE_Z = (B_BOT_Z0, 78.0)                 # 69 mm rod
AXLE_TOP_CB_R = 4.7                       # counterbore in the top plate for the top screw's washer (M4: 9 mm OD) + head


def build_axle_subparts() -> dict[str, bd.Part]:
    """Individual machined / printed sub-parts of the P04 common 8 mm swivel axle stack."""
    def cyl(r, z0, z1):
        return bd.Cylinder(r, z1 - z0, align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN)).moved(bd.Location((0, 0, z0)))

    def ring(r, z0, z1, ri=4.05):
        return cyl(r, z0, z1) - cyl(ri, z0 - 1, z1 + 1)

    rod = cyl(AXLE_R, *AXLE_Z) - cyl(1.6, AXLE_Z[0] - 1, AXLE_Z[0] + 10) - cyl(1.6, AXLE_Z[1] - 10, AXLE_Z[1] + 1)
    rod.label = f"{PART_IDS['axle_rod']}_Swivel_Axle_Rod_8x69"
    sp_bot = ring(6.0, B_BOT_Z0 + B608_W, 28.0)
    sp_bot.label = f"{PART_IDS['axle_spacer_bot']}_Axle_Spacer_12mm"
    sp_mid = ring(6.0, AXLE_COL_Z1, B_TOP_Z0)
    sp_mid.label = f"{PART_IDS['axle_spacer_mid']}_Axle_Spacer_4p5mm"
    sp_top = ring(6.0, B_TOP_Z0 + B608_W, BOSS_Z0)
    sp_top.label = f"{PART_IDS['axle_spacer_top']}_Axle_Spacer_1p5mm"
    return {
        "axle_rod": rod,
        "axle_spacer_bot": sp_bot,
        "axle_spacer_mid": sp_mid,
        "axle_spacer_top": sp_top,
    }


def build_m8_bolt_assembly() -> bd.Compound:
    """the common 8 mm swivel axle + spacers + its two M4 end screws (name kept for the parts dict: 'm8_hardware')"""
    def cyl(r, z0, z1):
        return bd.Cylinder(r, z1 - z0, align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN)).moved(bd.Location((0, 0, z0)))

    def ring(r, z0, z1, ri=4.05):
        return cyl(r, z0, z1) - cyl(ri, z0 - 1, z1 + 1)

    sub = build_axle_subparts()
    z = AXLE_Z[0]                                                     # bottom: DIN 9021 washer + M4 x 10 socket cap from below
    bottom = [ring(6.0, z - 1.0, z, 2.2), cyl(3.5, z - 5.0, z - 1.0), cyl(2.0, z - 1.0, z + 9.0)]
    z = AXLE_Z[1]                                                     # top: DIN 125 washer + M4 x 10 socket cap from above
    top = [ring(4.5, z, z + 0.8, 2.2), cyl(3.5, z + 0.8, z + 4.8), cyl(2.0, z - 9.2, z + 0.8)]
    return bd.Compound(
        children=[sub["axle_rod"], sub["axle_spacer_bot"], sub["axle_spacer_mid"], sub["axle_spacer_top"]] + bottom + top,
        label="Swivel_Axle_8mm",
    )


def _build_carriage_pod_full() -> bd.Part:
    """Reinforced MT0134 Carriage Pod with Dual 608ZZ Bearing Tower + Integrated 40T Gear + Sideways 4632-370 Pod."""
    clr = 0.8
    wall = 2.4
    tower_od = 30.0
    nut_pocket_r = 9.0             # clears M8 nut & washer (R <= 6.8)

    with bd.BuildPart() as cp:
        # 1. Thick 5.5 mm MT0134 Mounting Deck (Z = 3.0 .. 8.5, clean stepped clearance around V-wheel bolts)
        with bd.Locations((5.5, 0, G.PLATE_T)):
            bd.Box(63.0, 52.0, 5.5, align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN))
        for sx in (-20.0, 20.0):
            for sy in (-G.WHEEL_Y, G.WHEEL_Y):
                with bd.Locations((sx, sy, G.PLATE_T - 0.2)):
                    bd.Cylinder(radius=5.2, height=3.0, align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN), mode=bd.Mode.SUBTRACT)
        for sx in (-10.0, 10.0):
            for sy in (-G.WHEEL_Y, G.WHEEL_Y):
                with bd.Locations((sx, sy, 9.0)):
                    bd.Hole(radius=2.6, depth=7.0)

        # 2. Central Dual-608ZZ Bearing Tower (Z = 3.0 .. 27.2, OD 30.0 mm)
        with bd.Locations((0, 0, G.PLATE_T)):
            bd.Cylinder(radius=tower_od / 2.0, height=TOWER_TOP_Z - G.PLATE_T, align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN))

        # 3. Integrated 40T Driven Gear (MOD=1.25, Z = 18.0 .. 26.0)
        g40_pts = involute_gear_pts(GEAR_40T_Z)
        with bd.Locations((0, 0, GEAR_Z0)):
            with bd.BuildSketch():
                bd.Polygon(*g40_pts, align=None)
            bd.extrude(amount=GEAR_W)

        # Subtract internal bottom 608ZZ bearing bore (open from bottom Z=3..16 so 608ZZ inserts cleanly!) + top stop shoulder:
        #   - Bottom bearing entry & lower 608ZZ seat (Z = 2.8 .. 16.0, Ø22.2 mm; retained from below by P01-RET ring on MT0134!)
        with bd.Locations((0, 0, G.PLATE_T - 0.2)):
            bd.Cylinder(radius=B608_OD / 2.0 + 0.1, height=(B_BOT_Z0 + B608_W) - G.PLATE_T + 0.3, align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN), mode=bd.Mode.SUBTRACT)
        #   - Middle outer-race stop shoulder (Z = 16.0 .. 20.0, Ø17.0 mm bore so outer race locks solidly against Z=16!)
        with bd.Locations((0, 0, B_BOT_Z0 + B608_W - 0.1)):
            bd.Cylinder(radius=8.5, height=4.2, align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN), mode=bd.Mode.SUBTRACT)
        #   - Above the shoulder: clearance bore for the 12 mm spacer up to the tower top (the upper 608ZZ moved to the top arm)
        with bd.Locations((0, 0, B_BOT_Z0 + B608_W + 4.0 - 0.1)):
            bd.Cylinder(radius=8.5, height=TOWER_TOP_Z - (B_BOT_Z0 + B608_W + 4.0) + 0.6, align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN), mode=bd.Mode.SUBTRACT)

        # 4. 90-deg Sideways Cuboid Pod enclosing 4632-370 (same exact fit as T-slot carriage!)
        gb_x0 = T.GB_X_CENTER - M.GB_W / 2 - clr
        gb_x1 = T.GB_X_CENTER + M.GB_W / 2 + clr
        gb_y0 = T.GB_FACE_Y - 2.6
        gb_y1 = T.GB_FACE_Y + M.GB_H + clr + wall
        gb_z0 = T.GB_Z_CENTER - M.GB_L / 2 - clr - wall
        gb_z1 = T.GB_Z_CENTER + M.GB_L / 2 + clr + wall
        with bd.Locations(((gb_x0 + gb_x1) / 2, (gb_y0 + gb_y1) / 2, gb_z0)):
            bd.Box((gb_x1 - gb_x0) + 2 * wall, gb_y1 - gb_y0, gb_z1 - gb_z0, align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN))
        with bd.Locations((34.5, (gb_y0 + gb_y1) / 2, G.PLATE_T)):
            bd.Box(10.0, gb_y1 - gb_y0, 5.5, align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN))

        # Subtract 4632-370 cavity & exact pockets
        with bd.Locations(((gb_x0 + gb_x1) / 2, T.GB_FACE_Y, T.GB_Z_CENTER)):
            bd.Box(gb_x1 - gb_x0, M.GB_H + clr + 1.0, M.GB_L + 2 * clr, align=(bd.Align.CENTER, bd.Align.MIN, bd.Align.CENTER), mode=bd.Mode.SUBTRACT)
        with bd.Locations(bd.Location((T.PINION_X, T.GB_FACE_Y + 0.2, T.PINION_Z), (90, 0, 0))):
            bd.Cylinder(radius=6.5, height=2.2, align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN), mode=bd.Mode.SUBTRACT)
            bd.Hole(radius=4.0, depth=6.0)
        for sx in (-1, 1):
            for sz in (-1, 1):
                bx, bz = T.GB_X_CENTER + sx * 9.0, T.GB_Z_CENTER + sz * 16.5
                with bd.Locations(bd.Location((bx, T.GB_FACE_Y + 0.2, bz), (90, 0, 0))):
                    bd.Cylinder(radius=3.6, height=2.0, align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN), mode=bd.Mode.SUBTRACT)
                    bd.Hole(radius=1.7, depth=6.0)
        with bd.Locations(bd.Location((T.GB_X_CENTER, T.GB_FACE_Y + 0.2, T.GB_Z_CENTER + 2.5), (90, 0, 0))):
            with bd.BuildSketch():
                bd.SlotOverall(16.0, 6.0, rotation=0)
            bd.extrude(amount=1.7, mode=bd.Mode.SUBTRACT)
        for sx, sz in ((-13.5, -20.5), (13.5, -20.5), (13.5, 20.5), (-13.5, 11.0)):
            with bd.Locations(bd.Location((T.GB_X_CENTER + sx, T.GB_FACE_Y + 0.2, T.GB_Z_CENTER + sz), (90, 0, 0))):
                bd.Cylinder(radius=1.8, height=1.4, align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN), mode=bd.Mode.SUBTRACT)
        with bd.Locations(bd.Location((T.PINION_X, T.GB_FACE_Y + M.GB_H - 0.2, T.PINION_Z), (-90, 0, 0))):
            bd.Cylinder(radius=6.5, height=1.8, align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN), mode=bd.Mode.SUBTRACT)

        mc_y = T.GB_FACE_Y + M.GB_H / 2
        mc_r = M.MOTOR_D / 2 + clr
        with bd.Locations((T.GB_X_CENTER, mc_y, gb_z1 - 2.0)):
            bd.Cylinder(radius=mc_r + wall, height=M.MOTOR_L, align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN))
        with bd.Locations((T.GB_X_CENTER, mc_y, gb_z1 - 5.0)):
            bd.Cylinder(radius=mc_r, height=M.MOTOR_L + 5.0, align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN), mode=bd.Mode.SUBTRACT)
            bd.Box(2 * (mc_r + wall + 2.0), mc_r + wall + 2.0, M.MOTOR_L + 7.0, align=(bd.Align.CENTER, bd.Align.MAX, bd.Align.MIN), mode=bd.Mode.SUBTRACT)

        # 5. Top arm (straddle mount): hub on the swivel axis with the top 608ZZ seat, beam over to the motor sleeve's -X side
        ang = math.atan2(ARM_END[1], ARM_END[0])
        ln = math.hypot(*ARM_END)
        with bd.Locations(bd.Location((ARM_END[0] / 2, ARM_END[1] / 2, ARM_Z[0]), (0, 0, math.degrees(ang)))):
            bd.Box(ln, ARM_W, ARM_Z[1] - ARM_Z[0], align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN))
        # deeper beam (Z 48 .. 62) outside r 13.5 of the axis (1.5 mm round the green axle column): ~13x stiffer arm
        with bd.Locations(bd.Location((ARM_END[0] / 2, ARM_END[1] / 2, BEAM_DEEP_Z0), (0, 0, math.degrees(ang)))):
            bd.Box(ln, ARM_W, ARM_Z[0] - BEAM_DEEP_Z0 + 0.1, align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN))
        with bd.Locations((0, 0, BEAM_DEEP_Z0 - 1.0)):
            bd.Cylinder(radius=AXLE_COL_R + 1.5, height=ARM_Z[0] - BEAM_DEEP_Z0 + 1.05, align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN), mode=bd.Mode.SUBTRACT)
        with bd.Locations((0, 0, B_TOP_Z0 - 3.0)):
            bd.Cylinder(radius=ARM_HUB_R, height=ARM_Z[1] - (B_TOP_Z0 - 3.0), align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN))   # stays round: a square hub's corners hit the body mount at 45 deg
        with bd.Locations((0, 0, B_TOP_Z0)):           # top 608ZZ seat (light press fit), open to the top: the bearing floats
            bd.Cylinder(radius=B608_OD / 2.0 + 0.05, height=ARM_Z[1] - B_TOP_Z0 + 1.0, align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN), mode=bd.Mode.SUBTRACT)
        with bd.Locations((0, 0, B_TOP_Z0 - 4.0)):     # lip under the outer race; the bolt head + spacer pass inside it
            bd.Cylinder(radius=9.0, height=4.1, align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN), mode=bd.Mode.SUBTRACT)
        # keep the motor can's bore clear of the beam
        with bd.Locations((T.GB_X_CENTER, T.GB_FACE_Y + M.GB_H / 2, ARM_Z[0] - 1.0)):
            bd.Cylinder(radius=M.MOTOR_D / 2 + clr, height=ARM_Z[1] - ARM_Z[0] + 2.0, align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN), mode=bd.Mode.SUBTRACT)

        # Rail clearance: below the rail top the motor box's front wall hung 0.2 mm beside the rail's side face (wall Y 10.2,
        # rail Y 10.0) - thin it to 1.8 mm there (Y >= 11.0: 1.0 mm clear).  The gearbox screws sit above Z -1.5.
        with bd.Locations((30.0, 9.0, -10.0)):
            bd.Box(45.0, 2.0, -2.0 + 10.0, align=(bd.Align.MIN, bd.Align.MIN, bd.Align.MIN), mode=bd.Mode.SUBTRACT)

        # 6. Arm post (deck -> arm)
        x0, x1, y0, y1 = ARM_POST
        with bd.Locations((x0, y0, G.PLATE_T)):
            bd.Box(x1 - x0, y1 - y0, ARM_Z[1] - G.PLATE_T, align=(bd.Align.MIN, bd.Align.MIN, bd.Align.MIN))

        # 7. Motor cap fixing - on the base side of the joint plane (Y <= 12.8): ear beside the front wall (+X) for the two
        #    lower screws, columns on top of the front wall for the two upper ones
        ear_x0 = gb_x1 + wall - 0.7
        with bd.Locations((ear_x0, CAP_BASE_Y0, _CAP_EAR_Z[0] - CAP_BOSS_R)):
            bd.Box(_CAP_EAR_X + CAP_BOSS_R - ear_x0, CAP_Y0 - CAP_BASE_Y0, _CAP_EAR_Z[1] - _CAP_EAR_Z[0] + 2 * CAP_BOSS_R,
                   align=(bd.Align.MIN, bd.Align.MIN, bd.Align.MIN))
        x, z, _ = _CAP_TAB_R
        with bd.Locations((x - CAP_BOSS_R, CAP_BASE_Y0, gb_z1 - 4.0)):
            bd.Box(2 * CAP_BOSS_R, CAP_Y0 - CAP_BASE_Y0, z + CAP_BOSS_R - (gb_z1 - 4.0), align=(bd.Align.MIN, bd.Align.MIN, bd.Align.MIN))

    part = cp.part
    return part


# Part IDs engraved on every printed part (0.6 mm deep = 3 layers at 0.2 mm), with the print batch.  Change BATCH per print run.
BATCH = "B01"
PART_IDS = {
    "carriage_pod": "P01", "motor_cap": "P02", "pinion_cover": "P03", "body_mount": "P04",
    "axle_rod": "P04-AX1", "axle_spacer_bot": "P04-SP1", "axle_spacer_mid": "P04-SP2", "axle_spacer_top": "P04-SP3",
    "gear_20t": "P05", "pinion": "P06", "gear_40t": "P11",
}   # (can clamp front half = part of P01; the 10 x 10 x 2.5 retainer is too small to mark)
ENGRAVE_DEPTH = 0.6


def engrave(part, text, origin, x_dir, normal, size):
    """cut `text` into the face at `origin` (outward `normal`), reading along x_dir"""
    o = tuple(origin[i] + 0.05 * normal[i] for i in range(3))
    with bd.BuildSketch(bd.Plane(origin=o, x_dir=x_dir, z_dir=normal)) as sk:
        bd.Text(text, font_size=size, font_style=bd.FontStyle.BOLD, align=(bd.Align.CENTER, bd.Align.CENTER))
    return part - bd.extrude(sk.sketch, amount=-(ENGRAVE_DEPTH + 0.05))


def mark(key):
    return f"{PART_IDS[key]}-{BATCH}"


def _cap_region(gap=0.0):
    return bd.Box(60.0, 50.0, 100.0, align=(bd.Align.MIN, bd.Align.MIN, bd.Align.MIN)).moved(bd.Location((CAP_X0 + gap, CAP_Y0 + gap, -20.0)))


def _ycyl(r, y0, y1, x, z):
    """cylinder along +Y from y0 to y1 through (x, z)"""
    return bd.Cylinder(r, y1 - y0, align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN)).moved(bd.Location((x, y0, z), (-90, 0, 0)))


# 40T swivel gear printed SEPARATELY (flat on the bed, with a brim): it slides over the tower (r 15) and sits on 4 posts
# on the deck, held by 4 x M3 x 10 PT pan head screws (heads sunk in the gear) - the screws also carry the servo torque.
G40_BORE_R = 15.0 + 0.15                       # slip fit on the tower
G40_POST_R = 19.5                              # posts / screws on this radius (inside the 40T root circle r 23.4)
G40_POSTS = [(G40_POST_R * math.cos(math.radians(a)), G40_POST_R * math.sin(math.radians(a))) for a in (0, 90, 180, 270)]
G40_POST_D = 8.0
G40_CB_DEPTH = 2.6                             # pan head (2.4 high) sunk below the gear's top face


def _gear40_zone():
    """everything of the 40T gear outside the tower: removed from P01"""
    return bd.Cylinder(30.0, GEAR_W + 0.02, align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN)).moved(bd.Location((0, 0, GEAR_Z0 - 0.01))) \
        - bd.Cylinder(15.0, GEAR_W + 2, align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN)).moved(bd.Location((0, 0, GEAR_Z0 - 1)))


def build_gear_40t_option1() -> bd.Part:
    """P11: the 40T swivel gear as its own print (was part of P01)"""
    with bd.BuildPart() as g:
        with bd.Locations((0, 0, GEAR_Z0)):
            with bd.BuildSketch():
                bd.Polygon(*involute_gear_pts(GEAR_40T_Z), align=None)
            bd.extrude(amount=GEAR_W)
    gear = g.part - _cz(G40_BORE_R, GEAR_Z0 - 1, GEAR_Z0 + GEAR_W + 1, 0, 0)
    for x, y in G40_POSTS:
        gear = gear - _cz(1.7, GEAR_Z0 - 1, GEAR_Z0 + GEAR_W + 1, x, y) \
            - _cz(3.0, GEAR_Z0 + GEAR_W - G40_CB_DEPTH, GEAR_Z0 + GEAR_W + 1, x, y)
    a = math.radians(45)
    gear = engrave(gear, mark("gear_40t"), (G40_POST_R * math.cos(a), G40_POST_R * math.sin(a), GEAR_Z0 + GEAR_W),
                   (-math.sin(a), math.cos(a), 0), (0, 0, 1), 2.5)
    gear.label = "P11_40T_Swivel_Gear"
    gear.color = bd.Color(0.851, 0.467, 0.024)   # amber #D97706
    return gear


def build_carriage_pod_option1() -> bd.Part:
    """the printed carriage pod (base): everything except the motor cap, with pilot holes for the cap screws"""
    full = _build_carriage_pod_full()
    part = full - _cap_region() - _gear40_zone()
    for x, y in G40_POSTS:                                               # 40T gear posts (deck -> gear) + M3 PT pilots
        part = part + _cz(G40_POST_D / 2, DECK_TOP_Z - 0.5, GEAR_Z0, x, y) - _cz(1.3, GEAR_Z0 - 9.0, GEAR_Z0 + 0.5, x, y)
    for x, z, yj in CAP_SCREWS:                                          # M3 thread-forming pilots, 10 deep
        part = part - _ycyl(1.3, yj - 10.0, yj + 0.5, x, z)
    for x, z, yf in PC_SCREWS:                                           # pinion cover screws: pilots into the post / ear
        part = part - _ycyl(1.3, yf - 0.5, min(yf + 9.0, CAP_Y0 - 0.3) if yf == CAP_BASE_Y0 else yf + 9.0, x, z)
    part = part + _clamp_front_half()
    # Lower +X snap-clip catch notch on P01's ear (Z=14.0..30.0, strictly outside PC_SCREWS @ X=73.0 -> X>=75.0)
    with bd.BuildPart() as _ear_notch:
        with bd.BuildSketch(bd.Plane.XY.offset(13.8)):
            with bd.BuildLine():
                bd.Polyline(
                    (76.4, 5.8), (79.0, 5.8), (79.0, 13.0), (76.4, 13.0),
                    (76.4, 11.0), (75.0, 9.6), (75.0, 6.2), (76.4, 5.8),
                )
            bd.make_face()
        bd.extrude(amount=16.4)
    part = part - _ear_notch.part
    # Lower -X snap-clip catch window in P01's -X gearbox wall (X=33.3..35.5, Y=27.2..30.6, Z=20.0..33.0):
    # Compact & right next to P02's back wall (no long arm needed; stays strictly inside ARM_POST X>=29.0 shadow!)
    with bd.BuildPart() as _post_notch:
        with bd.BuildSketch(bd.Plane.XY.offset(19.9)):
            with bd.BuildLine():
                bd.Polyline(
                    (33.3, 26.8), (33.1, 26.8), (33.1, 32.2), (33.3, 32.2),
                    (33.3, 31.6), (34.6, 30.3), (34.6, 27.3), (33.3, 26.8),
                )
            bd.make_face()
        bd.extrude(amount=13.2)
    part = part - _post_notch.part
    # P03 tool-less snap-clip catch notches on P01 (strictly clear of P02's clips & 40T gear):
    # - +X lower ear notch (Z=3.8..13.0, below P02's +X clip @ Z=14.3..29.7)
    with bd.BuildPart() as _pc_r_notch:
        with bd.BuildSketch(bd.Plane.XY.offset(3.8)):
            with bd.BuildLine():
                bd.Polyline(
                    (76.4, 5.8), (79.0, 5.8), (79.0, 12.6), (76.4, 12.6),
                    (76.4, 11.4), (75.0, 10.0), (75.0, 8.2), (76.4, 6.8),
                    (76.4, 5.8),
                )
            bd.make_face()
        bd.extrude(amount=9.2)
    part = part - _pc_r_notch.part
    # - -X ARM_POST lower notch (Z=8.8..17.4, strictly below 40T gear @ Z=18.0 & P02's -X clip @ Z=20.2)
    with bd.BuildPart() as _pc_l_notch:
        with bd.BuildSketch(bd.Plane.XY.offset(8.8)):
            with bd.BuildLine():
                bd.Polyline(
                    (29.0, 10.0), (28.8, 10.0), (28.8, 16.0), (29.0, 16.0),
                    (29.0, 15.2), (30.4, 13.8), (30.4, 12.0), (29.0, 10.6),
                    (29.0, 10.0),
                )
            bd.make_face()
        bd.extrude(amount=8.6)
    part = part - _pc_l_notch.part
    # - 2x precision shear alignment pockets in P01 front wall (Y=10.0..12.6, Z=19.0..22.0) for P03's 623ZZ radial load tenons
    for tx0, tx1 in ((38.0, 43.5), (61.5, 67.0)):
        part = part - bd.Box(tx1 - tx0 + 0.3, 2.7, 3.3, align=(bd.Align.MIN,) * 3).moved(
            bd.Location((tx0 - 0.15, 10.0, 18.85))
        )
    # 45-deg support-free chamfer under front motor-can sleeve (ported from support_opt DfAM)
    mc_x, mc_y = T.GB_X_CENTER, T.GB_FACE_Y + M.GB_H / 2
    r_in, r_out = M.MOTOR_D / 2 + 0.8, M.MOTOR_D / 2 + 0.8 + 2.4
    cham = bd.Cone(r_in + 0.1, r_out + 0.5, 2.8, align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN)).moved(
        bd.Location((mc_x, mc_y, 39.2))
    )
    cham = cham & bd.Box(2 * r_out + 2, r_out + 1, 5.0, align=(bd.Align.CENTER, bd.Align.MAX, bd.Align.MIN)).moved(
        bd.Location((mc_x, mc_y - 0.1, 38.5))
    )
    cham = cham - bd.Cylinder(r_in, 8.0, align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN)).moved(
        bd.Location((mc_x, mc_y, 38.0))
    )
    part = part + cham
    part = engrave(part, mark("carriage_pod"), (ARM_POST[0], (ARM_POST[2] + ARM_POST[3]) / 2, 40.0), (0, 0, 1), (-1, 0, 0), 4.0)
    part.label = "Option1_Carriage_Pod_40T"
    part.color = bd.Color(0.18, 0.55, 0.88)
    return part


def build_623zz_bearing() -> bd.Part:
    """Outboard 623ZZ deep-groove ball bearing (3 x 10 x 4 mm) at Y = -9.6..-5.6 supporting P06's front end inside P03."""
    with bd.BuildPart() as br:
        with bd.Locations(bd.Location((T.PINION_X, -9.6, T.PINION_Z), (-90, 0, 0))):
            bd.Cylinder(radius=5.0, height=4.0, align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN))
            bd.Cylinder(radius=1.5, height=5.0, align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN), mode=bd.Mode.SUBTRACT)
    part = br.part
    part.label = "Bearing_623ZZ"
    part.color = bd.Color(0.75, 0.77, 0.80)
    return part


def build_pinion_retainer_option1() -> bd.Part:
    """Stepped M3 spacer collar (Y = -5.6..-2.5): clamps P06 at -2.5 (Ø9.6 skirt over Ø6 shaft tip) and steps to Ø5.2
    at -5.6..-4.0 to back 623ZZ's inner race without rubbing its outer race/shield."""
    p = _ycyl(4.8, -4.0, -2.5, T.PINION_X, T.PINION_Z) + _ycyl(2.6, -5.6, -4.0, T.PINION_X, T.PINION_Z)
    p = p - _ycyl(3.15, -3.0, -2.0, T.PINION_X, T.PINION_Z)
    p = p - _ycyl(1.65, -6.0, -2.0, T.PINION_X, T.PINION_Z)
    p.label = "Option1_Stepped_Retainer"
    p.color = bd.Color(0.20, 0.22, 0.26)
    return p


def build_pinion_cover_option1() -> bd.Part:
    """removable pinion cover (pulls off along -Y): front plate + outboard 623ZZ bearing boss + top + side walls, open at the bottom, 3 screw tabs"""
    W = 2.6
    box = lambda x0, x1, y0, y1, z0, z1: bd.Box(x1 - x0, y1 - y0, z1 - z0, align=(bd.Align.MIN,) * 3).moved(bd.Location((x0, y0, z0)))
    x0, x1 = PC_X
    yb = PC_BACK_Y
    y_front = PC_FRONT[0] - 1.2                                                      # -10.8: flush flat front face (no boss protrusion -> prints face-down support-free)
    c = box(x0, x1, y_front, PC_FRONT[1], PC_Z[0], PC_Z[1])                          # front plate
    c = c + _ycyl(7.0, y_front, -5.6, T.PINION_X, T.PINION_Z)                        # Ø14 outboard 623ZZ bearing housing (flush with front face)
    c = c + box(x0, x1, y_front, yb, PC_Z[1] - 3.4, PC_Z[1])                          # thickened top
    c = c + box(x0, x0 + W, y_front, yb, G.PLATE_T + 5.7, PC_Z[1])                    # -X wall (above the deck, Z 8.7)
    c = c + box(x0, x0 + W, y_front, -2.0, PC_Z[0], PC_Z[1])                          #   (and beside the pinion face below it)
    c = c + box(x1 - W - 0.6, x1, y_front, yb, PC_Z[0], PC_Z[1])                      # +X wall
    # -X & +X outer anchor blocks run flush to y_front (-10.8) AND flush to the outer snap-clip borders (X=26.75 & X=78.75)
    # so both snap-clip arms grow continuously straight out of the border with a full 2.1 mm solid root (0.00 g support)!
    xs, zs, ys = _PC_TAB_L
    c = c + box(26.75, x0 + W, y_front, ys - 0.2, 9.0, 17.2)
    c = c + box(x1 - W - 0.6, 78.75, y_front, CAP_BASE_Y0 - 0.2, 4.0, 12.8)
    # 2x precision shear alignment tenons plugging into P01's front wall (carry 100% of 623ZZ radial climb load in X/Z!)
    for tx0, tx1 in ((38.0, 43.5), (61.5, 67.0)):
        c = c + box(tx0, tx1, yb - 0.5, yb + 2.4, 19.0, 22.0)
    # Twin opposing compliant PETG squeeze-release snap-clips (0 screws, print straight up from y_front with 0.00 g support!):
    # - +X lower snap-clip (Z=4.0..12.8, clicks into P01's lower +X ear notch, cleanly below P02's +X clip @ Z=14.3)
    with bd.BuildPart() as _pc_r_clip:
        with bd.BuildSketch(bd.Plane.XY.offset(4.0)):
            with bd.BuildLine():
                bd.Polyline(
                    (76.65, CAP_BASE_Y0 - 0.4), (78.75, CAP_BASE_Y0 - 0.4),
                    (78.75, 11.4), (76.65, 11.4), (75.25, 10.0), (75.25, 8.4),
                    (76.65, 7.0), (76.65, CAP_BASE_Y0 - 0.4),
                )
            bd.make_face()
        bd.extrude(amount=8.8)
    c = c + _pc_r_clip.part
    # - -X lower snap-clip (Z=9.0..17.2, clicks into P01's ARM_POST lower notch, cleanly below 40T gear @ Z=18.0)
    with bd.BuildPart() as _pc_l_clip:
        with bd.BuildSketch(bd.Plane.XY.offset(9.0)):
            with bd.BuildLine():
                bd.Polyline(
                    (28.75, ys - 0.4), (26.75, ys - 0.4),
                    (26.75, 15.0), (28.75, 15.0), (30.15, 13.6), (30.15, 12.2),
                    (28.75, 10.8), (28.75, ys - 0.4),
                )
            bd.make_face()
        bd.extrude(amount=8.2)
    c = c + _pc_l_clip.part
    # 623ZZ slip-fit bore (Ø10.1, open +Y so P03 pulls straight off) + Ø7.2 front lip & M3x12 bolt-head access hole
    c = c - _ycyl(5.05, PC_FRONT[0], -5.0, T.PINION_X, T.PINION_Z)
    c = c - _ycyl(3.6, y_front - 1.0, -5.0, T.PINION_X, T.PINION_Z)
    c = engrave(c, mark("pinion_cover"), (T.PINION_X, y_front, 16.0), (1, 0, 0), (0, -1, 0), 3.0)
    c.label = "Option1_Pinion_Cover"
    c.color = bd.Color(0.56, 0.82, 1.00)        # sky blue
    return c


def _clamp_geom():
    mc_x, mc_y = T.GB_X_CENTER, T.GB_FACE_Y + M.GB_H / 2
    r_in, r_out = M.MOTOR_D / 2 + 0.8, M.MOTOR_D / 2 + 0.8 + 2.4
    return mc_x, mc_y, r_in, r_out


def _clamp_flanges(y0, y1):
    """flange blocks between Y y0..y1, reaching from the sleeve wall out past the bolts:
    continuous one-piece bar on +X (Z 55.2..78.0), and extended down to ARM_Z[1] - 0.5 on -X to sit solidly on ARM_POST"""
    mc_x, mc_y, r_in, r_out = _clamp_geom()
    out = []
    pos = [b for b in CLAMP_BOLTS if b[0] > mc_x]
    neg = [b for b in CLAMP_BOLTS if b[0] < mc_x]
    if pos:
        x0, x1 = mc_x + r_in + 0.5, max(x for x, _ in pos) + 3.6
        z0 = 55.2
        out.append(bd.Box(x1 - x0, y1 - y0, CLAMP_TOP_Z - z0, align=(bd.Align.MIN,) * 3).moved(bd.Location((x0, y0, z0))))
    if neg:
        x0, x1 = min(x for x, _ in neg) - 3.6, mc_x - r_in - 0.5
        z0 = ARM_Z[1] - 0.5
        out.append(bd.Box(x1 - x0, y1 - y0, CLAMP_TOP_Z - z0, align=(bd.Align.MIN,) * 3).moved(bd.Location((x0, y0, z0))))
    return out


def _clamp_front_half() -> bd.Part:
    """front half of the motor can's sleeve (Y < can centre), Z 43.6 .. 78, flanges + 3 bolt holes - printed as part of P01
    (it grows out of the front wall's top; the can slides into it as the gearbox is pushed onto the wall).  Print P01 with
    tree supports under the shell's lower edge (it spans the open gearbox space)."""
    mc_x, mc_y, r_in, r_out = _clamp_geom()
    z0 = T.GB_Z_CENTER + M.GB_L / 2 + 0.8 + 0.2                    # 41.8: 1 mm above the gearbox top (its cavity ends 41.6)
    ring = bd.Box(2 * r_out, 2 * r_out, CLAMP_TOP_Z - z0, align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN)).moved(bd.Location((mc_x, mc_y, z0))) \
        - bd.Cylinder(r_in, CLAMP_TOP_Z - z0 + 2, align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN)).moved(bd.Location((mc_x, mc_y, z0 - 1)))
    half = bd.Box(2 * r_out + 2, r_out + 1, CLAMP_TOP_Z - z0 + 2, align=(bd.Align.CENTER, bd.Align.MAX, bd.Align.MIN)).moved(
        bd.Location((mc_x, mc_y - 0.1, z0 - 1)))
    c = ring & half
    # bridge down into the front wall (its top is cut to Z 39 around the can): wall Y band, Z 38.5 .. 42.4, can bore kept
    gtop = T.GB_Z_CENTER + M.GB_L / 2                              # 40.8: gearbox top = bottom of the can
    bridge = bd.Box(2 * r_out, 2.6, 42.4 - 38.5, align=(bd.Align.CENTER, bd.Align.MIN, bd.Align.MIN)).moved(
        bd.Location((mc_x, T.GB_FACE_Y - 2.6, 38.5)))
    bridge = bridge & bd.Cylinder(r_out, 10, align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN)).moved(bd.Location((mc_x, mc_y, 35)))
    bridge = bridge - bd.Cylinder(r_in, 10, align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN)).moved(bd.Location((mc_x, mc_y, gtop - 0.2)))
    c = c + bridge

    # Fill -X gap between ARM_POST (X <= 35.3, Y 10.2..22.0) and the motor-can sleeve (stays Y <= 12.8 below Z 44.3
    # to clear P02's gearbox lid top Z 44.025 at Y >= 13.0, Y <= 21.8 in Z 45.6..54.4 for P02's tab, and X >= 38.0 above Z 71.5
    # to keep CLAMP_BOLTS[2] at (33.6, 75.1) open for its M3 hex nut H22 + wrench)
    wf_z0 = 40.8       # clears gearbox corner screws (Z_max 39.825 at Y 12.0..12.8) while bonding cleanly into front wall
    lid_clr_z0 = 44.3  # clears P02's gearbox lid top (44.025) for Y >= 12.8
    web_l = bd.Box(mc_x - 34.5, T.GB_FACE_Y - 10.2, ARM_Z[1] - wf_z0, align=(bd.Align.MIN, bd.Align.MIN, bd.Align.MIN)).moved(
        bd.Location((34.5, 10.2, wf_z0)))
    web_l = web_l + bd.Box(mc_x - 34.5, 21.8 - 10.2, ARM_Z[1] - lid_clr_z0, align=(bd.Align.MIN, bd.Align.MIN, bd.Align.MIN)).moved(
        bd.Location((34.5, 10.2, lid_clr_z0)))
    # Extend upper -X web back to the clamp flange (Y 23.95) above P02's tab (Z 54.4..71.5);
    # the lower Z 43.5..46.25 region is transferred cleanly onto P02's own gearbox lid & upper-left tab.
    web_l = web_l + bd.Box(mc_x - 34.5, mc_y - 0.1 - 10.2, ARM_Z[1] - 54.4, align=(bd.Align.MIN, bd.Align.MIN, bd.Align.MIN)).moved(
        bd.Location((34.5, 10.2, 54.4)))
    web_l = web_l + bd.Box(mc_x - 38.0, mc_y - 0.1 - 10.2, CLAMP_TOP_Z - ARM_Z[1], align=(bd.Align.MIN, bd.Align.MIN, bd.Align.MIN)).moved(
        bd.Location((38.0, 10.2, ARM_Z[1])))
    web_l = web_l - bd.Cylinder(r_in, CLAMP_TOP_Z - wf_z0 + 4.0, align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN)).moved(
        bd.Location((mc_x, mc_y, wf_z0 - 2.0)))
    c = c + web_l

    # Fill +X gap between front wall / _CAP_TAB_R column (X 65.25..72.75, Y 10.2..12.8) and the +X motor-can sleeve;
    # keep flush at _CAP_TAB_R column top (Z 53.75) so nothing sticks out above it
    zt0, zt1 = _CAP_TAB_R[1] - CAP_BOSS_R - 0.4, _CAP_TAB_R[1] + CAP_BOSS_R + 0.4
    col_top_z = _CAP_TAB_R[1] + CAP_BOSS_R  # 53.75
    web_r = bd.Box(72.75 - mc_x, T.GB_FACE_Y - 10.2, col_top_z - wf_z0, align=(bd.Align.MIN, bd.Align.MIN, bd.Align.MIN)).moved(
        bd.Location((mc_x, 10.2, wf_z0)))
    web_r = web_r - bd.Cylinder(r_in, 30.0, align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN)).moved(
        bd.Location((mc_x, mc_y, wf_z0 - 1.0)))
    c = c + web_r

    for f in _clamp_flanges(mc_y - 0.1 - CLAMP_FL_T, mc_y - 0.1):
        c = c + f
    for x, z in CLAMP_BOLTS:
        c = c - _ycyl(1.7, mc_y - 10.0, mc_y + 1.0, x, z)
    # Upper +X snap-clip catch notch on P01's clamp flange (Z = 55.2..63.8, replacing lower +X CLAMP_BOLT)
    with bd.BuildPart() as _fl_notch:
        with bd.BuildSketch(bd.Plane.XY.offset(55.0)):
            with bd.BuildLine():
                bd.Polyline(
                    (72.6, mc_y - 0.1 - CLAMP_FL_T - 0.3), (75.3, mc_y - 0.1 - CLAMP_FL_T - 0.3),
                    (75.3, mc_y + 0.1), (72.6, mc_y + 0.1),
                    (72.6, mc_y - 0.3), (71.2, mc_y - 1.7), (71.2, mc_y - 0.1 - CLAMP_FL_T - 0.3),
                    (72.6, mc_y - 0.1 - CLAMP_FL_T - 0.3),
                )
            bd.make_face()
        bd.extrude(amount=9.0)
    c = c - _fl_notch.part
    # notches where the cap's two upper screw tabs / ribs pass beside the can along +Y:
    #   +X tab (extended down to Z 43.5 onto P02's lid) at Y >= 12.8, X >= 65.0; -X tab at Y >= 21.8, X <= 40.5
    c = c - bd.Box(20, 40, zt1 - 43.2, align=(bd.Align.MIN, bd.Align.MIN, bd.Align.MIN)).moved(bd.Location((65.0, T.GB_FACE_Y, 43.2)))
    c = c - bd.Box(20, 40, zt1 - zt0, align=(bd.Align.MAX, bd.Align.MIN, bd.Align.MIN)).moved(bd.Location((mc_x - r_in + 0.2, ARM_POST[3] - 0.1, zt0)))
    return c


def build_motor_cap_option1() -> bd.Part:
    """removable motor cap (pulls off along +Y): back / +X / bottom walls, lid, can sleeve + 4 screw tabs (0.2 mm off the base)"""
    full = _build_carriage_pod_full()
    cy0 = CAP_Y0 + 0.2
    cap = full & _cap_region(0.2)
    # lower tabs: a plate on the +X wall over the base's ear
    x0 = T.GB_X_CENTER + M.GB_W / 2 + 0.8
    cap = cap + bd.Box(_CAP_EAR_X + CAP_BOSS_R - x0, CAP_TAB_Y1 - cy0, _CAP_EAR_Z[1] - _CAP_EAR_Z[0] + 2 * CAP_BOSS_R,
                       align=(bd.Align.MIN, bd.Align.MIN, bd.Align.MIN)).moved(bd.Location((x0, cy0, _CAP_EAR_Z[0] - CAP_BOSS_R)))
    # Lower +X compliant PETG outer squeeze-release snap-clip (Z = 14.3..29.7, clicks into P01's +X ear notch!)
    with bd.BuildPart() as _lo_clip:
        with bd.BuildSketch(bd.Plane.XY.offset(14.3)):
            with bd.BuildLine():
                bd.Polyline(
                    (76.65, CAP_TAB_Y1 - 0.2), (78.75, CAP_TAB_Y1 - 0.2),
                    (78.75, 6.4), (76.65, 6.4), (75.25, 7.8), (75.25, 9.2),
                    (76.65, 10.6), (76.65, CAP_TAB_Y1 - 0.2),
                )
            bd.make_face()
        bd.extrude(amount=15.4)
    cap = cap + _lo_clip.part
    # Compact lower -X compliant PETG snap-clip (Z = 20.2..32.8):
    # Anchored flush to P02's flat back face (Y = 35.3..39.45 -> 0.00 g support!), short 8 mm arm runs forward right
    # along P01's -X gearbox wall (X = 30.9..33.05, tucked inside ARM_POST X>=29.0!) and clicks into P01's catch notch!
    back_y1_l = T.GB_FACE_Y + M.GB_H / 2 + M.MOTOR_D / 2 + 0.8 + 2.4  # 39.45 (flush with P02 flat back wall)
    cap = cap + bd.Box(CAP_X0 + 1.5 - 30.9, back_y1_l - 35.3, 12.6, align=(bd.Align.MIN,) * 3).moved(
        bd.Location((30.9, 35.3, 20.2)))
    with bd.BuildPart() as _lo_l_clip:
        with bd.BuildSketch(bd.Plane.XY.offset(20.2)):
            with bd.BuildLine():
                bd.Polyline(
                    (33.05, 35.5), (30.9, 35.5),
                    (30.9, 27.1), (33.05, 27.1), (34.35, 28.4), (34.35, 29.9),
                    (33.05, 31.2), (33.05, 35.5),
                )
            bd.make_face()
        bd.extrude(amount=12.6)
    cap = cap + _lo_l_clip.part
    # upper right guide rib down to Z 43.5 so it seats solidly into P02's gearbox lid (Z 44.025)
    mc_x, mc_y, bore = T.GB_X_CENTER, T.GB_FACE_Y + M.GB_H / 2, M.MOTOR_D / 2 + 0.8
    x, z, _ = _CAP_TAB_R
    rib_z0 = 43.5
    cap = cap + bd.Box(x + CAP_BOSS_R - (mc_x + bore), mc_y + 2.0 - cy0, z + CAP_BOSS_R - rib_z0, align=(bd.Align.MIN, bd.Align.MIN, bd.Align.MIN)).moved(
        bd.Location((mc_x + bore, cy0, rib_z0)))
    # upper left guide tab: plate on the arm post's back face (Y 22.2..25.4), plus rib down to Z 43.5 onto P02's gearbox lid (X >= 35.5)
    x, z, yj = _CAP_TAB_L
    px0 = ARM_POST[0] + 0.5
    cap = cap + bd.Box(mc_x - bore - px0, 3.2, 2 * CAP_BOSS_R, align=(bd.Align.MIN, bd.Align.MIN, bd.Align.MIN)).moved(
        bd.Location((px0, yj + 0.2, z - CAP_BOSS_R)))
    cap = cap + bd.Box(mc_x - bore - CAP_X0, 3.2, z - rib_z0, align=(bd.Align.MIN, bd.Align.MIN, bd.Align.MIN)).moved(
        bd.Location((CAP_X0, yj + 0.2, rib_z0)))
    # can clamp: the sleeve's back half runs on up to CLAMP_TOP_Z, flanges + 2x top M3 bolt holes + upper +X snap-clip
    cmx, cmy, r_in, r_out = _clamp_geom()
    z1 = T.GB_Z_CENTER + M.GB_L / 2 + 0.8 + 2.4 - 2.0 + M.MOTOR_L            # top of the original sleeve (72.8)
    ext = bd.Cylinder(r_out, CLAMP_TOP_Z - z1 + 0.5, align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN)).moved(bd.Location((cmx, cmy, z1 - 0.5))) \
        - bd.Cylinder(r_in, CLAMP_TOP_Z - z1 + 3, align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN)).moved(bd.Location((cmx, cmy, z1 - 1.5)))
    ext = ext & bd.Box(2 * r_out + 2, r_out + 1, 20, align=(bd.Align.CENTER, bd.Align.MIN, bd.Align.MIN)).moved(bd.Location((cmx, cmy, z1 - 2)))
    cap = cap + ext
    for f in _clamp_flanges(cmy, cmy + CLAMP_FL_T):
        cap = cap + f
    # flat-sided can sleeve: the back half's OUTSIDE is a plain box (flat back face = print bed), the bore stays round
    sq_z0 = T.GB_Z_CENTER + M.GB_L / 2 + 0.8 + 2.4 - 0.5                   # from the gearbox block's top up to the clamp top
    cap = cap + bd.Box(2 * r_out, r_out, CLAMP_TOP_Z - sq_z0, align=(bd.Align.MIN,) * 3).moved(bd.Location((cmx - r_out, cmy, sq_z0)))
    cap = cap - bd.Cylinder(r_in, CLAMP_TOP_Z - sq_z0 + 2, align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN)).moved(
        bd.Location((cmx, cmy, sq_z0 - 1)))
    for x, z in CLAMP_BOLTS:
        cap = cap - _ycyl(1.7, cmy - 1.0, cmy + CLAMP_FL_T + 1.0, x, z)
    # Upper +X compliant PETG outer squeeze-release snap-clip (Z = 55.5..63.3, clicks into P01's +X clamp flange!)
    with bd.BuildPart() as _hi_clip:
        with bd.BuildSketch(bd.Plane.XY.offset(55.5)):
            with bd.BuildLine():
                bd.Polyline(
                    (72.85, cmy + CLAMP_FL_T - 0.2), (74.95, cmy + CLAMP_FL_T - 0.2),
                    (74.95, cmy - 3.25), (72.85, cmy - 3.25),
                    (71.45, cmy - 2.55), (71.45, cmy - 1.85),
                    (72.85, cmy - 0.45), (72.85, cmy + CLAMP_FL_T - 0.2),
                )
            bd.make_face()
        bd.extrude(amount=7.8)
    cap = cap + _hi_clip.part
    gb_y1 = T.GB_FACE_Y + M.GB_H + 0.8 + 2.4
    back_y1 = cmy + r_out  # 39.45 mm: flush with outer motor-can sleeve apex (eliminates Z=41.6 back overhang!)
    gb_x0 = max(CAP_X0, T.GB_X_CENTER - M.GB_W / 2 - 0.8 - 2.4)
    gb_x1 = T.GB_X_CENTER + M.GB_W / 2 + 0.8 + 2.4
    gb_z0 = T.GB_Z_CENTER - M.GB_L / 2 - 0.8 - 2.4
    gb_z1 = T.GB_Z_CENTER + M.GB_L / 2 + 0.8 + 2.4
    cap = cap + bd.Box(gb_x1 - gb_x0, back_y1 - (gb_y1 - 1.0), gb_z1 - gb_z0,
                       align=(bd.Align.MIN, bd.Align.MIN, bd.Align.MIN)).moved(bd.Location((gb_x0, gb_y1 - 1.0, gb_z0)))
    cap = engrave(cap, mark("motor_cap"), (T.GB_X_CENTER, back_y1, 17.0), (-1, 0, 0), (0, 1, 0), 5.0)
    if isinstance(cap, bd.Compound) or len(cap.solids()) > 1:
        cap = max(cap.solids(), key=lambda q: q.volume) if len(cap.solids()) > 1 else cap
    cap.label = "Option1_Motor_Cap"
    cap.color = bd.Color(0.11, 0.29, 0.60)      # navy
    return cap


def build_20t_servo_pinion() -> bd.Part:
    """20T MOD=1.25 Driver Gear (Z=18.0..26.0) at X = -37.5, bolted with 4x M3 to the 25T Aluminum Horn."""
    g20_pts = involute_gear_pts(GEAR_20T_Z)
    # Rotate by half-tooth (360 / (2*20) = 9 deg) so teeth mesh cleanly between 40T teeth at C = 37.5 mm!
    with bd.BuildPart() as g20:
        with bd.Locations(bd.Location((SERVO_PIVOT_X, 0, GEAR_Z0), (0, 0, 9.0))):
            with bd.BuildSketch():
                bd.Polygon(*g20_pts, align=None)
            bd.extrude(amount=GEAR_W)
        # Center M3 spline-screw access bore + 4x M3 clearance holes matching 25T horn (Ø14 mm PCD)
        with bd.Locations((SERVO_PIVOT_X, 0, GEAR_Z0 + GEAR_W + 0.5)):
            bd.Hole(radius=2.0, depth=GEAR_W + 1.0)
        for sx in (-1, 1):
            for sy in (-1, 1):
                with bd.Locations((SERVO_PIVOT_X + sx * 5.0, sy * 5.0, GEAR_Z0 + GEAR_W + 0.5)):
                    bd.Hole(radius=1.7, depth=GEAR_W + 1.0)

    part = g20.part
    part = engrave(part, PART_IDS["gear_20t"], (SERVO_PIVOT_X + 9.8, 0.0, GEAR_Z0), (0, 1, 0), (0, 0, -1), 1.6)
    part.label = "Option1_20T_Servo_Gear"
    part.color = bd.Color(0.95, 0.58, 0.16)
    return part


def build_25t_horn_offset() -> bd.Part:
    """Ø20 mm CNC Aluminum 25T Round Horn at X = -37.5, Z = 26.4..29.9."""
    with bd.BuildPart() as hn:
        with bd.Locations((SERVO_PIVOT_X, 0, HORN_Z0)):
            bd.Cylinder(radius=10.0, height=HORN_H, align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN))
            bd.Cylinder(radius=S.SPLINE_D / 2 + 0.05, height=HORN_H + 0.5, align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN), mode=bd.Mode.SUBTRACT)
        for sx in (-1, 1):
            for sy in (-1, 1):
                with bd.Locations((SERVO_PIVOT_X + sx * 5.0, sy * 5.0, HORN_Z0 + HORN_H + 0.5)):
                    bd.Hole(radius=1.35, depth=HORN_H + 1.0)
    part = hn.part
    part.label = "Option1_25T_Alum_Horn"
    part.color = bd.Color(0.85, 0.25, 0.25)
    return part


def build_body_mount_option1() -> bd.Part:
    """Stationary Robot Body Frame:
    - Rigid M8 spindle bridge at (0, 0, Z = 28.0 .. 33.0) clamping the Dual 608ZZ bearings
    - Full 4-wall cage at X = -37.5 holding TD-8125MG (above the 20T gear & 25T horn!)
    - Top Robot Column Clamp (4x M4 holes for 28 x 24 mm column)."""
    srv_l = S.BODY_L + 0.6     # 40.6
    srv_w = S.BODY_W + 0.6     # 21.1
    mount_l = S.EAR_SPAN + 4.0 # 58.5
    mount_w = srv_w + 6.4      # 27.5
    ear_z_bot = SERVO_TOP_Z - S.BOT_H - S.MID_H - S.EAR_T  # 43.5
    ear_z_top = ear_z_bot + S.EAR_T                        # 46.0
    top_plate_z1 = SERVO_TOP_Z + 5.0                       # 78.5

    with bd.BuildPart() as bm:
        # 1. Servo Cage (Z = 46.0 .. 78.5) centered at SERVO_X_OFF (-47.5)
        with bd.Locations((SERVO_X_OFF, 0, ear_z_top)):
            bd.Box(mount_l, mount_w, top_plate_z1 - ear_z_top, align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN))

        # 2. Structural Bridge Beam from Servo Cage (X=-37.5) over to M8 Bearing Spindle (X=0, Y=0) at Z = 28.0..33.0
        #    Wait: keep bridge ABOVE the 40T gear (Z=26.0) & 20T gear/horn (horn top = 29.9) -> put bridge at Z = 30.8..36.0?
        #    At X = 0 (over M8 bearing): cap is at Z = 28.0 .. 33.0 (clears top 608ZZ outer race by 1.0 mm via inner spacer!).
        #    And between X = -26 .. -12 (clear of 25T horn R=10 at X=-37.5), bridge slopes/steps up to ear_z_top (46.0)!
        with bd.Locations((0, 0, 28.0)):
            bd.Cylinder(radius=12.0, height=5.0, align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN))
        # Structural truss arm connecting M8 spindle cap (0, 0, 28..33) to Servo Cage (-18, 0, 46..52)
        # Split into two outer side cheeks at Y = ±15.5 mm (completely outside 25T horn R=10 and 40T gear!)
        # Axle column: Z 28..53.5 (r 12) + 45-deg self-supporting cone Z 53.5..59.5 (r 12 -> r 6 spacer seat)
        with bd.Locations((0, 0, 28.0)):
            bd.Cylinder(radius=AXLE_COL_R, height=53.5 - 28.0, align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN))
        with bd.Locations((0, 0, 53.5)):
            bd.Cone(AXLE_COL_R, 6.0, AXLE_COL_Z1 - 53.5, align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN))
        # Solid web between the cheeks + round the column (Z 28 .. 46.5, X -19 .. 2)
        with bd.Locations((-19.0, -19.0, 28.0)):
            bd.Box(21.0, 38.0, 18.5, align=(bd.Align.MIN, bd.Align.MIN, bd.Align.MIN))
        for sy in (-1, 1):                       # cheeks 6.5 mm thick: Y 12.5 .. 19.0, running under servo cage
            with bd.Locations((-35.0, sy * 15.75, 28.0)):
                bd.Box(74.0, 6.5, 18.5, align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN))
            with bd.Locations((0, sy * 10.0, 28.0)):
                bd.Box(16.0, 11.0, 5.0, align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN))
            # 45-deg lofted corbel on column side tab (Z=33.0 -> 46.5 into axle column)
            with bd.BuildSketch(bd.Plane.XY.offset(33.0)):
                with bd.Locations((0.0, sy * 10.0)):
                    bd.Rectangle(16.0, 11.0)
            with bd.BuildSketch(bd.Plane.XY.offset(46.50)):
                with bd.Locations((-1.0, sy * 2.5)):
                    bd.Rectangle(6.0, 5.0)
            bd.loft()
            # 45-deg cheek balcony bevel along servo cage (X=-72.0..-18.25, Z=46.45..51.75, clear of P01 sweep)
            y_in, y_out = sy * 13.70, sy * 19.0
            with bd.BuildSketch(bd.Plane.YZ.offset(-72.0)):
                bd.insert(bd.Polygon((y_in, 46.45), (y_out, 46.45), (y_in, 46.45 + 5.30), align=None))
            bd.extrude(amount=53.75)

        # In P01 sweep zone (X=-18.25..+2.0), chamfer bridge cheek upper-outer edge at 45 deg (Z=46.5 -> 41.25)
        for sy in (-1, 1):
            y_in, y_out = sy * 13.75, sy * 19.1
            with bd.BuildSketch(bd.Plane.YZ.offset(-18.25)):
                bd.insert(bd.Polygon((y_in, 46.55), (y_out, 46.55), (y_out, 41.20), align=None))
            bd.extrude(amount=20.30, mode=bd.Mode.SUBTRACT)

        # Top-bearing boss under the top plate (inner race of the top 608ZZ is clamped to its face, Z = BOSS_Z0)
        with bd.Locations((0, 0, BOSS_Z0)):
            bd.Cylinder(radius=BOSS_R, height=SERVO_TOP_Z + 5.0 - BOSS_Z0, align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN))

        # 3. Top Robot Column Clamp Plate spanning X = -76.75 .. +12.0 mm (flush with servo cage, Z = 78.5 .. 83.0)
        with bd.Locations((-32.375, 0, top_plate_z1)):
            bd.Box(88.75, 36.0, 4.5, align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN))

    part = bm.part
    # Self-supporting 45-deg V-groove in web top (X=-18.25..+2.0, Z=46.5 -> 32.75), sparing r=12 axle column
    with bd.BuildPart() as vg:
        with bd.BuildSketch(bd.Plane.YZ.offset(-18.25)):
            bd.insert(bd.Polygon((-13.75, 46.55), (13.75, 46.55), (0.0, 46.55 - 13.75), align=None))
        bd.extrude(amount=20.30)
    col_keep = bd.Cylinder(AXLE_COL_R, 40.0, align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN)).moved(bd.Location((0.0, 0.0, 26.0)))
    part = part - (vg.part - col_keep)

    with bd.BuildPart() as bm_cuts:
        bd.insert(part)
        # Common axle bore (8 mm close fit) + top end-screw counterbore
        with bd.Locations((0, 0, 26.0)):
            bd.Cylinder(radius=4.05, height=AXLE_Z[1] - 26.0 + 0.2, align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN), mode=bd.Mode.SUBTRACT)
        with bd.Locations((0, 0, AXLE_Z[1])):
            bd.Cylinder(radius=AXLE_TOP_CB_R, height=top_plate_z1 + 4.5 - AXLE_Z[1] + 0.5, align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN), mode=bd.Mode.SUBTRACT)

        # M3 through-hole (clean circle, no teardrop)
        with bd.Locations(bd.Location((-55.0, 0.0, 32.0), (90, 0, 0))):
            bd.Cylinder(radius=1.65, height=40.0, align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.CENTER), mode=bd.Mode.SUBTRACT)

        for sx in (-1, 1):
            cx = -32.0 + sx * 30.0
            for sy in (-1, 1):
                cy = sy * 12.0
                with bd.Locations((cx, cy, top_plate_z1 + 5.0)):
                    bd.Hole(radius=2.25, depth=6.0)
                # Side-entry captive M4 hex nut slot + 45-deg gable roof (Z 74.0 -> 70.35)
                y_in = cy - sy * 4.4
                y_out = sy * (mount_w / 2.0 + 0.5)
                y0_s, y1_s = min(y_in, y_out), max(y_in, y_out)
                with bd.Locations((cx, (y0_s + y1_s) / 2.0, 74.0)):
                    bd.Box(7.3, y1_s - y0_s, top_plate_z1 - 74.0 + 0.05, align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN), mode=bd.Mode.SUBTRACT)
                with bd.BuildSketch(bd.Plane.XZ.offset(-y1_s)):
                    bd.insert(bd.Polygon((cx - 3.65, 74.05), (cx, 74.05 - 3.65), (cx + 3.65, 74.05), align=None))
                bd.extrude(amount=y1_s - y0_s, mode=bd.Mode.SUBTRACT)
                with bd.Locations((cx, cy, 73.6)):     # M4 bolt tip clearance pocket (above SERVO_TOP_Z = 73.5)
                    bd.Cylinder(2.5, top_plate_z1 - 73.5, align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN), mode=bd.Mode.SUBTRACT)

        # 4. Subtract flipped TD-8125MG servo pocket cleanly + wire-boot slot with 45-deg gable roof
        with bd.Locations((SERVO_X_OFF, 0, SERVO_CAP_Z - 0.3)):
            bd.Box(srv_l, srv_w, (SERVO_TOP_Z - SERVO_CAP_Z) + 0.8, align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN), mode=bd.Mode.SUBTRACT)
        wx0, wx1 = SERVO_X_OFF - S.BODY_L / 2 - 10.0, SERVO_X_OFF - S.BODY_L / 2 + 2.0
        with bd.Locations(((wx0 + wx1) / 2.0, 0, SERVO_TOP_Z - 14.0)):
            bd.Box(wx1 - wx0, 9.0, 14.0, align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN), mode=bd.Mode.SUBTRACT)
        with bd.BuildSketch(bd.Plane.YZ.offset(wx0)):
            bd.insert(bd.Polygon((-4.55, 59.55), (0.0, 59.55 - 4.55), (4.55, 59.55), align=None))
        bd.extrude(amount=wx1 - wx0, mode=bd.Mode.SUBTRACT)
        # Clear any overlap with Ø20 mm horn + 40T gear below Z = 32.0
        with bd.Locations((SERVO_PIVOT_X, 0, 25.0)):
            bd.Cylinder(radius=12.0, height=7.5, align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN), mode=bd.Mode.SUBTRACT)

        # 5. 4x M3 servo ear holes
        for sx in (-1, 1):
            for sy in (-1, 1):
                with bd.Locations((SERVO_X_OFF + sx * S.HOLE_PITCH_X / 2, sy * S.HOLE_PITCH_Y / 2, ear_z_top + 10.0)):
                    bd.Hole(radius=1.4, depth=12.0)

    part = bm_cuts.part
    part = engrave(part, mark("body_mount"), (SERVO_X_OFF, mount_w / 2, 62.0), (-1, 0, 0), (0, 1, 0), 5.0)
    part.label = "Option1_Body_Mount"
    part.color = bd.Color(0.20, 0.72, 0.45)
    return part


# --- Fasteners (all metric, ISO/DIN, stocked by Sri Lankan fastener shops; see FASTENERS) ---
DECK_SCREWS = [(sx, sy) for sx in (-10.0, 10.0) for sy in (-G.WHEEL_Y, G.WHEEL_Y)]        # carriage pod -> MT0134
DECK_TOP_Z = G.PLATE_T + 5.5                                                               # 8.5
MOTOR_SCREWS = [(T.GB_X_CENTER + sx * 9.0, T.GB_Z_CENTER + sz * 16.5) for sx in (-1, 1) for sz in (-1, 1)]   # (X, Z)
MOTOR_WALL_Y = T.GB_FACE_Y - 2.6                                                           # outer face of the pod wall (10.2)
EAR_SCREWS = [(SERVO_X_OFF + sx * S.HOLE_PITCH_X / 2, sy * S.HOLE_PITCH_Y / 2) for sx in (-1, 1) for sy in (-1, 1)]
EAR_BOT_Z = SERVO_TOP_Z - S.BOT_H - S.MID_H - S.EAR_T                                      # 43.5: underside of the ears
HORN_SCREWS = [(SERVO_PIVOT_X + sx * 5.0, sy * 5.0) for sx in (-1, 1) for sy in (-1, 1)]
COLUMN_SCREWS = [(-32.0 + sx * 30.0, sy * 12.0) for sx in (-1, 1) for sy in (-1, 1)]
TOP_PLATE_Z0 = SERVO_TOP_Z + 5.0                                                           # 78.5

FASTENERS = [   # (part with SHOPPING_LIST ID, qty per pod, where, buy as)
    ("[H14] M5 x 12 button head (ISO 7380), A2 or 10.9 black", 4, "carriage pod deck -> MT0134 plate", "+ 4 x [H15] M5 nyloc (DIN 985) under the plate"),
    ("[H16] M3 x 6 button head (ISO 7380)", 4, "4632-370 gearbox -> pod wall (head 1.65 high: 1.25 mm clear of the pinion)", "into the gearbox's tapped bosses; the 0.8 mm wall skin is clamped onto the boss"),
    ("[H18] M3 x 14 pan head thread-forming (for plastics, 'PT' / self-tapping)", 4, "TD-8125MG ears -> body mount", "or M3 x 14 machine screw + M3 heat-set insert"),
    ("[H19] M3 x 12 pan head thread-forming (for plastics, 'PT' / self-tapping)", 5, "motor cap -> carriage pod (4) + pinion cover -> arm post (1)", "or M3 x 12 + M3 heat-set insert"),
    ("[H20] M3 x 10 pan head thread-forming (for plastics, 'PT' / self-tapping)", 6, "pinion cover -> ear beside the front wall (2) + P11 40T gear -> deck posts (4)", ""),
    ("[H21] M3 x 10 socket cap (DIN 912) + [H22] M3 hex nut (DIN 934, 5.5 AF x 2.4)", 3, "motor can clamp: P01's front half-shell <-> the cap's half (flanges)", "use M3 x 12 if substituting 4 mm thick DIN 985 nyloc"),
    ("[H17] M3 x 12 socket cap (DIN 912)", 5, "20T gear -> 25T aluminium horn (4) + 623ZZ pinion outboard bearing -> motor shaft (1)", ""),
    ("M3 x 8 servo spline screw", 1, "horn -> servo spline", "supplied with the servo"),
    ("[H13] M4 x 35 socket cap (DIN 912) + [H25] M4 hex nut (DIN 934, 7.0 AF)", 4, "40 x 25 x 2 hollow column front -> P04 side-entry nut traps (fit with servo installed!)", "+ 4 x [H12] M4 steel washer + 4 x [H26] M4 EPDM rubber washer (9 x 1.2) + P07 anti-crush plug"),
    ("[M01] 8 mm steel rod (bright mild / silver steel), 69 mm, both ends drilled + tapped M4 x 10", 1, "common swivel axle through both 608ZZ", "+ [M02..M04] 12 x 8.2 steel spacers: 12, 4.5 (trim), 1.5 mm"),
    ("[H10] M4 x 10 socket cap (DIN 912) + M4 washer: 1 x [H11] DIN 9021 (12 mm, bottom), 1 x [H12] DIN 125 (top)", 2, "axle end screws", "bottom pushes the stack up to the cap, top locks the rod to the plate"),
    ("[H04] 608ZZ (8 x 22 x 7)", 2, "swivel: one in the tower, one in the top arm (55 mm apart)", "tronic.lk / bearing shops (608-2RS for dust)"),
    ("[H68] M2 x 6 pan head screw, brass or nylon (non-magnetic)", 1, "P08 sensor PCB -> P08 tip (between the two 49E, over the crossing magnet)", "thread-forming into a 1.6 mm pilot"),
    ("[H24] 623ZZ (3 x 10 x 4)", 1, "pinion outboard support: seated in P03 cover front boss, bolted into E01 shaft tip by 1 x H17", "tronic.lk / 3D-printer shops"),
]


def _cz(r, z0, z1, x, y, seg=None):
    c = bd.Cylinder(r, z1 - z0, align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN))
    return c.moved(bd.Location((x, y, z0)))


def _hexz(r, z0, z1, x, y, rot=0.0):
    with bd.BuildPart() as h:
        with bd.Locations((x, y, z0)):
            with bd.BuildSketch():
                bd.RegularPolygon(r, 6, rotation=rot)
            bd.extrude(amount=z1 - z0)
    return h.part


def build_fasteners():
    """screws of the pod in the pod frame: turning with the carriage / on the body mount / turning with the 20T gear"""
    turn, fixed, gear = [], [], []
    pcover, cap, pinion = [], [], []             # own meshes: they come off with their part (viewer exploded view)
    for x, y in DECK_SCREWS:                     # button head on the deck, nyloc under the MT0134 plate
        turn += [_cz(4.75, DECK_TOP_Z, DECK_TOP_Z + 2.75, x, y), _cz(2.5, -3.5, DECK_TOP_Z, x, y), _hexz(4.6, -5.0, 0.0, x, y)]
    for x, z in MOTOR_SCREWS:                    # button head on the pod wall's outer face, into the gearbox bosses
        rot = bd.Location((x, MOTOR_WALL_Y, z), (-90, 0, 0))
        cyl = lambda r, h0, h1: bd.Cylinder(r, h1 - h0, align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN)).moved(bd.Location((0, 0, h0)))
        turn += [cyl(2.85, -1.65, 0.0).moved(rot), cyl(1.5, 0.0, 6.0).moved(rot)]
    for x, z, yf in PC_SCREWS:                   # pinion cover -> base: pan head in the cover's counterbore, along +Y
        yh = yf - 0.2 - 3.0
        pcover += [_ycyl(2.75, yh - 2.4, yh, x, z), _ycyl(1.5, yh, yh + (10.0 if yf == CAP_BASE_Y0 else 12.0), x, z)]
    cmx, cmy, _, _ = _clamp_geom()
    for x, z in CLAMP_BOLTS:                     # 2x top H21 M3 x 10 socket cap + H22 M3 hex nut (explode with motor cap!)
        ny1 = cmy - 0.1 - CLAMP_FL_T
        cap += [_ycyl(2.75, cmy + CLAMP_FL_T, cmy + CLAMP_FL_T + 3.0, x, z),
                _ycyl(1.5, cmy + CLAMP_FL_T - 10.0, cmy + CLAMP_FL_T, x, z),
                _hexz(3.175, 0.0, 2.4, 0.0, 0.0).moved(bd.Location((x, ny1 - 2.4, z), (-90, 0, 0)))]
    # H17 M3 x 12 socket cap clamping 623ZZ inner race + stepped retainer into E01 shaft tip (Y -3.0..+3.0)
    pinion += [_ycyl(2.75, PC_FRONT[0] - 3.0, PC_FRONT[0], T.PINION_X, T.PINION_Z),
               _ycyl(1.5, PC_FRONT[0], PC_FRONT[0] + 12.0, T.PINION_X, T.PINION_Z)]
    for x, y in EAR_SCREWS:                      # pan head under the ears, up into the body mount
        fixed += [_cz(2.75, EAR_BOT_Z - 2.4, EAR_BOT_Z, x, y), _cz(1.5, EAR_BOT_Z, EAR_BOT_Z + 14.0, x, y)]
    for x, y in COLUMN_SCREWS:                   # Option B: M4 x 35 + DIN 125 steel washer + EPDM rubber washer (1.2 mm, thermal expansion) -> captive M4 nut
        z_tube_front = TOP_PLATE_Z0 + 4.5 + 25.0
        fixed += [_cz(4.5, z_tube_front, z_tube_front + 1.2, x, y),
                  _cz(4.5, z_tube_front + 1.2, z_tube_front + 2.0, x, y),
                  _cz(3.5, z_tube_front + 2.0, z_tube_front + 6.0, x, y),
                  _cz(2.0, z_tube_front + 2.0 - 35.0, z_tube_front + 2.0, x, y),
                  _hexz(4.04, TOP_PLATE_Z0 - 3.2, TOP_PLATE_Z0, x, y, rot=30.0)]
    for x, y in G40_POSTS:                       # 40T gear -> deck posts: pan head sunk in the gear
        turn += [_cz(2.75, GEAR_Z0 + GEAR_W - G40_CB_DEPTH, GEAR_Z0 + GEAR_W - G40_CB_DEPTH + 2.4, x, y),
                 _cz(1.5, GEAR_Z0 + GEAR_W - G40_CB_DEPTH - 10.0, GEAR_Z0 + GEAR_W - G40_CB_DEPTH, x, y)]
    for x, y in HORN_SCREWS:                     # socket cap under the 20T gear, up into the horn
        gear += [_cz(2.75, GEAR_Z0 - 3.0, GEAR_Z0, x, y), _cz(1.5, GEAR_Z0, GEAR_Z0 + 12.0, x, y)]
    gear += [_cz(2.75, GEAR_Z0 - 2.0, GEAR_Z0, SERVO_PIVOT_X, 0), _cz(1.5, GEAR_Z0, SPLINE_TIP_Z + 3.0, SERVO_PIVOT_X, 0)]
    out = {}
    for k, lst in (("fasteners_turn", turn), ("fasteners_fixed", fixed), ("fasteners_gear", gear),
                   ("screws_pcover", pcover), ("screws_cap", cap), ("screw_pinion", pinion)):
        if lst:
            out[k] = bd.Compound(children=lst, label=k)
    return out


def build_assembled_parts():
    """Return dict of all 14 bodies in exact gantry-centered coordinates (mm)."""
    base = T.build_assembled_parts()
    # Replace carriage_pod, alum_horn, body_mount, servo_body, servo_spline with Option 1 versions
    carriage_pod = build_carriage_pod_option1()
    gear_40t = build_gear_40t_option1()
    motor_cap = build_motor_cap_option1()
    pinion_cover = build_pinion_cover_option1()
    bearing_bot = build_608zz_bearing(B_BOT_Z0)
    bearing_top = build_608zz_bearing(B_TOP_Z0)
    bearing_pinion = build_623zz_bearing()
    retainer = build_pinion_retainer_option1()
    m8_hardware = build_m8_bolt_assembly()
    gear_20t = build_20t_servo_pinion()
    alum_horn = build_25t_horn_offset()
    body_mount = build_body_mount_option1()
    fasteners = build_fasteners()

    servo_flip = bd.Location((SERVO_X_OFF, 0, SERVO_TOP_Z), (180, 0, 0))
    servo_solids = []
    for sub in (S.build_case_bottom(), S.build_case_mid(), S.build_case_top()):
        servo_solids.extend(sub.solids() if isinstance(sub, bd.Compound) else [sub])
    servo_body = bd.Compound(children=[s.moved(servo_flip) for s in servo_solids], label="TD8125MG_Body")
    spline_local_z = S.BOT_H + S.MID_H + S.TOP_BASE_H + S.RIDGE_H + S.BOSS_H
    servo_spline = S.build_spline().moved(bd.Location((S.SHAFT_X, 0, spline_local_z))).moved(servo_flip)

    return {
        "gantry_plate": base["gantry_plate"],
        "v_wheels": base["v_wheels"],
        "motor_housing": base["motor_housing"],
        "motor_shaft": base["motor_shaft"],
        "pinion": engrave(base["pinion"], PART_IDS["pinion"], (T.PINION_X, base["pinion"].bounding_box().min.Y, T.PINION_Z + 6.5),
                          (1, 0, 0), (0, -1, 0), 2.0),
        "retainer": retainer,
        "bearing_pinion": bearing_pinion,
        "carriage_pod": carriage_pod,
        "gear_40t": gear_40t,
        "motor_cap": motor_cap,
        "pinion_cover": pinion_cover,
        "bearing_bot": bearing_bot,
        "bearing_top": bearing_top,
        "m8_hardware": m8_hardware,
        "gear_20t": gear_20t,
        "alum_horn": alum_horn,
        "servo_spline": servo_spline,
        "servo_body": servo_body,
        "body_mount": body_mount,
        **fasteners,
        "t_rail": base["t_rail"],
        "t_rack": base["t_rack"],
    }


def build_bot_bearing_retainer_option1() -> bd.Part:
    """Drop-in bottom 608ZZ retaining & sealing ring (P01-RET): Ø21.8 OD x Ø14.0 ID x 5.9 mm (Z = 3.05..8.95).
    Clamped by MT0134 gantry plate against the bottom 608ZZ outer race; clears bottom M4 screw + Ø12 washer."""
    z0, z1 = G.PLATE_T + 0.05, B_BOT_Z0 - 0.05
    ring = (
        bd.Cylinder(B608_OD / 2.0 - 0.1, z1 - z0, align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN))
        - bd.Cylinder(7.0, (z1 - z0) + 2.0, align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN)).moved(bd.Location((0, 0, -1.0)))
    ).moved(bd.Location((0, 0, z0)))
    ring.label = "P01-RET_Bottom_608ZZ_Retainer"
    return ring


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    os.makedirs(SIM_MESH_DIR, exist_ok=True)

    parts = build_assembled_parts()
    axle_sub = build_axle_subparts()
    bot_ret = build_bot_bearing_retainer_option1()
    printable = {
        "opt1_carriage_pod_40t": parts["carriage_pod"],
        f"{PART_IDS['gear_40t']}_40t_swivel_gear": parts["gear_40t"],
        "opt1_bot_bearing_retainer": bot_ret,
        "opt1_motor_cap": parts["motor_cap"],
        "opt1_pinion_cover": parts["pinion_cover"],
        "opt1_body_mount": parts["body_mount"],
        f"{PART_IDS['axle_rod']}_axle_rod": axle_sub["axle_rod"],
        f"{PART_IDS['axle_spacer_bot']}_axle_spacer_bot": axle_sub["axle_spacer_bot"],
        f"{PART_IDS['axle_spacer_mid']}_axle_spacer_mid": axle_sub["axle_spacer_mid"],
        f"{PART_IDS['axle_spacer_top']}_axle_spacer_top": axle_sub["axle_spacer_top"],
        "opt1_20t_servo_gear": parts["gear_20t"],
        "opt1_25t_horn": parts["alum_horn"],
        "opt1_pinion_14t": parts["pinion"],
        "opt1_shaft_retainer": parts["retainer"],
    }
    for name, part in printable.items():
        bd.export_step(part, os.path.join(OUT_DIR, f"{name}.step"))
        bd.export_stl(part, os.path.join(OUT_DIR, f"{name}.stl"), tolerance=0.01, angular_tolerance=0.1)
        bb = part.bounding_box()
        print(f"{name:24s} -> {bb.size.X:.1f} x {bb.size.Y:.1f} x {bb.size.Z:.1f} mm")

    asm = bd.Compound(
        children=[v for v in parts.values() if getattr(v, "_wrapped", None) is not None and len(v.solids()) > 0],
        label="Option1_TSlot_Dual608ZZ_Assembly",
    )
    asm_step = os.path.join(OUT_DIR, "opt1_complete_assembly.step")
    bd.export_step(asm, asm_step)
    print(f"Exported full STEP: {asm_step}")

    # Export split STLs centered on each local pivot for Three.js animation
    pinion_origin = bd.Location((-T.PINION_X, 0, -T.PINION_Z))
    servo_origin = bd.Location((-SERVO_PIVOT_X, 0, 0))
    for k, v in parts.items():
        if k in ("motor_shaft", "pinion", "retainer", "screw_pinion"):
            m = v.moved(pinion_origin)
        elif k in ("gear_20t", "alum_horn", "servo_spline", "fasteners_gear"):
            m = v.moved(servo_origin)
        else:
            m = v
        if len(v.solids()) == 0:
            continue
        bd.export_stl(m, os.path.join(SIM_MESH_DIR, f"{k}.stl"), tolerance=0.01, angular_tolerance=0.1)
    print(f"Exported {len(parts)} rig meshes to {SIM_MESH_DIR}")


if __name__ == "__main__":
    main()
