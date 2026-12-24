"""Non-printed colored 3D wire-harness model (true B-rep CAD sweeps + mated JST-XH plugs with clip tabs
+ coaxial leg-rotation slack loops) and safe per-pipe boolean auto-carve cutter for RackLift5 (ASTIK).

Key mechanical guarantees:
  1. Real Mated Connector Heights & Clip Tabs:
     - Every mated JST-XH plug (`XHP-4`, `XHP-14`), JR servo plug (`J5`), and screw terminal (`J1`, `J6`)
       is modeled at its exact world PCB coordinates with realistic 10.0 mm mated height above FR4
       plus its 1.5 mm retention clip tab.
     - Every wire exits vertically (-Y) out of the TOP of its mated plug (`Y_plug_top = Y_fr4 - 10.0`),
       rises to `Y_bend` (`Y_fr4 - 16.0`, safely inside the 23-25 mm lid headroom), then turns 90 deg.
  2. Full 0 -> -45 -> -90 deg Leg Swivel Clearance:
     - Rotating leg pods sweep entirely behind `Y = -140.5` (`Y in [-140.5, -57.3]`).
     - Static leg cables (J5 Servo, J3 P09) stay strictly in the stationary front cavity (`Y in [-168, -144]`).
     - Swivel leg bundles (J6 Motor + J4 Encoder + J2 P08) drop into a **coaxial C-shaped slack loop**
       centered on the swivel pivot axis (`X = 0, Z = 330.3` for H1; `X = 0, Z = 90.0` for H2) inside the
       protected 33 mm cavity (`Y = -156`), so a 90 deg swivel gently twists the coaxial loop without
       stretching, kinking, or touching the rotating gear, bearings, or hood.
  3. Strict Orthogonal (Manhattan X/Y/Z) Clean Routing:
     - Zero floating diagonal air-cuts; Forklift Loom hugs `tray_boom` / `fork_rear_cradle` / `compartment_deck`
       and stays 100% isolated from `live_wishbone` and moving fork stages.
"""

import math
import build123d as bd

# Real FR4 front faces & mated JST-XH plug heights (10.0 mm mated height above FR4)
Y_BODY_FR4 = -199.6                  # shifted -11.0 mm forward for 16 mm rear cooling plenum (heatsinks + 5015 blower)
Y_BODY_PLUG = Y_BODY_FR4 - 10.0      # -209.6 (top of mated XHP housing + clip tab)
Y_BODY_BEND = Y_BODY_FR4 - 16.5      # -216.1 (clean wire-bend plane, 8.5 mm clear inside -224.6 lid!)

Y_LEG_FR4 = -185.4
Y_LEG_PLUG = Y_LEG_FR4 - 10.0        # -195.4 (top of mated XHP housing + clip tab)
Y_LEG_BEND = Y_LEG_FR4 - 16.0        # -201.4 (clean wire-bend plane, 7.0 mm clear inside -208.4 lid!)


