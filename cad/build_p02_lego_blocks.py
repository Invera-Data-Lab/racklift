"""P02 (Motor Cap) LEGO-style 3-piece glue-assembly breakdown.

Splits `models/components/t_slot_option1/opt1_motor_cap.step` (49.3 x 33.1 x 86.4 mm)
into 3 low-height, interlocking, glue-together sub-parts in:
    models/components/t_slot_option1/lego_blocks/

Design goals:
  - Keep the original monolithic `opt1_motor_cap.stl/.step` completely untouched.
  - Reduce max print height from 86.4 mm down to 22.4 .. 34.0 mm.
  - Keep all compliant PETG snap-clips printed in the XY plane (maximum flex strength)
    and orient every block flat on Z = 0 with virtually zero supports.
  - Designed for strong glue assembly (no extra bolts/nuts):
      * Joint 1 (L1 <-> L2 at Z = 14.0): stepped shiplap lip along the back wall +
        integral vertical tenon in the +X ear (0.20 mm glue clearance).
      * Joint 2 (L2 <-> L3 at Z = 44.0): 2x deep vertical sockets in the thick back corners
        locked by 2x flat-printed LEGO joiner keys included on P02-L3's plate.
"""

from __future__ import annotations

import json
import os
import build123d as bd

HERE = os.path.dirname(os.path.abspath(__file__))
POD_DIR = os.path.abspath(os.path.join(HERE, "..", "models", "components", "t_slot_option1"))
SRC_STEP = os.path.join(POD_DIR, "opt1_motor_cap.step")
OUT_DIR = os.path.join(POD_DIR, "lego_blocks")

GLUE_CLR = 0.20   # per-side glue & print clearance on interlocking plugs/sockets (mm)


def _box(x0: float, x1: float, y0: float, y1: float, z0: float, z1: float) -> bd.Part:
    return bd.Box(x1 - x0, y1 - y0, z1 - z0, align=(bd.Align.MIN,) * 3).moved(bd.Location((x0, y0, z0)))


def _chamfered_tenon(
    x0: float, x1: float, y0: float, y1: float, z0: float, z1: float,
    tip_faces: tuple[str, ...] = ("+Z",), ch: float = 0.5,
) -> bd.Part:
    b = _box(x0, x1, y0, y1, z0, z1)
    preds = {
        "-Z": lambda f: f.normal_at().Z < -0.9,
        "+Z": lambda f: f.normal_at().Z > 0.9,
    }
    for tf in tip_faces:
        edges = [e for f in b.faces() if preds[tf](f) for e in f.edges()]
        try:
            b = bd.chamfer(edges, length=ch)
        except Exception:
            pass
    return b


def _place_on_bed(part: bd.Part, rot_x: float = 0.0) -> bd.Part:
    q = part.rotate(bd.Axis.X, rot_x) if rot_x else part
    bb = q.bounding_box()
    cx = 0.5 * (bb.min.X + bb.max.X)
    cy = 0.5 * (bb.min.Y + bb.max.Y)
    return q.moved(bd.Location((-cx, -cy, -bb.min.Z)))


