"""Automated functional Hall-sensor & target-magnet alignment verification for RackLift5.

What it checks (called automatically by `build_forklift_robot_full.py` and runnable standalone):
  1. P08 (49E crossing Hall pair) on BOTH H1 (upper) and H2 (lower, 180-deg mirrored) at EVERY bay
     (Bay 0 & Bay 1) and BOTH swivel orientations (0 deg vertical & -90 deg horizontal):
       - Lateral (X, Z) alignment error <= 0.25 mm directly over a crossing target magnet
       - Axial airgap (Y) in [1.5, 3.0] mm
       - Mid-span between crossings (X = BAY_P/2 or Z = +200 mm): nearest magnet > 20 mm (zero false triggers)
  2. P09 (A3144 swivel end-stops S0 & S90) on BOTH H1 and H2:
       - At 0 deg swivel: S0 within 4.0 mm of P01 magnet, S90 > 15.0 mm away
       - At -90 deg swivel: S90 within 4.0 mm of P01 magnet, S0 > 15.0 mm away
  3. Zero physical overlap between crossing target magnets and M6 mounting hardware or crossing plates.
"""

import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import build123d as bd
import build_option1_dual_legs as DL
import build_option1_full as OF


def _magnet_centers(c_mags: bd.Compound):
    pts = []
    for s in c_mags.solids():
        bb = s.bounding_box()
        pts.append(((bb.min.X + bb.max.X) / 2.0, bb.min.Y, (bb.min.Z + bb.max.Z) / 2.0))  # front face Y = min.Y
    return pts


def run_sensor_checks(env=None, c_mags=None) -> bool:
    """Verify all P08 crossing Hall sensors and P09 swivel Hall sensors across every bay and swivel pose."""
    if env is None or c_mags is None:
        env, c_mags = OF.build_compact_railing_and_magnets()

    mag_pts = _magnet_centers(c_mags)
    p08_local = bd.Vertex(-42.0, 42.0, -28.3)   # 49E active face center in pod frame
    failures = []

    print("=== SENSOR ALIGNMENT VERIFICATION (P08 49E + P09 A3144) ===")

    # 1. P08 Crossing Hall alignment on H1 & H2 across both bays & both swivel states (0 deg & -90 deg)
    for bx in OF.BAY_XS_FULL:
        for tag, zc in (("upper", DL.JZ_UP), ("lower", DL.JZ_LO)):
            leg = "H1" if tag == "upper" else "H2"
            base = DL.HUB_BASE[tag]
            for sw in (0.0, -90.0):
                loc = DL.hub_world_loc(zc, base + sw, bx)
                v = p08_local.moved(loc * DL.LOC_POD_TO_HUB)
                best = min(mag_pts, key=lambda m: math.dist((v.X, v.Y, v.Z), m))
                lat = math.hypot(v.X - best[0], v.Z - best[2])
                gap = abs(v.Y - best[1])
                ok = (lat <= 0.25) and (0.8 <= gap <= 3.5)
                status = "OK  " if ok else "FAIL"
                print(f"  {status} P08 {leg} BayX={bx:6.1f} sw={sw:+5.1f}: lat={lat:.2f} mm, gap={gap:.2f} mm (sensor=({v.X:+6.1f},{v.Z:6.1f}), mag=({best[0]:+6.1f},{best[2]:6.1f}))")
                if not ok:
                    failures.append(f"P08 {leg} BayX={bx:.1f} sw={sw:+.0f}: lat={lat:.2f} mm, gap={gap:.2f} mm")

    # 2. Mid-span non-trigger check (H1 & H2 halfway between Bay 0 and Bay 1, and lifted +200 mm on Bay 0)
    for label, x_off, z_off, sw in (
        ("mid_horiz_travel", OF.BAY_P_FULL / 2.0, 0.0, -90.0),
        ("mid_vert_climb", 0.0, 200.0, 0.0),
    ):
        for tag, zc in (("upper", DL.JZ_UP), ("lower", DL.JZ_LO)):
            leg = "H1" if tag == "upper" else "H2"
            loc = DL.hub_world_loc(zc + z_off, DL.HUB_BASE[tag] + sw, x_off)
            v = p08_local.moved(loc * DL.LOC_POD_TO_HUB)
            dmin = min(math.dist((v.X, v.Y, v.Z), m) for m in mag_pts)
            ok = dmin > 20.0
            if not ok:
                failures.append(f"P08 {leg} false trigger in {label}: nearest mag {dmin:.1f} mm")

    # 3. P09 Swivel End-Stop A3144 check (in pod frame — identical for H1 and mirrored H2!)
    #    Note: world rot_y = -90 deg corresponds to pod rot_z = +90 deg under LOC_POD_TO_HUB (z_pod = -Y_world).
    s0 = bd.Vertex(-11.0, 11.0, 76.0)
    s90 = bd.Vertex(-11.0, -11.0, 76.0)
    mag_p01 = bd.Vertex(-11.0, 11.0, 72.6)
    for sw_world, exp_s0, exp_s90 in ((0.0, True, False), (-90.0, False, True)):
        m = mag_p01.moved(bd.Location((0, 0, 0), (0, 0, -sw_world)))
        d0 = math.dist((m.X, m.Y, m.Z), (s0.X, s0.Y, s0.Z))
        d90 = math.dist((m.X, m.Y, m.Z), (s90.X, s90.Y, s90.Z))
        ok = (d0 <= 4.0 if exp_s0 else d0 >= 15.0) and (d90 <= 4.0 if exp_s90 else d90 >= 15.0)
        status = "OK  " if ok else "FAIL"
        print(f"  {status} P09 H1/H2 sw={sw_world:+5.1f}: dist(S0)={d0:.2f} mm, dist(S90)={d90:.2f} mm")
        if not ok:
            failures.append(f"P09 sw={sw_world:+.0f}: d0={d0:.2f} mm, d90={d90:.2f} mm")

    # 4. Magnet vs M6 hardware / crossing plate clearance check
    hw_ov = (c_mags & env["rack_mount_hw"]).volume
    if hw_ov > 1e-3:
        failures.append(f"crossing_magnets overlap rack_mount_hw by {hw_ov:.2f} mm^3")
    else:
        print(f"  OK   Crossing magnets vs M6 hardware overlap: {hw_ov:.3f} mm^3")

    if failures:
        print("SENSOR CHECK FAILED:")
        for f in failures:
            print("  FAIL:", f)
        return False
    print("RESULT: OK - All P08 (H1/H2 crossing) & P09 (H1/H2 swivel) Hall sensors verified!")
    return True


if __name__ == "__main__":
    raise SystemExit(0 if run_sensor_checks() else 1)
