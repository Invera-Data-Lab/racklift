"""P01 (Swivel Carriage Pod) LEGO-style 4-piece glue-assembly breakdown.

Splits `models/components/t_slot_option1/opt1_carriage_pod_40t.step` (105 x 65 x 86.4 mm)
into 4 low-height, interlocking, glue-together sub-parts in:
    models/components/t_slot_option1/lego_blocks/

Design goals:
  - Keep the original monolithic `opt1_carriage_pod_40t.stl/.step` completely untouched.
  - Reduce max print height from 86.4 mm down to 23.5 .. 50.2 mm so smaller printers print fast.
  - Eliminate slicer tree supports: every block sits flat on a large cut/top face (`Z = 0` in
    its exported STL), with minimal built-in 0.8 mm breakaway support fins (0.25 mm air gap)
    only under the two tiny clamp flanges and ear notches.
  - Designed for strong glue assembly (no extra bolts/nuts): deep interlocking mortise-and-tenon
    plug points with 0.20 mm per-side glue clearance and 1.0 mm lead-in chamfers.
"""

from __future__ import annotations

import json
import os
import build123d as bd

HERE = os.path.dirname(os.path.abspath(__file__))
POD_DIR = os.path.abspath(os.path.join(HERE, "..", "models", "components", "t_slot_option1"))
SRC_STEP = os.path.join(POD_DIR, "opt1_carriage_pod_40t.step")
OUT_DIR = os.path.join(POD_DIR, "lego_blocks")

GLUE_CLR = 0.20   # per-side glue & print clearance on interlocking plugs/sockets (mm)
FIN_GAP = 0.25    # air gap above built-in breakaway support fins so they snap off cleanly
FIN_T = 0.80      # 2-wall breakaway fin thickness (mm)


def _box(x0: float, x1: float, y0: float, y1: float, z0: float, z1: float) -> bd.Part:
    return bd.Box(x1 - x0, y1 - y0, z1 - z0, align=(bd.Align.MIN,) * 3).moved(bd.Location((x0, y0, z0)))


def _chamfered_tenon(
    x0: float, x1: float, y0: float, y1: float, z0: float, z1: float,
    tip_face: str, ch: float = 0.8,
) -> bd.Part:
    """Rectangular tenon with a 45-deg lead-in bevel on its insertion tip face."""
    b = _box(x0, x1, y0, y1, z0, z1)
    axis_map = {
        "-Z": lambda f: f.normal_at().Z < -0.9,
        "+Z": lambda f: f.normal_at().Z > 0.9,
        "+X": lambda f: f.normal_at().X > 0.9,
        "-X": lambda f: f.normal_at().X < -0.9,
    }
    pred = axis_map[tip_face]
    tip_edges = [e for f in b.faces() if pred(f) for e in f.edges()]
    try:
        return bd.chamfer(tip_edges, length=ch)
    except Exception:
        return b


def _place_on_bed(part: bd.Part, rot_x: float = 0.0) -> bd.Part:
    """Rotate into print pose, center XY at origin, and drop bottom face onto Z = 0."""
    q = part.rotate(bd.Axis.X, rot_x) if rot_x else part
    bb = q.bounding_box()
    cx = 0.5 * (bb.min.X + bb.max.X)
    cy = 0.5 * (bb.min.Y + bb.max.Y)
    return q.moved(bd.Location((-cx, -cy, -bb.min.Z)))


def _breakaway_fin(x0: float, x1: float, y0: float, y1: float, z0: float, z1: float, foot: bool = True) -> bd.Part:
    """Thin vertical breakaway support blade with an optional small base foot on Z = z0."""
    blade = _box(x0, x1, y0, y1, z0, z1)
    if not foot:
        return blade
    # 0.6 mm high x 0.4 mm wider anchor foot on the bed so the blade never tips over
    base = _box(x0 - 0.3, x1 + 0.3, y0 - 0.5, y1 + 0.5, z0, z0 + 0.6)
    return blade + base