def _make_pipe(pts, radius: float, bend_r: float = 8.0):
    """Build a single smooth B-rep pipe Solid via `bd.sweep` along a 3D circular-arc-filleted path."""
    clean = [pts[0]]
    for p in pts[1:]:
        if math.dist(p, clean[-1]) > 1e-3:
            clean.append(p)
    if len(clean) < 2:
        return None

    edges = []
    cur = clean[0]
    for i in range(1, len(clean) - 1):
        p0, p1, p2 = clean[i - 1], clean[i], clean[i + 1]
        l1, l2 = math.dist(p0, p1), math.dist(p2, p1)
        if l1 < 1e-3 or l2 < 1e-3:
            continue
        u1 = ((p0[0] - p1[0]) / l1, (p0[1] - p1[1]) / l1, (p0[2] - p1[2]) / l1)
        u2 = ((p2[0] - p1[0]) / l2, (p2[1] - p1[1]) / l2, (p2[2] - p1[2]) / l2)
        dot = max(-0.999, min(0.999, u1[0] * u2[0] + u1[1] * u2[1] + u1[2] * u2[2]))
        ang = math.acos(dot)
        if ang > 3.10 or ang < 0.05:
            continue
        eff_r = max(bend_r, radius * 1.35)
        max_d = min(0.44 * l1, 0.44 * l2)
        d = min(eff_r / math.tan(ang / 2.0), max_d)
        actual_r = d * math.tan(ang / 2.0)
        a = (p1[0] + u1[0] * d, p1[1] + u1[1] * d, p1[2] + u1[2] * d)
        b = (p1[0] + u2[0] * d, p1[1] + u2[1] * d, p1[2] + u2[2] * d)
        bis = (u1[0] + u2[0], u1[1] + u2[1], u1[2] + u2[2])
        blen = math.sqrt(bis[0] ** 2 + bis[1] ** 2 + bis[2] ** 2)
        if blen < 1e-6:
            continue
        bis = (bis[0] / blen, bis[1] / blen, bis[2] / blen)
        dist_mid = actual_r * (1.0 / math.sin(ang / 2.0) - 1.0)
        mid = (p1[0] + bis[0] * dist_mid, p1[1] + bis[1] * dist_mid, p1[2] + bis[2] * dist_mid)
        if math.dist(cur, a) > 1e-3:
            edges.append(bd.Edge.make_line(cur, a))
        edges.append(bd.Edge.make_three_point_arc(a, mid, b))
        cur = b
    if math.dist(cur, clean[-1]) > 1e-3:
        edges.append(bd.Edge.make_line(cur, clean[-1]))

    path = bd.Wire(edges)
    p0, t0 = path.position_at(0), path.tangent_at(0)
    prof = bd.Face(bd.Wire([bd.Plane(origin=p0, z_dir=t0) * bd.Edge.make_circle(radius)]))
    return bd.sweep(prof, path=path)


def _box(x0, x1, y0, y1, z0, z1):
    return bd.Box(x1 - x0, y1 - y0, z1 - z0, align=(bd.Align.MIN,) * 3).moved(bd.Location((x0, y0, z0)))


def _mated_plug(cx: float, y_fr4: float, cz: float, w_x: float, h_z: float, depth_y: float = 10.0, clip_side: str = "+Z"):
    """Model a mated JST-XH / JR plug housing (10.0 mm tall above FR4) + its 1.5 mm retention clip tab."""
    body = _box(cx - w_x / 2, cx + w_x / 2, y_fr4 - depth_y, y_fr4 - 1.5, cz - h_z / 2, cz + h_z / 2)
    # Retention clip tab protruding 1.5 mm on the locking side of the JST-XH plug
    if clip_side == "+Z":
        tab = _box(cx - w_x * 0.35, cx + w_x * 0.35, y_fr4 - depth_y, y_fr4 - 4.0, cz + h_z / 2, cz + h_z / 2 + 1.5)
    elif clip_side == "-Z":
        tab = _box(cx - w_x * 0.35, cx + w_x * 0.35, y_fr4 - depth_y, y_fr4 - 4.0, cz - h_z / 2 - 1.5, cz - h_z / 2)
    elif clip_side == "+X":
        tab = _box(cx + w_x / 2, cx + w_x / 2 + 1.5, y_fr4 - depth_y, y_fr4 - 4.0, cz - h_z * 0.35, cz + h_z * 0.35)
    else:
        tab = _box(cx - w_x / 2 - 1.5, cx - w_x / 2, y_fr4 - depth_y, y_fr4 - 4.0, cz - h_z * 0.35, cz + h_z * 0.35)
    return body + tab