def build_p02_lego_blocks() -> list[dict]:
    p02 = bd.import_step(SRC_STEP)

    # --- 1. Partition P02 into 3 clean horizontal tiers (in P02 CAD coordinates) ---
    # L1: Lower gearbox cap base (Z = -8.375 .. 14.0, cleanly below +X snap-clip at Z=14.3)
    # L2: Mid gearbox cap + both compliant snap-clips + gearbox top lid (Z = 14.0 .. 44.0)
    # L3: Upper motor-can back clamp + upper +X snap-clip + top bolt flanges (Z = 44.0 .. 78.0)
    l1 = p02 & _box(20.0, 90.0, 0.0, 50.0, -20.0, 14.0)
    l2 = p02 & _box(20.0, 90.0, 0.0, 50.0, 14.0, 44.0)
    l3 = p02 & _box(20.0, 90.0, 0.0, 50.0, 44.0, 90.0)

    # --- 2. Interlocking LEGO-style glue joints (0.20 mm per-side clearance) ---

    # Joint 1 (L1 <-> L2 at Z = 14.0):
    #   1A: Stepped shiplap lip along the inner half of the back wall (X=37.0..70.0, Y=37.10..38.25, Z=14.0..16.8)
    lap_lip = _chamfered_tenon(37.0, 70.0, 37.10, 38.25, 13.8, 16.8, ("+Z",), ch=0.4)
    lap_rabbet = _box(37.0 - GLUE_CLR, 70.0 + GLUE_CLR, 37.0, 38.25 + GLUE_CLR, 13.9, 16.8 + GLUE_CLR)
    #   1B: Integral vertical tenon inside the +X ear (X=72.5..77.0, Y=13.8..15.2, Z=14.0..17.5)
    ear_tenon = _chamfered_tenon(72.5, 77.0, 13.8, 15.2, 13.8, 17.5, ("+Z",), ch=0.4)
    ear_sock = _box(72.5 - GLUE_CLR, 77.0 + GLUE_CLR, 13.8 - GLUE_CLR, 15.2 + GLUE_CLR, 13.9, 17.5 + GLUE_CLR)

    l1 = l1 + lap_lip + ear_tenon
    l2 = l2 - lap_rabbet - ear_sock

    # Joint 2 (L2 <-> L3 at Z = 44.0, both sit flat on Z = 44.0 on the bed):
    #   2x matching vertical sockets in the thick back corners (Z = 40.5 .. 48.0)
    #   + 2x flat-printed LEGO joiner keys right beside P02-L3!
    #   Key 2A (-X back corner): X=38.5..44.0, Y=34.5..37.7 (5.5 x 3.2 x 7.1 mm)
    #   Key 2B (+X back corner): X=61.0..66.5, Y=34.5..37.7 (5.5 x 3.2 x 7.1 mm)
    k2a_sock = _box(38.5 - GLUE_CLR, 44.0 + GLUE_CLR, 34.5 - GLUE_CLR, 37.7 + GLUE_CLR, 40.3, 47.9)
    k2b_sock = _box(61.0 - GLUE_CLR, 66.5 + GLUE_CLR, 34.5 - GLUE_CLR, 37.7 + GLUE_CLR, 40.3, 47.9)
    l2 = l2 - k2a_sock - k2b_sock
    l3 = l3 - k2a_sock - k2b_sock

    key_2a = _chamfered_tenon(38.5, 44.0, 34.5, 37.7, 40.6, 47.6, ("-Z", "+Z"), ch=0.45)
    key_2b = _chamfered_tenon(61.0, 66.5, 34.5, 37.7, 40.6, 47.6, ("-Z", "+Z"), ch=0.45)

    # --- 3. Verify assembled fit (0 collisions) ---
    asm_map = {"L1": l1, "L2": l2, "L3": l3, "K2A": key_2a, "K2B": key_2b}
    for a, b in [("L1", "L2"), ("L2", "L3"), ("L1", "L3"), ("K2A", "L2"), ("K2A", "L3"), ("K2B", "L2"), ("K2B", "L3")]:
        inter = asm_map[a] & asm_map[b]
        ov = 0.0 if inter is None else inter.volume
        if ov > 0.5:
            raise RuntimeError(f"Collision between {a} and {b}: {ov:.2f} mm^3")

    # --- 4. Orient each block into its optimal flat-on-bed print pose (Z = 0) ---
    # L1: Upright (Z = -8.375 flat bottom on bed) -> H = 25.9 mm (incl. ear tenon), 0 supports
    p_l1 = _place_on_bed(l1, rot_x=0.0)

    # L2: Upside-down (Z = 44.0 flat gearbox lid on bed) -> H = 30.0 mm, snap-clips print in XY plane!
    p_l2 = _place_on_bed(l2, rot_x=180.0)

    # L3: Upright (Z = 44.0 flat base on bed) -> H = 34.0 mm + 2 flat-printed joiner keys beside it
    p_l3 = _place_on_bed(l3, rot_x=0.0)
    bb_l3 = p_l3.bounding_box()
    k2a_bed = _place_on_bed(key_2a.rotate(bd.Axis.Y, 90.0)).moved(bd.Location((-7.0, bb_l3.min.Y - 7.5, 0.0)))
    k2b_bed = _place_on_bed(key_2b.rotate(bd.Axis.Y, 90.0)).moved(bd.Location((7.0, bb_l3.min.Y - 7.5, 0.0)))
    p_l3_plate = bd.Compound(children=[p_l3, k2a_bed, k2b_bed])

    # --- 5. Export STLs + STEPs and merge into lego_blocks/manifest.json ---
    os.makedirs(OUT_DIR, exist_ok=True)
    specs = [
        (
            "P02-L1",
            "opt1_motor_cap_L1_lower_base",
            "P02 Block 1/3: Lower Gearbox Cap Base",
            p_l1,
            "#1B4A99",
            "Print upright (flat bottom on bed, 26 mm tall, 0 supports). Has a back-wall shiplap lip + +X ear plug that lock straight into P02-L2.",
        ),
        (
            "P02-L2",
            "opt1_motor_cap_L2_mid_clips",
            "P02 Block 2/3: Mid Cap & Dual Snap-Clips",
            p_l2,
            "#2563EB",
            "Print upside-down on the flat gearbox lid (30 mm tall, snap-clips print in XY for max flex strength). Glue onto P02-L1's lip & ear plug.",
        ),
        (
            "P02-L3",
            "opt1_motor_cap_L3_upper_clamp",
            "P02 Block 3/3: Upper Motor-Can Clamp + 2 Joiner Keys",
            p_l3_plate,
            "#1D4ED8",
            "Print upright on Z=44 cut face (34 mm tall). Includes 2 flat-printed LEGO joiner keys: glue keys into the 2 back-corner sockets joining P02-L2 and P02-L3.",
        ),
    ]

    new_entries = []
    for bid, stem, name, shape, color, notes in specs:
        stl_path = os.path.join(OUT_DIR, f"{stem}.stl")
        step_path = os.path.join(OUT_DIR, f"{stem}.step")
        bd.export_stl(shape, stl_path, tolerance=0.05, angular_tolerance=0.1)
        bd.export_step(shape, step_path)
        bb = shape.bounding_box()
        info = {
            "id": bid,
            "mark": bid,
            "parent_id": "P02",
            "name": name,
            "color": color,
            "rel_path": f"models/components/t_slot_option1/lego_blocks/{stem}.stl",
            "bbox_mm": [round(bb.size.X, 1), round(bb.size.Y, 1), round(bb.size.Z, 1)],
            "notes": notes,
        }
        new_entries.append(info)
        print(f"  {bid} ({stem}.stl): {info['bbox_mm'][0]:.1f} x {info['bbox_mm'][1]:.1f} x {info['bbox_mm'][2]:.1f} mm  vol={shape.volume:.0f} mm^3")

    asm = bd.Compound(children=[l1, l2, l3, key_2a, key_2b], label="P02_Lego_Blocks_Assembly")
    bd.export_step(asm, os.path.join(OUT_DIR, "P02_lego_assembly_ref.step"))

    # Merge into shared manifest.json (preserve P01-* and any other parts)
    man_path = os.path.join(OUT_DIR, "manifest.json")
    existing = []
    if os.path.isfile(man_path):
        with open(man_path, encoding="utf-8") as mf:
            existing = [e for e in json.load(mf) if not e.get("id", "").startswith("P02-")]
    merged = existing + new_entries
    with open(man_path, "w", encoding="utf-8") as mf:
        json.dump(merged, mf, indent=2)
    print(f"Merged {len(new_entries)} P02 LEGO blocks into {man_path} (total entries: {len(merged)})")
    return new_entries


if __name__ == "__main__":
    build_p02_lego_blocks()