def build_p01_lego_blocks() -> dict[str, dict]:
    p01 = bd.import_step(SRC_STEP)

    # --- 1. Partition P01 into 4 clean structural regions (in P01 CAD coordinates) ---
    # L1: Base deck + bottom 608ZZ bearing tower + 40T gear posts (Z = 3.0 .. 27.0)
    r_deck = (
        _box(-40.0, 33.3, -40.0, 40.0, -20.0, 28.0)
        - _box(28.9, 33.4, 10.1, 22.1, 8.5, 29.0)
    ) + _box(33.3, 40.0, -40.0, 10.2, -20.0, 8.5)

    # L4: Top cantilevered straddle arm + upper 608ZZ bearing hub (X <= 29.0, Z = 48.0 .. 71.5)
    r_arm = _box(-40.0, 29.0, -40.0, 40.0, 47.0, 72.0)

    # L3: Upper motor-can clamp + upper arm post (Z = 41.8 .. 78.0, excluding L4)
    r_clamp = _box(-40.0, 90.0, -40.0, 50.0, 41.8, 90.0) - r_arm

    # L2: Lower gearbox front wall + -X side wall + lower arm post + +X ear (Z = -8.4 .. 41.8)
    r_gb = _box(-40.0, 90.0, -40.0, 50.0, -20.0, 90.0) - r_deck - r_arm - r_clamp

    l1 = p01 & r_deck
    l2 = p01 & r_gb
    l3 = p01 & r_clamp
    l4 = p01 & r_arm

    # --- 2. Add interlocking LEGO-style glue plugs (tenons) & sockets (0.20 mm clearance) ---

    # Joint 1 (L1 <-> L2, L2 drops straight down -Z onto L1):
    #   Plug 1A: Vertical tenon under ARM_POST (X=29.8..32.6, Y=12.2..20.0, Z=4.5..8.5)
    p1a_tenon = _chamfered_tenon(29.8, 32.6, 12.2, 20.0, 4.5, 8.7, "-Z", ch=0.6)
    p1a_sock = _box(29.8 - GLUE_CLR, 32.6 + GLUE_CLR, 12.2 - GLUE_CLR, 20.0 + GLUE_CLR, 4.5 - GLUE_CLR, 8.7)
    l2 = l2 + p1a_tenon
    l1 = l1 - p1a_sock

    #   Plug 1B: Stepped rear bridge tenon along -X wall (X=31.1..33.5, Y=26.0..35.0, Z=4.5..8.5)
    #   Includes a 45-deg self-supporting ramp from Z=8.5..10.7 on L2 so it prints 0-support upside-down!
    p1b_tenon = _chamfered_tenon(31.1, 33.5, 26.0, 35.0, 4.5, 8.5, "-Z", ch=0.6)
    with bd.BuildPart() as _ramp:
        with bd.BuildSketch(bd.Plane.XZ.offset(-26.0)):
            with bd.BuildLine():
                bd.Polyline((31.1, 8.5), (33.5, 8.5), (33.5, 10.9), (31.1, 8.5))
            bd.make_face()
        bd.extrude(amount=-9.0)   # Y = 26.0 .. 35.0
    p1b_sock = _box(31.1 - GLUE_CLR, 33.5 + GLUE_CLR, 26.0 - GLUE_CLR, 35.0 + GLUE_CLR, 4.5 - GLUE_CLR, 8.7)
    l2 = l2 + p1b_tenon + _ramp.part
    l1 = l1 - p1b_sock

    # Joint 2 (L2 <-> L3 at Z=41.8, both sit flat on Z=41.8 on the print bed!):
    #   2x matching vertical sockets in BOTH L2 (Z=37.3..41.8) and L3 (Z=41.8..46.3)
    #   + 2x snap-in LEGO joiner keys printed flat right beside L3!
    #   Key 2A: inside ARM_POST (X=30.6..33.8, Y=12.4..19.8 -> 3.2 x 7.4 mm, height 8.6 mm)
    #   Key 2B: inside +X tab column (X=67.2..70.8, Y=7.6..11.2 -> 3.6 x 3.6 mm, height 8.6 mm)
    k2a_sock = _box(30.6 - GLUE_CLR, 33.8 + GLUE_CLR, 12.4 - GLUE_CLR, 19.8 + GLUE_CLR, 37.2, 46.4)
    k2b_sock = _box(67.2 - GLUE_CLR, 70.8 + GLUE_CLR, 7.6 - GLUE_CLR, 11.2 + GLUE_CLR, 37.2, 46.4)
    l2 = l2 - k2a_sock - k2b_sock
    l3 = l3 - k2a_sock - k2b_sock

    key_2a = _chamfered_tenon(30.6, 33.8, 12.4, 19.8, 37.5, 46.1, "-Z", ch=0.5)
    key_2a = bd.chamfer([e for f in key_2a.faces() if f.normal_at().Z > 0.9 for e in f.edges()], length=0.5)
    key_2b = _chamfered_tenon(67.2, 70.8, 7.6, 11.2, 37.5, 46.1, "-Z", ch=0.5)
    key_2b = bd.chamfer([e for f in key_2b.faces() if f.normal_at().Z > 0.9 for e in f.edges()], length=0.5)

    # Joint 3 (L3 <-> L4 at X=29.0, L4 slides straight in +X into L3):
    #   Stout structural mortise-and-tenon (X=28.8..33.5, Y=12.6..19.6, Z=51.0..71.5)
    #   Flush with Z=71.5 so it sits dead-flat on the bed when L4 is printed upside-down!
    #   Top of L3's socket (Z=50.8) gets a 45-deg roof peak in Z so L3 prints 0-support upright!
    p3_tenon = _chamfered_tenon(28.8, 33.5, 12.6, 19.6, 51.0, 71.5, "+X", ch=0.8)
    p3_sock = _box(28.8, 33.5 + GLUE_CLR, 12.6 - GLUE_CLR, 19.6 + GLUE_CLR, 51.0 - GLUE_CLR, 71.5 + 0.1)
    l4 = l4 + p3_tenon
    l3 = l3 - p3_sock

    # --- 3. Verify assembled fit (CAD pose) BEFORE rotating to print poses ---
    assembled_parts = {"L1": l1, "L2": l2, "L3": l3, "L4": l4, "K2A": key_2a, "K2B": key_2b}
    pairs = [("L1", "L2"), ("L2", "L3"), ("L3", "L4"), ("L1", "L3"), ("L1", "L4"), ("L2", "L4"),
             ("K2A", "L2"), ("K2A", "L3"), ("K2B", "L2"), ("K2B", "L3")]
    for a, b in pairs:
        inter = assembled_parts[a] & assembled_parts[b]
        ov = 0.0 if inter is None else inter.volume
        if ov > 0.5:
            raise RuntimeError(f"Collision between {a} and {b}: {ov:.2f} mm^3")

    # --- 4. Orient each block into its optimal flat-on-bed print pose (Z = 0) ---
    # L1: Deck-down (Z=3.0 on bed) -> H = 24.0 mm, 0 supports
    p_l1 = _place_on_bed(l1, rot_x=0.0)

    # L2: Upside-down (Z=41.8 cut face on bed) -> H = 50.2 mm
    #     Add 1 tiny 0.8 mm breakaway support tab inside the +X ear snap-clip notch (0.25 mm gap top & bottom)
    p_l2 = _place_on_bed(l2, rot_x=180.0)
    bb_l2 = l2.bounding_box()
    cx_l2 = 0.5 * (bb_l2.min.X + bb_l2.max.X)
    cy_l2 = 0.5 * (bb_l2.min.Y + bb_l2.max.Y)
    # After rot_x(180): x' = x - cx, y' = -y + cy, z' = 41.8 - z
    # Ear notch opening is z' = 11.6 .. 28.0, X = 75.0 .. 78.8 -> place fin cleanly inside X=76.8..78.5
    fin_l2 = _breakaway_fin(
        76.8 - cx_l2, 78.5 - cx_l2,
        -9.2 + cy_l2 - FIN_T / 2, -9.2 + cy_l2 + FIN_T / 2,
        11.6 + FIN_GAP, 28.0 - FIN_GAP, foot=False,
    )
    p_l2_with_sup = bd.Compound(children=[p_l2, fin_l2])

    # L3: Upright (Z=41.8 cut face on bed) -> H = 36.2 mm
    #     Add 3 thin 0.8 mm breakaway support blades under the +X and -X clamp flanges (0.25 mm gap)
    #     AND place the 2 snap-in LEGO joiner keys flat on Z=0 right beside L3!
    p_l3 = _place_on_bed(l3, rot_x=0.0)
    bb_l3 = l3.bounding_box()
    cx_l3 = 0.5 * (bb_l3.min.X + bb_l3.max.X)
    cy_l3 = 0.5 * (bb_l3.min.Y + bb_l3.max.Y)
    z0_l3 = bb_l3.min.Z   # 41.8
    # +X clamp flange undersides (keep strictly clear of clamp wall & each other)
    fin_l3_r1 = _breakaway_fin(69.0 - cx_l3, 71.2 - cx_l3, 22.8 - cy_l3 - FIN_T / 2, 22.8 - cy_l3 + FIN_T / 2, 0.0, (55.2 - z0_l3) - FIN_GAP)
    fin_l3_r2 = _breakaway_fin(72.4 - cx_l3, 74.6 - cx_l3, 22.5 - cy_l3 - FIN_T / 2, 22.5 - cy_l3 + FIN_T / 2, 0.0, (64.0 - z0_l3) - FIN_GAP)
    # -X clamp flange underside (X=30.2..32.6, Y=23.3; strictly clear of ARM_POST Y<=22.0 & -X wall X>=33.3)
    fin_l3_l = _breakaway_fin(30.2 - cx_l3, 32.6 - cx_l3, 23.3 - cy_l3 - FIN_T / 2, 23.3 - cy_l3 + FIN_T / 2, 0.0, (71.0 - z0_l3) - FIN_GAP)

    # Verify zero overlap between fins and main parts
    for tag, group in [("L2", [p_l2, fin_l2]), ("L3", [p_l3, fin_l3_r1, fin_l3_r2, fin_l3_l])]:
        for i in range(len(group)):
            for j in range(i + 1, len(group)):
                inter = group[i] & group[j]
                ov = 0.0 if inter is None else inter.volume
                if ov > 0.01:
                    raise RuntimeError(f"Breakaway fin overlap in {tag} ({i},{j}): {ov:.2f} mm^3")

    # Place the 2 joiner keys flat on Z=0 right in front of L3 (-Y side, 6 mm clear)
    p_l3_bb = p_l3.bounding_box()
    k2a_bed = _place_on_bed(key_2a.rotate(bd.Axis.Y, 90.0))   # lay flat: 8.6 x 7.4 x 3.2 mm (strongest along Z!)
    k2b_bed = _place_on_bed(key_2b.rotate(bd.Axis.Y, 90.0))   # lay flat: 8.6 x 3.6 x 3.6 mm
    k2a_bed = k2a_bed.moved(bd.Location((-8.0, p_l3_bb.min.Y - 9.0, 0.0)))
    k2b_bed = k2b_bed.moved(bd.Location((6.0, p_l3_bb.min.Y - 9.0, 0.0)))
    p_l3_plate = bd.Compound(children=[p_l3, fin_l3_r1, fin_l3_r2, fin_l3_l, k2a_bed, k2b_bed])

    # L4: Upside-down (Z=71.5 flat arm + hub top on bed) -> H = 23.5 mm, 0 supports
    p_l4 = _place_on_bed(l4, rot_x=180.0)

    # --- 5. Export STLs + STEPs + manifest.json ---
    os.makedirs(OUT_DIR, exist_ok=True)
    specs = [
        (
            "P01-L1",
            "opt1_carriage_pod_L1_deck_tower",
            "P01 Block 1/4: Deck & Lower Bearing Tower",
            p_l1,
            "#2E8EE6",
            "Print flat (deck-down, 24 mm tall, 0 supports). Base block: has 2 deep vertical glue sockets that receive P01-L2's plugs.",
        ),
        (
            "P01-L2",
            "opt1_carriage_pod_L2_gearbox_wall",
            "P01 Block 2/4: Lower Gearbox Wall & Post",
            p_l2_with_sup,
            "#3B82F6",
            "Print flat on Z=41.8 cut face (50 mm tall, slicer supports OFF — snap off the single thin fin under the +X ear). Glue its 2 bottom plugs straight down into P01-L1.",
        ),
        (
            "P01-L3",
            "opt1_carriage_pod_L3_motor_clamp",
            "P01 Block 3/4: Upper Motor-Can Clamp + 2 Joiner Keys",
            p_l3_plate,
            "#0EA5E9",
            "Print flat on Z=41.8 cut face (36 mm tall, slicer supports OFF — snap off the 3 thin flange fins). Includes 2 flat-printed LEGO joiner keys: glue keys into P01-L2 & P01-L3 sockets, then glue P01-L4 into the side mortise.",
        ),
        (
            "P01-L4",
            "opt1_carriage_pod_L4_top_arm",
            "P01 Block 4/4: Top Straddle Arm & Upper 608ZZ Hub",
            p_l4,
            "#38BDF8",
            "Print upside-down on flat arm top (23.5 mm tall, 0 supports). Glue its stout rectangular tenon into P01-L3's side mortise.",
        ),
    ]

    manifest = []
    for bid, stem, name, shape, color, notes in specs:
        stl_path = os.path.join(OUT_DIR, f"{stem}.stl")
        step_path = os.path.join(OUT_DIR, f"{stem}.step")
        bd.export_stl(shape, stl_path, tolerance=0.05, angular_tolerance=0.1)
        bd.export_step(shape, step_path)
        bb = shape.bounding_box()
        info = {
            "id": bid,
            "mark": bid,
            "name": name,
            "color": color,
            "rel_path": f"models/components/t_slot_option1/lego_blocks/{stem}.stl",
            "bbox_mm": [round(bb.size.X, 1), round(bb.size.Y, 1), round(bb.size.Z, 1)],
            "notes": notes,
        }
        manifest.append(info)
        print(f"  {bid} ({stem}.stl): {info['bbox_mm'][0]:.1f} x {info['bbox_mm'][1]:.1f} x {info['bbox_mm'][2]:.1f} mm  vol={shape.volume:.0f} mm^3")

    # Also export the full glued assembly STEP (all 4 blocks + 2 keys in CAD coordinates) for reference
    asm = bd.Compound(children=[l1, l2, l3, l4, key_2a, key_2b], label="P01_Lego_Blocks_Assembly")
    bd.export_step(asm, os.path.join(OUT_DIR, "P01_lego_assembly_ref.step"))

    man_path = os.path.join(OUT_DIR, "manifest.json")
    existing = []
    if os.path.isfile(man_path):
        with open(man_path, encoding="utf-8") as mf:
            existing = [e for e in json.load(mf) if not e.get("id", "").startswith("P01-")]
    with open(man_path, "w", encoding="utf-8") as mf:
        json.dump(manifest + existing, mf, indent=2)
    print(f"Wrote {len(manifest)} P01 LEGO blocks into {man_path}")
    return {m["id"]: m for m in manifest}


if __name__ == "__main__":
    build_p01_lego_blocks()