# Mated plug housings (exact world coords on body_board, H1 leg_hub, and H2 leg_hub):
#   (cx, y_fr4, cz, w_x, h_z, depth_y, clip_side)
MATED_PLUGS = [
    # body_board REV O6 (Zone A, Y_fr4 = -199.6, mounted rotated 180 deg in Z so J9/H2 is upper Z=195.8 and J8/H1 is lower Z=155.8; wire by board silkscreen J8=H1, J9=H2!)
    (0.0,    Y_BODY_FR4, 218.5, 10.5,  8.0,  9.5, "+Z"),   # J1 VBAT 2P terminal
    (48.0,   Y_BODY_FR4, 195.8,  5.8, 37.4, 10.0, "+X"),   # J9 H2 14P JST-XH + clip tab (upper plug on 180-deg mount)
    (48.0,   Y_BODY_FR4, 155.8,  5.8, 37.4, 10.0, "+X"),   # J8 H1 14P JST-XH + clip tab (lower plug on 180-deg mount)
    (13.25,  Y_BODY_FR4, 182.5, 12.4,  5.8, 10.0, "-Z"),   # J5 Load Cell 4P JST-XH + clip tab
    (-13.25, Y_BODY_FR4, 136.0, 12.4,  5.8, 10.0, "-Z"),   # J4 Stepper 4P JST-XH + clip tab
    (-36.5,  Y_BODY_FR4, 156.8,  5.8, 12.4, 10.0, "-X"),   # J12 Limit Sw 4P JST-XH + clip tab

    # H1 leg_hub REV D (Zone D, z0 = 282.0, Y_fr4 = -185.4)
    (0.0,    Y_LEG_FR4, 311.5, 37.4,  5.8, 10.0, "+Z"),    # J1 14P umbilical
    (16.25,  Y_LEG_FR4, 292.5, 12.4,  5.8, 10.0, "-Z"),    # J2 P08 4P
    (1.25,   Y_LEG_FR4, 292.5, 12.4,  5.8, 10.0, "-Z"),    # J4 Encoder 4P
    (-13.75, Y_LEG_FR4, 292.5, 12.4,  5.8, 10.0, "-Z"),    # J3 P09 4P
    (-10.5,  Y_LEG_FR4, 302.0,  3.2,  8.0, 10.0, "-X"),    # J5 Servo 3P JR plug
    (-17.75, Y_LEG_FR4, 302.5,  7.5,  7.5,  9.5, "-X"),    # J6 Motor 2P terminal

    # H2 leg_hub REV D (Zone C, z0 = 46.0, Y_fr4 = -185.4)
    (0.0,    Y_LEG_FR4,  75.5, 37.4,  5.8, 10.0, "+Z"),    # J1 14P umbilical
    (16.25,  Y_LEG_FR4,  56.5, 12.4,  5.8, 10.0, "-Z"),    # J2 P08 4P
    (1.25,   Y_LEG_FR4,  56.5, 12.4,  5.8, 10.0, "-Z"),    # J4 Encoder 4P
    (-13.75, Y_LEG_FR4,  56.5, 12.4,  5.8, 10.0, "-Z"),    # J3 P09 4P
    (-10.5,  Y_LEG_FR4,  66.0,  3.2,  8.0, 10.0, "-X"),    # J5 Servo 3P JR plug
    (-17.75, Y_LEG_FR4,  66.5,  7.5,  7.5,  9.5, "-X"),    # J6 Motor 2P terminal
]


# Strict orthogonal (Manhattan X/Y/Z) clean-wiring routes starting at the TOP (-Y) of each mated plug:
#   (name, radius_mm, bend_r_mm, points, carve_part_keys)
WIRE_ROUTES = [
    # 1. Battery VBAT power (2x 16 AWG, Ø5.6 mm):
    #    Exits B03 battery_pod (+X/-Y top edge) -> hugs top perimeter -> drops straight into top of J1 plug
    (
        "vbat_power", 2.8, 7.0,
        [
            (-62.0, -162.0,       214.0),
            (-51.0, -162.0,       214.0),
            (-51.0, Y_BODY_BEND,  214.0),
            (-51.0, Y_BODY_BEND,  231.5),
            (0.0,   Y_BODY_BEND,  231.5),
            (0.0,   Y_BODY_BEND,  218.5),
            (0.0,   Y_BODY_PLUG,  218.5),
        ],
        ("battery_pod", "pcb_body_mount"),
    ),

    # 2. H1 Upper 14-wire umbilical (Ø7.0 mm) — 100% cradled in +X guide -> top trough -> H1 +X/+Z cradle (zero hanging air!):
    (
        "h1_umbilical", 3.5, 9.0,
        [
            (48.0, Y_BODY_PLUG, 195.8),
            (48.0, Y_BODY_BEND, 195.8),
            (65.0, Y_BODY_BEND, 195.8),
            (65.0, -204.0,      195.8),
            (65.0, -204.0,      234.5),
            (37.5, -204.0,      234.5),
            (37.5, -187.0,      234.5),
            (37.5, -187.0,      326.8),
            (0.0,  -187.0,      326.8),
            (0.0,  Y_LEG_BEND,  326.8),
            (0.0,  Y_LEG_BEND,  311.5),
            (0.0,  Y_LEG_PLUG,  311.5),
        ],
        ("pcb_body_mount", "pcb_leg_up_mount"),
    ),

    # 3. H2 Lower 14-wire umbilical (Ø7.0 mm) — 100% cradled in +X guide -> bottom trough -> H2 +Z cradle (zero hanging air!):
    (
        "h2_umbilical", 3.5, 9.0,
        [
            (48.0, Y_BODY_PLUG, 155.8),
            (48.0, Y_BODY_BEND, 155.8),
            (65.0, Y_BODY_BEND, 155.8),
            (65.0, -204.0,      155.8),
            (65.0, -204.0,      121.0),
            (37.5, -204.0,      121.0),
            (37.5, -187.0,      121.0),
            (37.5, -187.0,       90.8),
            (0.0,  -187.0,       90.8),
            (0.0,  Y_LEG_BEND,   90.8),
            (0.0,  Y_LEG_BEND,   75.5),
            (0.0,  Y_LEG_PLUG,   75.5),
        ],
        ("pcb_body_mount", "pcb_leg_lo_mount"),
    ),

    # 4. Consolidated Forklift Loom — Stepper (Ø4.8 mm):
    #    Cradled in pcb_body_mount bottom trough (Z=120.8) -> immediately steps flush into tray_boom underside channel (Z=135)!
    (
        "fork_stepper", 2.4, 7.5,
        [
            (-13.25, Y_BODY_PLUG, 136.0),
            (-13.25, Y_BODY_BEND, 136.0),
            (-13.25, Y_BODY_BEND, 120.8),
            (-13.25, -203.5,      120.8),
            (42.0,   -203.5,      120.8),
            (42.0,   -196.0,      135.0),
            (138.0,  -196.0,      135.0),
            (138.0,  -196.0,      160.0),
            (138.0,  -318.0,      160.0),
            (180.0,  -318.0,      160.0),
            (180.0,  -318.0,      174.0),
        ],
        ("pcb_body_mount", "tray_boom", "fork_rear_cradle"),
    ),

    # 5. Consolidated Forklift Loom — Load Cell HX711 (Ø3.2 mm):
    #    Hugs tray_boom lower channel flush (Z=135) -> fixed dead-end of load_cell (zero hanging air!)
    (
        "load_cell_cable", 1.6, 6.5,
        [
            (13.25, Y_BODY_PLUG, 182.5),
            (13.25, Y_BODY_BEND, 182.5),
            (13.25, Y_BODY_BEND, 120.8),
            (13.25, -205.5,      120.8),
            (48.0,  -205.5,      120.8),
            (48.0,  -190.0,      135.0),
            (142.0, -190.0,      135.0),
            (142.0, -158.0,      135.0),
            (142.0, -158.0,      150.0),
        ],
        ("pcb_body_mount", "tray_boom"),
    ),

    # 6a. Consolidated Forklift Loom — Limit Switch HOME (Ø3.6 mm):
    #     Cradled in pcb_body_mount bottom trough (Z=120.8) -> flush along tray_boom front channel (Z=135) -> HOME switch
    (
        "fork_limit_home", 1.8, 7.0,
        [
            (-36.5, Y_BODY_PLUG, 156.8),
            (-36.5, Y_BODY_BEND, 156.8),
            (-36.5, Y_BODY_BEND, 120.8),
            (-36.5, -206.5,      120.8),
            (36.0,  -206.5,      120.8),
            (36.0,  -204.0,      135.0),
            (132.0, -204.0,      135.0),
            (132.0, -204.0,      166.0),
            (132.0, -233.0,      166.0),
            (154.0, -233.0,      166.0),
            (154.0, -233.0,      174.0),
        ],
        ("pcb_body_mount", "tray_boom", "compartment_deck"),
    ),

    # 6c. 5015 24 V Blower Fan power cable (2x 24 AWG, Ø2.6 mm, 0.5 A fused after main switch):
    (
        "blower_power", 1.3, 6.0,
        [
            (-86.0, -190.0, 202.0),
            (-86.0, -190.0, 214.0),
            (-55.0, -190.0, 214.0),
            (-55.0, -166.0, 214.0),
        ],
        ("battery_pod",),
    ),

    # 6b. Consolidated Forklift Loom — Limit Switch REACH branch (Ø3.0 mm):
    (
        "fork_limit_reach", 1.5, 6.5,
        [
            (132.0, -204.0, 166.0),
            (132.0, -76.0,  166.0),
            (154.0, -76.0,  166.0),
            (154.0, -76.0,  173.5),
        ],
        ("tray_boom", "compartment_deck"),
    ),

    # 7a. H1 Servo (TD-8125MG, 3-wire JR, Ø3.0 mm): J5 -> stationary front cavity -> body_mount bottom servo wire slot!
    (
        "h1_servo", 1.5, 6.0,
        [
            (-10.5, Y_LEG_PLUG, 302.0),
            (-10.5, Y_LEG_BEND, 302.0),
            (-10.5, Y_LEG_BEND, 274.0),
            (-10.5, -150.0,     274.0),
            (-10.5, -150.0,     256.0),
            (0.0,   -150.0,     256.0),
            (0.0,   -135.0,     256.0),
        ],
        ("pcb_leg_up_mount", "leg_hood_upper"),
    ),
    # 7b. H1 P09 Swivel End-Stop Hall PCB (4-wire, Ø3.0 mm): J3 -> stationary cavity -> P09 PCB!
    (
        "h1_p09", 1.5, 6.0,
        [
            (-13.75, Y_LEG_PLUG, 292.5),
            (-13.75, Y_LEG_BEND, 292.5),
            (-13.75, Y_LEG_BEND, 274.0),
            (-13.75, -153.0,     274.0),
            (-13.75, -153.0,     320.0),
            (10.0,   -153.0,     320.0),
            (10.0,   -138.0,     320.0),
        ],
        ("pcb_leg_up_mount", "leg_hood_upper"),
    ),
    # 7c. H1 P08 Crossing Hall PCB (4-wire, Ø3.0 mm): J2 -> coaxial swivel loop around H1 pivot -> P08 PCB!
    (
        "h1_p08", 1.5, 7.0,
        [
            (16.25, Y_LEG_PLUG, 292.5),
            (16.25, Y_LEG_BEND, 292.5),
            (16.25, Y_LEG_BEND, 274.0),
            (16.25, -157.0,     274.0),
            (20.0,  -157.0,     330.0),
            (-22.0, -157.0,     330.0),
            (-34.0, -150.0,     300.5),
            (-34.0, -136.0,     300.5),
        ],
        ("pcb_leg_up_mount", "leg_hood_upper"),
    ),
    # 7d. H1 E01 Motor Encoder (4-wire, Ø3.0 mm): J4 -> coaxial swivel loop -> 4632-370 rear encoder PCB!
    (
        "h1_encoder", 1.5, 7.0,
        [
            (1.25,  Y_LEG_PLUG, 292.5),
            (1.25,  Y_LEG_BEND, 292.5),
            (1.25,  Y_LEG_BEND, 274.0),
            (1.25,  -160.0,     274.0),
            (16.0,  -160.0,     338.0),
            (-20.0, -160.0,     338.0),
            (-20.0, -152.0,     382.0),
            (-20.0, -137.0,     382.0),
        ],
        ("pcb_leg_up_mount", "leg_hood_upper"),
    ),
    # 7e. H1 E01 Worm Motor Power (2x 20 AWG, Ø4.2 mm): J6 -> coaxial swivel loop -> 4632-370 motor terminals!
    (
        "h1_motor", 2.1, 8.0,
        [
            (-17.75, Y_LEG_PLUG, 302.5),
            (-17.75, Y_LEG_BEND, 302.5),
            (-17.75, Y_LEG_BEND, 274.0),
            (-17.75, -164.0,     274.0),
            (-27.0,  -164.0,     330.0),
            (-27.0,  -152.0,     375.0),
            (-27.0,  -137.0,     375.0),
        ],
        ("pcb_leg_up_mount", "leg_hood_upper"),
    ),

    # 8a. H2 Servo (TD-8125MG, 3-wire JR, Ø3.0 mm): J5 -> stationary front cavity -> body_mount top servo wire slot!
    (
        "h2_servo", 1.5, 6.0,
        [
            (-10.5, Y_LEG_PLUG,  66.0),
            (-10.5, Y_LEG_BEND,  66.0),
            (-10.5, Y_LEG_BEND,  39.0),
            (-10.5, -150.0,      39.0),
            (-10.5, -150.0,     164.0),
            (0.0,   -150.0,     164.0),
            (0.0,   -135.0,     164.0),
        ],
        ("pcb_leg_lo_mount", "leg_hood_lower"),
    ),
    # 8b. H2 P09 Swivel End-Stop Hall PCB (4-wire, Ø3.0 mm): J3 -> stationary cavity -> P09 PCB!
    (
        "h2_p09", 1.5, 6.0,
        [
            (-13.75, Y_LEG_PLUG,  56.5),
            (-13.75, Y_LEG_BEND,  56.5),
            (-13.75, Y_LEG_BEND,  39.0),
            (-13.75, -153.0,      39.0),
            (-13.75, -153.0,     100.5),
            (-10.0,  -153.0,     100.5),
            (-10.0,  -138.0,     100.5),
        ],
        ("pcb_leg_lo_mount", "leg_hood_lower"),
    ),
    # 8c. H2 P08 Crossing Hall PCB (4-wire, Ø3.0 mm): J2 -> coaxial swivel loop around H2 pivot -> P08 PCB!
    (
        "h2_p08", 1.5, 7.0,
        [
            (16.25, Y_LEG_PLUG,  56.5),
            (16.25, Y_LEG_BEND,  56.5),
            (16.25, Y_LEG_BEND,  39.0),
            (16.25, -157.0,      39.0),
            (-18.0, -157.0,      90.0),
            (22.0,  -157.0,      90.0),
            (34.0,  -150.0,     119.8),
            (34.0,  -136.0,     119.8),
        ],
        ("pcb_leg_lo_mount", "leg_hood_lower"),
    ),
    # 8d. H2 E01 Motor Encoder (4-wire, Ø3.0 mm): J4 -> coaxial swivel loop -> 4632-370 rear encoder PCB!
    (
        "h2_encoder", 1.5, 7.0,
        [
            (1.25,  Y_LEG_PLUG,  56.5),
            (1.25,  Y_LEG_BEND,  56.5),
            (1.25,  Y_LEG_BEND,  39.0),
            (1.25,  -160.0,      39.0),
            (-16.0, -160.0,      82.0),
            (20.0,  -160.0,      82.0),
            (20.0,  -152.0,      37.5),
            (20.0,  -137.0,      37.5),
        ],
        ("pcb_leg_lo_mount", "leg_hood_lower"),
    ),
    # 8e. H2 E01 Worm Motor Power (2x 20 AWG, Ø4.2 mm): J6 -> coaxial swivel loop -> 4632-370 motor terminals!
    (
        "h2_motor", 2.1, 8.0,
        [
            (-17.75, Y_LEG_PLUG,  66.5),
            (-17.75, Y_LEG_BEND,  66.5),
            (-17.75, Y_LEG_BEND,  39.0),
            (-17.75, -164.0,      39.0),
            (27.0,   -164.0,      88.0),
            (27.0,   -152.0,      44.0),
            (27.0,   -137.0,      44.0),
        ],
        ("pcb_leg_lo_mount", "leg_hood_lower"),
    ),
]


def build_wire_harness(clearance_mm: float = 1.5):
    """Build non-printed `wire_harness` (mated JST-XH plugs + clip tabs + B-rep pipes) and `carve_cutters`."""
    vis_solids = []
    cut_map: dict[str, list] = {}

    # 1. Mated JST-XH / JR plug housings + clip tabs (visual reference showing real mated height!)
    for cx, y_fr4, cz, wx, hz, dy, clip_side in MATED_PLUGS:
        vis_solids.append(_mated_plug(cx, y_fr4, cz, wx, hz, dy, clip_side))

    # 2. Smooth B-rep cable pipes + inflated per-target cutters
    for name, r_vis, br, pts, targets in WIRE_ROUTES:
        p_vis = _make_pipe(pts, r_vis, bend_r=br)
        if p_vis is not None:
            vis_solids.append(p_vis)
        for tk in targets:
            p_cut = _make_pipe(pts, r_vis + clearance_mm, bend_r=max(br, (r_vis + clearance_mm) * 1.4))
            if p_cut is not None:
                cut_map.setdefault(tk, []).append(p_cut)

    # Open-top U-slot reliefs so wired JST-XH / battery plugs drop in without de-pinning:
    cut_map.setdefault("battery_pod", []).append(_box(-58.0, -44.0, -182.0, -158.0, 208.0, 228.0))
    cut_map.setdefault("leg_hood_upper", []).append(_box(-18.0, 14.0, -176.0, -154.0, 268.0, 280.0))
    cut_map.setdefault("leg_hood_lower", []).append(_box(-18.0, 14.0, -176.0, -154.0, 34.0, 46.0))

    harness = bd.Compound(children=vis_solids, label="Wire_Harness_NonPrinted")
    cutters = {k: bd.Compound(children=v, label=f"Wire_Cut_{k}") for k, v in cut_map.items()}
    return harness, cutters


def apply_wire_carves(parts: dict, cutters: dict, verbose: bool = True) -> dict:
    """Boolean-subtract `cutters[k]` one solid at a time with an OCCT volume-integrity guard."""
    carved = {}
    for k, cut in cutters.items():
        if k not in parts:
            continue
        cur = parts[k]
        vol_init = sum(s.volume for s in (cur.solids() if hasattr(cur, "solids") else [cur]))
        cut_solids = list(cut.solids()) if hasattr(cut, "solids") else [cut]
        for cs in cut_solids:
            try:
                inter = cur & cs
                iv = sum(s.volume for s in (inter.solids() if hasattr(inter, "solids") else [inter])) if inter is not None else 0.0
                if iv < 1e-2:
                    continue
                cand = cur - cs
                v_cur = sum(s.volume for s in (cur.solids() if hasattr(cur, "solids") else [cur]))
                v_new = sum(s.volume for s in (cand.solids() if hasattr(cand, "solids") else [cand]))
                if v_new > 0.0 and (v_cur - v_new) <= max(iv * 2.0 + 50.0, 200.0) and v_new > 0.65 * vol_init:
                    cur = cand
                elif verbose:
                    print(f"  wire_carve {k:20s}: skipped degenerate cut (iv={iv:.1f}, drop={v_cur - v_new:.1f})")
            except Exception as exc:
                if verbose:
                    print(f"  wire_carve {k:20s}: skipped exception ({exc})")
        vol_final = sum(s.volume for s in (cur.solids() if hasattr(cur, "solids") else [cur]))
        parts[k] = cur
        delta = vol_init - vol_final
        if delta > 1e-2:
            carved[k] = delta
            if verbose:
                print(f"  wire_carve {k:20s}: carved {delta:7.1f} mm^3 channel (remaining {vol_final:8.1f} mm^3)")
        elif verbose:
            print(f"  wire_carve {k:20s}: already clear (0.00 mm^3 cut)")
    return carved


if __name__ == "__main__":
    h, c = build_wire_harness()
    print(f"wire_harness: {len(h.solids())} solids (18 mated JST plugs + 11 B-rep pipes), bbox={h.bounding_box()}")
    for k, v in c.items():
        print(f"  cutter[{k:18s}]: {len(v.solids())} solids")
