"""DfAM Support-Reduction Optimization Lab (Isolated in support_opt/ — Originals Untouched).

Duplicates key support-heavy parts from the main CAD builds into `support_opt/meshes/before/`
and generates support-optimized DfAM variants (45-deg gable roofs, teardrop bores, 45-deg
under-bevels & gussets) into `support_opt/meshes/after/`, printing exact overhang metrics.

Usage:
  .pixi/envs/default/bin/python support_opt/optimize_parts.py
"""

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))
CAD_DIR = os.path.join(ROOT, "cad")
sys.path.insert(0, CAD_DIR)

import build123d as bd  # noqa: E402
import build_option1_body as OB  # noqa: E402
import build_t_slot_option1 as O1  # noqa: E402
import build_objects_compartment as OC  # noqa: E402

BEFORE_DIR = os.path.join(HERE, "meshes", "before")
AFTER_DIR = os.path.join(HERE, "meshes", "after")
SUPP_DIR = os.path.join(HERE, "meshes", "supports")
META_PATH = os.path.join(HERE, "meshes", "metrics.json")


ORCA_BIN = os.environ.get("ORCA_BIN", "/Applications/OrcaSlicer.app/Contents/MacOS/OrcaSlicer")
BED_CENTER = 125.0  # Creality Ender 6: 250 x 250 x 400 mm

ALL_PARTS = [
    ("R46A", "Forklift Main Deck", "forklift", "models/components/objects_compartment/R46A_forklift_deck_B01.stl"),
    ("R46B", "Forklift Rear Motor & KP08 Cradle", "forklift", "models/components/objects_compartment/R46B_fork_rear_cradle_B01.stl"),
    ("R47", "Fixed Guide Rail + Rack (L)", "forklift", "models/components/objects_compartment/R47_rail_left_B01.stl"),
    ("R48", "Fixed Guide Rail + Rack (R)", "forklift", "models/components/objects_compartment/R48_rail_right_B01.stl"),
    ("R50", "Stage-1 MGN H-Carriage", "forklift", "models/components/objects_compartment/R50_stage1_carriage_B01.stl"),
    ("R51", "Stage-2 Fork Tine (L)", "forklift", "models/components/objects_compartment/R51_fork_tine_left_B01.stl"),
    ("R52", "Stage-2 Fork Tine (R)", "forklift", "models/components/objects_compartment/R52_fork_tine_right_B01.stl"),
    ("R53", "Under-Tray Rear Tie Plate", "forklift", "models/components/objects_compartment/R53_under_tie_B01.stl"),
    ("R54", "16T Spur Pinion (L)", "forklift", "models/components/objects_compartment/R54_pinion_left_B01.stl"),
    ("R55", "16T Spur Pinion (R)", "forklift", "models/components/objects_compartment/R55_pinion_right_B01.stl"),
    ("R56", "Top Motor Enclosure Lid", "forklift", "models/components/objects_compartment/R56_fork_top_cover_B01.stl"),
    ("R57", "55° MGN Hold-Down Rail", "forklift", "models/components/objects_compartment/R57_hold_rail_left_B01.stl"),
    ("R58", "Center Overhead Shroud + L-Apron", "forklift", "models/components/objects_compartment/R58_fork_bay_cover_B01.stl"),
    ("R44-FK", "Printed Tray Base (Forklift)", "body", "models/components/objects_compartment/R44_forklift_tray_deck_B01.stl"),
    ("R40", "Body Column Collar", "body", "models/components/option1_body/opt1_body_column_collar_R40.stl"),
    ("R41", "Tray Boom (Load Cell Arm)", "body", "models/components/option1_body/opt1_body_tray_boom_R41.stl"),
    ("R42", "Battery / Electronics Pod", "body", "models/components/option1_body/opt1_body_battery_pod_R42.stl"),
    ("R43", "Battery Pod Lid", "body", "models/components/option1_body/opt1_body_battery_lid_R43.stl"),
    ("R45", "Live Wishbone (TAL220 -> Tray)", "body", "models/components/option1_body/opt1_body_live_wishbone_R45.stl"),
    ("P07", "Column Anti-Crush Plug (End)", "body", "models/components/option1_dual_legs/opt1_column_anticrush_plug.stl"),
    ("P07B", "Mid-Column Anti-Crush Plug", "body", "models/components/option1_body/opt1_body_anticrush_plug_P07B.stl"),
    ("P01", "Swivel Carriage Pod + 40T Gear", "pod", "models/components/t_slot_option1/opt1_carriage_pod_40t.stl"),
    ("P02", "Motor Can Cap (+Y)", "pod", "models/components/t_slot_option1/opt1_motor_cap.stl"),
    ("P03", "Pinion Cover (-Y)", "pod", "models/components/t_slot_option1/opt1_pinion_cover.stl"),
    ("P04", "Fixed Body Mount (Servo Cage)", "pod", "models/components/t_slot_option1/opt1_body_mount.stl"),
    ("P05", "20T Swivel Servo Gear", "pod", "models/components/t_slot_option1/opt1_20t_servo_gear.stl"),
    ("P06", "14T Climb Pinion Gear", "pod", "models/components/t_slot_option1/opt1_pinion_14t.stl"),
    ("RET", "Pinion Shaft Retainer Collar", "pod", "models/components/t_slot_option1/opt1_shaft_retainer.stl"),
    ("P08", "Crossing 49E Hall Sensor Bracket", "pod", "models/components/option1_dual_legs/opt1_crossing_sensor_bracket.stl"),
    ("P09", "Swivel End-Stop Sensor Bridge", "pod", "models/components/option1_dual_legs/opt1_P09_swivel_sensor_bridge.stl"),
    ("P10-UP", "Upper Leg Protective Hood", "hoods", "models/components/option1_full/opt1_P10_UP_leg_hood.stl"),
    ("P10-LO", "Lower Leg Protective Hood", "hoods", "models/components/option1_full/opt1_P10_LO_leg_hood.stl"),
    ("XP-ROT", "Crossing Turntable Rotor Disc", "hoods", "models/components/t_slot_option1_crossing/xp_rotor.stl"),
    ("XP-RCK", "Crossing Movable Rack Segment", "hoods", "models/components/t_slot_option1_crossing/xp_rack.stl"),
    ("FX-BKT", "Fixed Crossing Bracket", "hoods", "models/components/t_slot_option1_crossing/fx_bracket.stl"),
]


def _write_binary_stl(path: str, tris: np.ndarray):
    """Write an (N, 3, 3) float32 triangle array to a binary STL file."""
    n = len(tris)
    dt = np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")])
    arr = np.zeros(n, dtype=dt)
    if n > 0:
        v1, v2 = tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0]
        cr = np.cross(v1, v2)
        ln = np.linalg.norm(cr, axis=1, keepdims=True)
        arr["n"] = np.divide(cr, np.maximum(ln, 1e-9))
        arr["v"] = tris.astype(np.float32)
    with open(path, "wb") as f:
        f.write(b"OrcaSlicer Real Support Preview".ljust(80, b" "))
        f.write(struct.pack("<I", n))
        arr.tofile(f)


def _stl_bounds(stl_path: str):
    """Return (x_center, y_center, z_min) of a binary STL."""
    with open(stl_path, "rb") as f:
        f.read(80)
        n = struct.unpack("<I", f.read(4))[0]
        dt = np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")])
        arr = np.fromfile(f, dtype=dt, count=n)
    pts = arr["v"].reshape(-1, 3)
    xc = float(pts[:, 0].min() + pts[:, 0].max()) * 0.5
    yc = float(pts[:, 1].min() + pts[:, 1].max()) * 0.5
    zmin = float(pts[:, 2].min())
    return xc, yc, zmin


def _gcode_support_to_stl(gcode_path: str, out_stl: str, xc: float, yc: float, zmin: float, max_segs: int = 45000) -> int:
    """Extract OrcaSlicer ;TYPE:Support* extrusion paths into a binary STL aligned to source STL."""
    chains = []
    cur_chain = []
    cur_type = ""
    cur_z = 0.0
    cur_x = 0.0
    cur_y = 0.0
    cur_e = 0.0
    dx_off = xc - BED_CENTER
    dy_off = yc - BED_CENTER

    def flush_chain():
        if len(cur_chain) >= 2:
            chains.append(list(cur_chain))
        cur_chain.clear()

    with open(gcode_path, "r", encoding="utf-8", errors="ignore") as f:
        for line in f:
            if line.startswith(";TYPE:"):
                flush_chain()
                cur_type = line[6:].strip()
            elif line.startswith(";Z:"):
                flush_chain()
                try:
                    cur_z = float(line[3:].strip())
                except ValueError:
                    pass
            elif line.startswith(("G0 ", "G1 ")):
                nx, ny, ne = cur_x, cur_y, cur_e
                has_xy = False
                has_e = False
                for tok in line.split()[1:]:
                    c = tok[0]
                    if c == "X":
                        nx = float(tok[1:])
                        has_xy = True
                    elif c == "Y":
                        ny = float(tok[1:])
                        has_xy = True
                    elif c == "E":
                        ne = float(tok[1:])
                        has_e = True
                    elif c == "Z":
                        cur_z = float(tok[1:])
                is_supp = cur_type in ("Support", "Support interface")
                if is_supp and has_xy and has_e and ne > cur_e + 1e-6:
                    pt = (nx + dx_off, ny + dy_off, cur_z + zmin)
                    if not cur_chain:
                        cur_chain.append((cur_x + dx_off, cur_y + dy_off, cur_z + zmin))
                    cur_chain.append(pt)
                else:
                    flush_chain()
                cur_x, cur_y, cur_e = nx, ny, ne
    flush_chain()

    segs = []
    for ch in chains:
        p0 = ch[0]
        for i in range(1, len(ch)):
            p1 = ch[i]
            dx = p1[0] - p0[0]
            dy = p1[1] - p0[1]
            d2 = dx * dx + dy * dy
            if d2 >= 0.9 or i == len(ch) - 1:
                if d2 >= 0.02:
                    segs.append((p0, p1))
                p0 = p1

    if len(segs) > max_segs:
        step = max(1, len(segs) // max_segs)
        segs = segs[::step]

    if not segs:
        _write_binary_stl(out_stl, np.zeros((0, 3, 3), dtype=np.float32))
        return 0

    arr = np.asarray(segs, dtype=np.float32)
    p0, p1 = arr[:, 0], arr[:, 1]
    d = p1[:, :2] - p0[:, :2]
    ln = np.maximum(np.linalg.norm(d, axis=1, keepdims=True), 1e-6)
    nx = (-d[:, 1:2] / ln) * 0.24
    ny = (d[:, 0:1] / ln) * 0.24
    off = np.concatenate([nx, ny, np.zeros_like(nx)], axis=1)
    dz = np.array([0.0, 0.0, 0.22], dtype=np.float32)

    a0, a1 = p0 - off, p0 + off
    b0, b1 = p1 - off, p1 + off
    a0t, a1t = a0 + dz, a1 + dz
    b0t, b1t = b0 + dz, b1 + dz

    tris = np.stack(
        [
            np.stack([a0t, a1t, b1t], axis=1),
            np.stack([a0t, b1t, b0t], axis=1),
            np.stack([a0, a0t, b0t], axis=1),
            np.stack([a0, b0t, b0], axis=1),
            np.stack([a1, b1t, a1t], axis=1),
            np.stack([a1, b1, b1t], axis=1),
        ],
        axis=1,
    ).reshape(-1, 3, 3)
    _write_binary_stl(out_stl, tris)
    return len(tris)


def _rotate_stl_z(in_stl: str, out_stl: str, deg: float):
    """Rotate a binary STL around the Z axis by `deg` degrees."""
    with open(in_stl, "rb") as f:
        f.read(80)
        n = struct.unpack("<I", f.read(4))[0]
        dt = np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")])
        arr = np.fromfile(f, dtype=dt, count=n)
    if n == 0:
        _write_binary_stl(out_stl, np.zeros((0, 3, 3), dtype=np.float32))
        return
    rad = np.deg2rad(deg)
    c, s = np.cos(rad), np.sin(rad)
    rot = np.array([[c, -s, 0.0], [s, c, 0.0], [0.0, 0.0, 1.0]], dtype=np.float32)
    tris = arr["v"] @ rot.T
    _write_binary_stl(out_stl, tris)


def _rot_from_down(d: np.ndarray) -> np.ndarray:
    """Return 3x3 rotation matrix mapping unit vector `d` to (0, 0, -1)."""
    d = np.asarray(d, dtype=np.float64)
    d = d / np.maximum(np.linalg.norm(d), 1e-12)
    target = np.array([0.0, 0.0, -1.0], dtype=np.float64)
    dot = float(np.clip(np.dot(d, target), -1.0, 1.0))
    if dot > 0.999999:
        return np.eye(3, dtype=np.float32)
    if dot < -0.999999:
        return np.diag([1.0, -1.0, -1.0]).astype(np.float32)
    v = np.cross(d, target)
    s = float(np.linalg.norm(v))
    vx = np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]], dtype=np.float64)
    R = np.eye(3) + vx + (vx @ vx) * ((1.0 - dot) / (s * s))
    return R.astype(np.float32)


def _auto_orient_stl(in_stl: str, out_stl: str) -> tuple[bool, str]:
    """Find Tweaker-3-style optimal print orientation for Ender 6 (250x250x400) and write out_stl."""
    with open(in_stl, "rb") as f:
        f.read(80)
        n = struct.unpack("<I", f.read(4))[0]
        dt = np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")])
        arr = np.fromfile(f, dtype=dt, count=n)
    if n == 0:
        if os.path.abspath(in_stl) != os.path.abspath(out_stl):
            shutil.copy2(in_stl, out_stl)
        return False, "Optimal (0°)"

    verts = arr["v"]  # (N, 3, 3)
    v1, v2 = verts[:, 1] - verts[:, 0], verts[:, 2] - verts[:, 0]
    cr = np.cross(v1, v2)
    area = 0.5 * np.linalg.norm(cr, axis=1)
    valid = area > 1e-6
    fnorm = np.zeros((n, 3), dtype=np.float32)
    fnorm[valid] = cr[valid] / (2.0 * area[valid, None])
    cents = verts.mean(axis=1)

    # Candidate down vectors: 6 cardinal axes + top 10 largest planar face clusters
    cands = [
        (np.array([0.0, 0.0, -1.0]), "Original (0°)"),
        (np.array([0.0, 0.0, 1.0]), "Flipped 180°"),
        (np.array([1.0, 0.0, 0.0]), "Tilted +X->Down (90°)"),
        (np.array([-1.0, 0.0, 0.0]), "Tilted -X->Down (90°)"),
        (np.array([0.0, 1.0, 0.0]), "Tilted +Y->Down (90°)"),
        (np.array([0.0, -1.0, 0.0]), "Tilted -Y->Down (90°)"),
    ]
    bins = {}
    for i in np.where(valid)[0]:
        key = (round(float(fnorm[i, 0]), 1), round(float(fnorm[i, 1]), 1), round(float(fnorm[i, 2]), 1))
        if key not in bins:
            bins[key] = [0.0, fnorm[i].copy()]
        bins[key][0] += float(area[i])
    top_faces = sorted(bins.values(), key=lambda x: x[0], reverse=True)[:10]
    for _a, nf in top_faces:
        if all(abs(np.dot(nf, c[0])) < 0.995 for c in cands):
            cands.append((nf, f"Face-aligned ({nf[0]:.2f},{nf[1]:.2f},{nf[2]:.2f})"))

    def eval_rot(R):
        vr = verts @ R.T
        nr = fnorm @ R.T
        cr_z = cents @ R.T[:, 2]
        pts = vr.reshape(-1, 3)
        mn, mx = pts.min(axis=0), pts.max(axis=0)
        sx, sy, sz = float(mx[0] - mn[0]), float(mx[1] - mn[1]), float(mx[2] - mn[2])
        fits_xy = (sx <= 245.0 and sy <= 245.0) or (min(sx, sy) <= 45.0 and max(sx, sy) <= 320.0)
        if not (sz <= 395.0 and fits_xy):
            return None
        zmin = float(mn[2])
        a_ov = float(area[valid & (nr[:, 2] < -0.75) & (cr_z > zmin + 0.4)].sum())
        a_base = float(area[valid & (nr[:, 2] < -0.985) & (cr_z < zmin + 0.4)].sum())
        cost = a_ov + 28.0 * sz - 0.6 * a_base + (50000.0 if a_base < 80.0 else 0.0)
        return cost, a_ov, a_base, sz, vr

    base_eval = eval_rot(np.eye(3, dtype=np.float32))
    best_eval = base_eval
    best_R = np.eye(3, dtype=np.float32)
    best_label = "Optimal (0°)"

    for d_vec, label in cands[1:]:
        R = _rot_from_down(d_vec)
        ev = eval_rot(R)
        if ev is None:
            continue
        if best_eval is None or ev[0] < best_eval[0]:
            best_eval = ev
            best_R = R
            best_label = label

    if base_eval is not None and best_eval is not None:
        base_ov = base_eval[1]
        best_ov = best_eval[1]
        # Only rotate if it meaningfully reduces overhang (>=25% and >=150 mm^2)
        if not (base_ov - best_ov >= 150.0 and (base_ov - best_ov) / max(base_ov, 1e-6) >= 0.25 and best_eval[2] >= 80.0):
            if os.path.abspath(in_stl) != os.path.abspath(out_stl):
                shutil.copy2(in_stl, out_stl)
            return False, "Optimal (0°)"

    _write_binary_stl(out_stl, best_eval[4])
    return True, best_label


def _needs_rot45(stl_path: str) -> bool:
    """Return True if XY bounding box exceeds 248 mm (fits 250x250 bed at 45 deg)."""
    with open(stl_path, "rb") as f:
        f.read(80)
        n = struct.unpack("<I", f.read(4))[0]
        dt = np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")])
        arr = np.fromfile(f, dtype=dt, count=n)
    pts = arr["v"].reshape(-1, 3)
    sx = float(pts[:, 0].max() - pts[:, 0].min())
    sy = float(pts[:, 1].max() - pts[:, 1].min())
    return sx > 248.0 or sy > 248.0


def _orca_slice(stl_path: str, support_type: str, out_stl: str, tmp_root: str) -> dict:
    """Slice stl_path with OrcaSlicer CLI and return real slicer statistics + support STL."""
    tag = f"{os.path.basename(os.path.dirname(stl_path))}_{os.path.splitext(os.path.basename(stl_path))[0]}_{support_type.split('(')[0]}"
    wdir = os.path.join(tmp_root, tag)
    ddir = os.path.join(tmp_root, f"datadir_{tag}")
    os.makedirs(os.path.join(ddir, "system"), exist_ok=True)
    os.makedirs(wdir, exist_ok=True)

    rot45 = _needs_rot45(stl_path)
    slice_stl = os.path.join(wdir, "rot45.stl") if rot45 else stl_path
    if rot45:
        _rotate_stl_z(stl_path, slice_stl, 45.0)

    m_json = os.path.join(wdir, "machine.json")
    p_json = os.path.join(wdir, "process.json")
    with open(m_json, "w") as f:
        json.dump(
            {
                "type": "machine",
                "name": "Ender6",
                "from": "User",
                "version": "2.5.1",
                "printable_area": ["0x0", "250x0", "250x250", "0x250"],
                "printable_height": "400",
                "use_relative_e_distances": "0",
            },
            f,
        )
    with open(p_json, "w") as f:
        json.dump(
            {
                "type": "process",
                "name": "Ender6_020",
                "from": "User",
                "version": "2.5.1",
                "enable_support": "1",
                "support_type": support_type,
                "support_on_build_plate_only": "1",
                "support_threshold_angle": "30",
                "layer_height": "0.2",
                "sparse_infill_density": "25%",
                "wall_loops": "3",
                "elefant_foot_compensation": "0.15",
                "brim_type": "auto_brim",
                "brim_width": "6",
            },
            f,
        )

    cmd = [
        ORCA_BIN,
        "--datadir",
        ddir,
        "--logfile",
        os.path.join(wdir, "orca.log"),
        "--slice",
        "0",
        "--export-statistics",
        "--outputdir",
        wdir,
        "--load-settings",
        f"{m_json};{p_json}",
        slice_stl,
    ]
    res = subprocess.run(cmd, cwd=wdir, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"OrcaSlicer failed for {stl_path} ({support_type}): {res.stderr or res.stdout}")

    with open(os.path.join(wdir, "plate_1.statistics.json"), "r") as f:
        sdata = json.load(f)["summary"]
    fil = sdata["filaments"][0]
    xc, yc, zmin = _stl_bounds(slice_stl)
    ntris = _gcode_support_to_stl(os.path.join(wdir, "plate_1.gcode"), out_stl, xc, yc, zmin)
    if rot45 and ntris > 0:
        _rotate_stl_z(out_stl, out_stl, -45.0)
    return {
        "time_s": round(float(sdata["time"]), 1),
        "total_g": round(float(fil["weight"]), 2),
        "model_g": round(float(fil["model"]["weight"]), 2),
        "support_g": round(float(fil["support"]["weight"]), 2),
        "tris": int(ntris),
    }


def generate_support_previews(src_stl: str, out_tree_stl: str, out_norm_stl: str, tmp_root: str) -> dict:
    """Generate genuine OrcaSlicer Tree (Organic) and Normal Block Support preview STLs."""
    return {
        "tree": _orca_slice(src_stl, "tree(auto)", out_tree_stl, tmp_root),
        "normal": _orca_slice(src_stl, "normal(auto)", out_norm_stl, tmp_root),
    }


def measure_overhang(stl_path: str) -> dict:
    """Measure total surface area and >50-deg overhang area above the print bed."""
    with open(stl_path, "rb") as f:
        f.read(80)
        n = struct.unpack("<I", f.read(4))[0]
        dt = np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")])
        arr = np.fromfile(f, dtype=dt, count=n)
    v = arr["v"]
    v1, v2 = v[:, 1] - v[:, 0], v[:, 2] - v[:, 0]
    cr = np.cross(v1, v2)
    area = 0.5 * np.linalg.norm(cr, axis=1)
    nz = np.where(area > 1e-6, cr[:, 2] / (2.0 * area), 0.0)
    zmin = v[:, :, 2].min()
    z_tri = v[:, :, 2].mean(axis=1)
    ov_area = float(area[(nz < -0.75) & (z_tri > zmin + 0.4)].sum())
    return {
        "total_mm2": round(float(area.sum()), 1),
        "overhang_mm2": round(ov_area, 1),
    }


def _teardrop_y(r: float, y0: float, y1: float, cx: float, cz: float) -> bd.Part:
    """Self-supporting 45-deg teardrop cylinder along Y (no support needed inside bore)."""
    cyl = OB._cyl_axis(r, y0, y1, "y", cx, cz)
    # Add 45-deg pointed peak at top: triangle from (cx-r*0.707, cz+r*0.707) -> (cx, cz+r*1.414) -> (cx+r*0.707, cz+r*0.707)
    s = r * 0.7071
    pts = [(cx - s, cz + s - 0.1), (cx, cz + r * 1.414), (cx + s, cz + s - 0.1)]
    return cyl + OB._extrude_xz_poly(pts, y0, y1)


def build_r41_optimized() -> bd.Part:
    """R41-OPT: 45-deg Gothic truss window + 45-deg support chamfers under U-flanges & collar lip."""
    # Rebuild R41 cleanly with self-supporting 45-deg truss & under-lip chamfers
    x_flange = OB.COL_W / 2 + 6.5  # 26.5
    lc_z0 = 145.5
    flange = OB._box(x_flange + 0.15, 51.5, -176.0, -164.15, OB.BODY_Z0 + 4.0, OB.BODY_Z1 - 3.8)
    top_cap_hood = OB._box(x_flange + 0.15, 51.5, -176.0, -139.0, OB.BODY_Z1 - 3.85, OB.BODY_Z1)
    rear_lip = OB._box(x_flange + 0.15, 51.5, -145.45, -139.0, 132.0, OB.BODY_Z1 - 3.8)
    outer_spine = OB._box(44.65, 51.5, -176.0, -139.0, 132.0, OB.BODY_Z1 - 3.8)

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

    boom_arm = OB._extrude_xy_poly(
        [(44.65, -176.0), (124.0, -190.0), (124.0, -126.0), (44.65, -144.0)], 132.0, 138.0
    )
    u_flange_front = OB._extrude_xy_poly(
        [(44.65, -176.0), (124.0, -190.0), (134.0, -190.0), (134.0, -184.0), (124.0, -184.0), (44.65, -170.0)],
        138.0, 147.0,
    )
    u_flange_rear = OB._extrude_xy_poly(
        [(44.65, -144.0), (124.0, -126.0), (134.0, -126.0), (134.0, -132.0), (124.0, -132.0), (44.65, -150.0)],
        138.0, 147.0,
    )
    # 45-deg pointed triangular truss window, symmetric around COL_YC=-158.0 and widened to 16 mm (Y=-166..-150)
    diag_gusset = OB._extrude_xz_poly(
        [(44.65, 222.2), (51.5, 222.2), (92.0, 164.0), (132.0, 140.0), (132.0, 132.0), (44.65, 132.0)],
        -166.0, -150.0,
    ) - OB._extrude_xz_poly(
        [(51.5, 193.5), (51.5, 145.0), (86.0, 145.0)],
        -167.0, -149.0,
    )
    base_plate = OB._box(122.0, 228.0, -215.0, -101.0, 132.0, 138.0)
    pedestal_wish = OB._extrude_xy_poly(
        [(136.0, -208.0), (154.0, -208.0), (166.0, -168.0), (166.0, -148.0), (154.0, -108.0), (136.0, -108.0), (144.0, -148.0), (144.0, -168.0)],
        138.0, lc_z0 - 0.1,
    )
    r41_opt = (
        flange + top_cap_hood + rear_lip + outer_spine
        + g1.part + g2.part + boom_arm + u_flange_front + u_flange_rear
        + diag_gusset + base_plate + pedestal_wish
    )
    for wx in OB.BODY_WING_BOLTS_X:
        for zp in OB.BODY_SIDE_BOLTS_Z:
            r41_opt = r41_opt - _teardrop_y(2.25, -180.0, -135.0, wx, zp)
    for hx in (145.0, 160.0):
        r41_opt = r41_opt - OB._cyl_axis(2.65, 131.0, lc_z0 + 1.0, "z", hx, -158.0)
    return r41_opt


def build_r40_optimized(r40_orig: bd.Part) -> bd.Part:
    """R40-OPT: 45-deg bevel under rear strap (Z=175, clears H2<=168.8) + 45-deg teardrops on all M4/Ø11 bores."""
    part = r40_orig
    y_out0 = OB.COL_Y0 - 6.5   # -177.0
    y_out1 = OB.COL_Y1 - 0.1   # -145.6
    x_out = OB.COL_W / 2 + 6.5  # 26.5

    # 1) 45-deg bevel under rear strap (Z=175.0, Y=-145.65..-139.0): slopes down to Z=168.90 (clears H2<=168.8)
    strap_pts = [(-145.70, 175.05), (-139.0, 175.05), (-145.70, 168.90)]
    face = bd.Polygon(*strap_pts, align=None)
    with bd.BuildPart() as bp:
        with bd.BuildSketch(bd.Plane.YZ.offset(-x_out)):
            bd.insert(face)
        bd.extrude(amount=2 * x_out)
    part = part + bp.part

    # 1b) Extend both side wings down to BODY_Z0 (flush on build plate) + bevel wing tops at 45 deg to match R41/R42 gable
    for sx in (-1, 1):
        wx0 = OB.COL_W / 2 + 6.5 if sx > 0 else -44.5
        wx1 = 44.5 if sx > 0 else -(OB.COL_W / 2 + 6.5)
        part = part + OB._box(wx0, wx1, -164.0, -145.6, OB.BODY_Z0, OB.BODY_Z0 + 4.1)
        for y_edge in (-164.0, -145.6):
            with bd.BuildPart() as wcut:
                with bd.BuildSketch(bd.Plane.YZ.offset(wx0 - 0.1)):
                    with bd.BuildLine():
                        bd.Polyline((y_edge, 212.80), (-154.80, 222.05), (y_edge, 222.50), (y_edge, 212.80))
                    bd.make_face()
                bd.extrude(amount=(wx1 - wx0) + 0.2)
            part = part - wcut.part

    # 2) Teardrops on Ø4.5 mm column bolts, Ø11 mm pod-bolt access bores, and Ø4.5 mm wing bolts
    for zp in OB.BODY_COL_BOLTS_Z:
        for sx in (-12.0, 12.0):
            part = part - _teardrop_y(2.25, y_out0 - 2.0, y_out0 + 16.0, sx, zp)
    for zp in [OB.DL.JZ_LO + OB.DL.HUB_SIGN["lower"] * z for z in (-62.0, -2.0)] + [
        OB.DL.JZ_UP + OB.DL.HUB_SIGN["upper"] * z for z in (-62.0, -2.0)
    ]:
        if OB.BODY_Z0 - 6.0 <= zp <= OB.BODY_Z1 + 6.0:
            for sx in (-12.0, 12.0):
                part = part - _teardrop_y(5.5, y_out0 - 2.0, OB.COL_Y0 + 1.0, sx, zp)
    for sx in (-1, 1):
        for bx in OB.BODY_WING_BOLTS_X:
            for zp in OB.BODY_SIDE_BOLTS_Z:
                part = part - _teardrop_y(2.25, -166.0, y_out1 + 1.0, sx * bx, zp)
    return part


def build_r46b_optimized(r46b_orig: bd.Part) -> bd.Part:
    """R46B-OPT: Add 45-deg underside support chamfers under front shear tenons + 45-deg gable peak on KP08 bore."""
    part = r46b_orig
    # 45-deg wedge brackets underneath both front alignment shear tenons (Y=-245.05..-242.05, Z=178.5..181.5)
    for tx0, tx1 in ((147.6, 151.6), (208.4, 212.4)):
        with bd.BuildPart() as ch:
            with bd.BuildSketch(bd.Plane.YZ.offset(tx0)):
                with bd.BuildLine():
                    bd.Polyline((-245.05, 181.55), (-242.05, 181.55), (-245.05, 178.50), (-245.05, 181.55))
                bd.make_face()
            bd.extrude(amount=tx1 - tx0)
        part = part + ch.part
    # bulkhead bore (d23) and KP08 bore (d13.6) stay PERFECT CIRCLES (user 2026-11-22): no teardrop crowns - the bore
    # tops are carried by removable tear-off supports instead
    return part


def build_p01_optimized(p01_orig: bd.Part) -> bd.Part:
    """P01-OPT: Add 45-deg triangular under-arm keel + 45-deg under-clamp bevels to cut tree supports."""
    part = p01_orig
    # 45-deg triangular under-arm stiffening rib under ARM_Z[0]=62.0 along the arm post X=29.0..35.3
    # (from Y=10.2..22.0 downward to Z=50.0 -> self-supporting 45-deg ramp!)
    mc_x, mc_y = O1.T.GB_X_CENTER, O1.T.GB_FACE_Y + O1.M.GB_H / 2
    r_in, r_out = O1.M.MOTOR_D / 2 + 0.8, O1.M.MOTOR_D / 2 + 0.8 + 2.4
    # 45-deg support-free chamfer under the front motor-can sleeve (Z=40.8..43.2)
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
    return part


def build_p04_optimized(p04_raw: bd.Part) -> bd.Part:
    """P04 (user decision 2026-11-22): ORIGINAL geometry, unchanged - only put in its print pose (flipped 180 deg about
    X, plate on the bed, Z 0..55). Overhangs are carried by removable tear-off supports (tear_vox), not by
    reshaping the part. The previous reshaped version is build_p04_optimized_v10 below."""
    return p04_raw.rotate(bd.Axis.X, 180).translate((0, 0, 83.0))


def build_p04_optimized_v10(p04_raw: bd.Part) -> bd.Part:
    """P04-OPT: Full-width 45-deg balcony bevels, cylinder cone taper, teardrop M3 bore, and 45-deg nut-slot gables."""
    bevels = []
    # 1) Cheek balconies along servo cage: Y = +-13.75 .. +-19.0 at Z_cad = 46.5 along X = -72.0 .. -18.25
    for sy in (-1, 1):
        y_in = sy * 13.70
        y_out = sy * 19.0
        pts_yz = [(y_in, 46.45), (y_out, 46.45), (y_in, 46.45 + 5.30)]
        face = bd.Polygon(*pts_yz, align=None)
        with bd.BuildPart() as bp:
            with bd.BuildSketch(bd.Plane.YZ.offset(-72.0)):
                bd.insert(face)
            bd.extrude(amount=53.80)
        bevels.append(bp.part)

    # 1b) Flush back extension on top_plate (X=-76.75..-76.0, Y=-13.75..+13.75, Z=78.5..83.0) to eliminate 0.75 mm overhang step
    bevels.append(
        bd.Box(0.80, 27.5, 4.5, align=(bd.Align.MIN, bd.Align.CENTER, bd.Align.MIN)).moved(
            bd.Location((-76.75, 0.0, 78.5))
        )
    )

    # 2) Short 45-deg web ramp: starts at the wall (X=-18.30) at Z=51.75 (your N2 height) and meets the web top at X=-13.0,
    #    leaving X=-13..+2 free above the web for the middle connector (no ramp there)
    web_pts = [(-18.30, 46.45), (-13.0, 46.45), (-18.30, 51.75)]
    bevels.append(OB._extrude_xz_poly(web_pts, -13.75, 13.75))
    for sy in (-1, 1):
        y_in = sy * 13.75
        y_out = sy * 19.0
        # Clean straight 45-deg cheek prism continuing X=-18.30..+2.0 (self-supporting 45-deg slope in YZ)
        face = bd.Polygon(*[(y_in, 46.45), (y_out, 46.45), (y_in, 46.45 + 5.25)], align=None)
        with bd.BuildPart() as side_ramp:
            with bd.BuildSketch(bd.Plane.YZ.offset(-18.30)):
                bd.insert(face)
            bd.extrude(amount=20.30)
        bevels.append(side_ramp.part)

    # 3) Column side tabs at (0, +-10, Z=28..33): 3D >=45-deg lofted corbel sloping all the way down to Z_cad=46.5
    #    inside the r=12 axle column so there is no floating flat face at Z_cad=42.45
    for sy in (-1, 1):
        with bd.BuildPart() as bp:
            with bd.BuildSketch(bd.Plane.XY.offset(32.95)):
                with bd.Locations((0.0, sy * 10.0)):
                    bd.Rectangle(16.0, 11.0)
            with bd.BuildSketch(bd.Plane.XY.offset(46.50)):
                with bd.Locations((-1.0, sy * 2.5)):
                    bd.Rectangle(6.0, 5.0)
            bd.loft()
        bevels.append(bp.part)

    # 4) Inverted 45-deg teardrop on M3 cross-bolt hole (-55, Y, 32.0) so peak points UP when printed top-down
    r = 1.65
    s = r * 0.7071
    td_pts = [(-55.0 - s, 32.0 - s + 0.05), (-55.0, 32.0 - r * 1.414), (-55.0 + s, 32.0 - s + 0.05)]
    td = OB._extrude_xz_poly(td_pts, -20.0, 20.0)

    out = p04_raw
    for b in bevels:
        out = out + b

    # 4b) Self-supporting 45-deg V-groove cut into the flat web top (Z_cad=46.45) between the cheeks, X=-18.25..+4.0:
    #     replaces the 27.5 mm wide flat ceiling (tree-support landing) with two 45-deg planes; the r=12 axle column is kept intact
    with bd.BuildPart() as vg:
        with bd.BuildSketch(bd.Plane.YZ.offset(-18.25)):
            bd.insert(bd.Polygon(*[(-13.75, 46.50), (13.75, 46.50), (0.0, 46.50 - 13.75)], align=None))
        bd.extrude(amount=22.25)
    column = bd.Cylinder(12.0, 40.0, align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN)).moved(
        bd.Location((0.0, 0.0, 26.0))
    )
    out = out - (vg.part - column)

    # 5) Subtractive 45-deg cone taper on M8 axle column end (Z=53.5..59.5: r=12.0 -> r=6.0)
    cone_cut_pts = [(6.0, 59.6), (12.2, 59.6), (12.2, 53.3)]
    with bd.BuildPart() as cc:
        with bd.BuildSketch(bd.Plane.XZ):
            with bd.BuildLine():
                bd.Polyline(*cone_cut_pts, cone_cut_pts[0])
            bd.make_face()
        bd.revolve(axis=bd.Axis.Z)
    axle_bore = bd.Cylinder(4.05, 65.0, align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN)).moved(
        bd.Location((0.0, 0.0, 26.0))
    )
    out = out - td - cc.part - axle_bore

    # 6) 45-deg gable roofs on the 4x M4 side-entry captive nut slots (Z_cad=74.0 -> Z=70.35 when printed top-down)
    mount_w = 27.5
    for sx in (-1, 1):
        cx = -32.0 + sx * 30.0
        gable_pts = [(cx - 3.65, 74.05), (cx, 74.05 - 3.65), (cx + 3.65, 74.05)]
        for sy in (-1, 1):
            cy = sy * 12.0
            y_in = cy - sy * 4.4
            y_out = sy * (mount_w / 2.0 + 0.5)
            y0_s, y1_s = min(y_in, y_out), max(y_in, y_out)
            out = out - OB._extrude_xz_poly(gable_pts, y0_s, y1_s)

    # 7) 45-deg gable roof on rear servo wire-boot slot (X=-77.8..-65.8, Y=-4.5..+4.5, Z_cad=59.5 -> 55.0)
    wire_pts = [(-4.55, 59.55), (0.0, 59.55 - 4.55), (4.55, 59.55)]
    wire_face = bd.Polygon(*wire_pts, align=None)
    with bd.BuildPart() as wg:
        with bd.BuildSketch(bd.Plane.YZ.offset(-78.0)):
            bd.insert(wire_face)
        bd.extrude(amount=12.5)
    return out - wg.part


def build_r42_optimized(r42_raw: bd.Part) -> bd.Part:
    """R42-OPT: Flat-bottomed cuboid base (Z=132..154), full rear clevis wall, 45-deg U-slot fills & M4 teardrops."""
    x_flange = -(OB.COL_W / 2 + 6.5)  # -26.5
    bx0, bx1 = -132.5, -51.5
    by0, by1 = -168.0, -122.0
    bz0 = 154.0

    # 1) Complete the incomplete rear lip + fill the 15-deg tri_gusset into a flat-bottomed cuboid on Z=132.0
    rear_ext = OB._box(-51.5, x_flange - 0.15, -145.45, -139.0, OB.BODY_Z0 + 4.0, 175.2)
    cuboid_base = OB._box(bx0, -45.5, by0, by1, OB.BODY_Z0 + 4.0, bz0 + 1.0)

    # 2) Internal pointed 45-deg gable peak inside U-slot ceiling (apex Y=-154.80, Z=222.20) & battery pocket floor (Z=157.5)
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
    fill_left = OB._extrude_xz_poly([(bx0 + 6.45, bz0 + 3.45), (bx0 + 12.5, bz0 + 3.45), (bx0 + 6.45, bz0 + 9.5)], by0 + 3.2, by1 - 3.2)
    fill_right = OB._extrude_xz_poly([(bx1 - 6.45, bz0 + 3.45), (bx1 - 12.5, bz0 + 3.45), (bx1 - 6.45, bz0 + 9.5)], by0 + 3.2, by1 - 3.2)

    part = r42_raw + rear_ext + cuboid_base + bp1.part + bp2.part + fill_left + fill_right

    # 3) Cut M4 wing bolt bores cleanly through the completed rear wall with 45-deg teardrops
    for bx in OB.BODY_WING_BOLTS_X:
        for zp in OB.BODY_SIDE_BOLTS_Z:
            part = part - _teardrop_y(2.25, -180.0, -135.0, -bx, zp)
    return part


def build_r58_optimized(r58_raw: bd.Part) -> bd.Part:
    """R58-OPT: Inverted 45-deg teardrops on the 2x M3 front-apron bores (X=155, 205; Z=173)."""
    part = r58_raw
    r = 1.65
    s = r * 0.7071
    for mx in (155.0, 205.0):
        td_pts = [(mx - s, 173.0 - s + 0.05), (mx, 173.0 - r * 1.414), (mx + s, 173.0 - s + 0.05)]
        part = part - OB._extrude_xz_poly(td_pts, -71.5, -65.5)
    return part


def build_r44_optimized(r44_raw: bd.Part, others: dict | None = None) -> bd.Part:
    """R44-FK-OPT: flush self-supporting reinforcement (user spec sheet 2026-11-21).
    Underside stays co-planar (flat on the bed). Every waffle pocket gets straight X-diagonal ribs corner to corner,
    flush with the bottom, rising exactly to the ceiling above them (exact ceiling outlines from the CAD's downward
    faces). Anything a rib must not touch - holes, bores, boss clearance rings, ceiling openings, neighbouring parts -
    is wrapped by a COLLAR (a rib-width ring RIB_CLEAR mm away from it); ribs end on the collar, so every joint is
    closed and nothing dangles. Pocket ceilings become short triangular spans carried by tear-off supports.
    M3 side bores stay perfect circles (no teardrops)."""
    import tempfile
    import trimesh
    from shapely.geometry import LineString, Polygon
    from shapely.ops import unary_union

    RIB_W, RIB_CLEAR, Z_BED = 2.4, 1.5, OB.TRAY_RIB_Z0

    def to_mesh(shape):
        tmp = tempfile.mktemp(suffix=".stl")
        bd.export_stl(shape, tmp, tolerance=0.015, angular_tolerance=0.12)
        mm = trimesh.load(tmp, force="mesh"); os.remove(tmp)
        return mm

    def polys_at(mm, z):
        sec = mm.section(plane_origin=[0, 0, z], plane_normal=[0, 0, 1])
        if sec is None:
            return []
        p2, T = sec.to_2D()
        w = lambda c: trimesh.transform_points(np.c_[np.array(c), np.zeros(len(c))], T)[:, :2]
        return [Polygon(w(pf.exterior.coords), [w(h.coords) for h in pf.interiors]) for pf in p2.polygons_full]

    def clean(g, r=0.1):
        return g.buffer(-r, join_style=2).buffer(r, join_style=2)

    m = to_mesh(r44_raw)
    z_top = float(m.bounds[1][2])
    base = max(polys_at(m, Z_BED + 0.5), key=lambda p: p.area)
    pockets = [Polygon(h) for h in base.interiors if Polygon(h).area >= 300.0]
    pocket_all = unary_union(pockets)

    # exact ceilings: downward faces of the part above the bed, grouped by height -> {z: footprint polygon}
    fn = m.face_normals; fc = m.triangles_center
    down = (fn[:, 2] < -0.99) & (fc[:, 2] > Z_BED + 0.1) & (fc[:, 2] < z_top - 0.1)
    ceil = {}
    for zc in np.unique(np.round(fc[down, 2], 2)):
        tri = m.triangles[down & (np.abs(fc[:, 2] - zc) < 0.006)]
        reg = clean(unary_union([Polygon(t[:, :2]).buffer(0.001) for t in tri]), 0.02).intersection(pocket_all)
        if reg.area > 0.05:
            ceil[float(zc)] = reg
    # a spot belongs only to its FIRST ceiling above the bed (a higher underside stacked over a lower one - e.g. a
    # trench roof over the sewer bed - must never let a rib rise through the lower one)
    lower = None
    for zc in sorted(ceil):
        reg = ceil[zc] if lower is None else ceil[zc].difference(lower)
        lower = ceil[zc] if lower is None else lower.union(ceil[zc])
        ceil[zc] = reg
    ceil = {z: g for z, g in ceil.items() if g.area > 0.05}
    covered = unary_union(list(ceil.values()))

    # things ribs must never touch (2D, RIB_CLEAR around them)
    avoid = []
    for z in np.arange(Z_BED + 0.5, z_top - 0.2, 0.5):                    # holes / bores / clearance rings
        for pl in polys_at(m, float(z)):
            avoid += [Polygon(h) for h in pl.interiors if Polygon(h).area < 150.0]
    avoid.append(pocket_all.difference(covered.buffer(0.05)))              # pocket areas with no ceiling (openings)
    bb = r44_raw.bounding_box()
    for _k, o in (others or {}).items():                                   # neighbouring parts inside the pockets
        if not isinstance(o, bd.Shape):
            continue
        ob = o.bounding_box()
        if ob.min.X > bb.max.X or ob.max.X < bb.min.X or ob.min.Y > bb.max.Y or ob.max.Y < bb.min.Y \
                or ob.min.Z > z_top or ob.max.Z < Z_BED:
            continue
        om = to_mesh(o)
        for z in np.arange(max(Z_BED + 0.2, om.bounds[0][2] + 0.05), min(z_top, om.bounds[1][2]), 0.5):
            avoid += [p.intersection(pocket_all) for p in polys_at(om, float(z))]
    avoid = unary_union([g for g in avoid if not g.is_empty]).buffer(RIB_CLEAR)

    # rib layout per pocket: X diagonals + collars around whatever they would cross
    layout = []
    for P in pockets:
        x0, y0, x1, y1 = P.bounds
        Pw = P.buffer(0.6, join_style=2)                                   # 0.6 mm into the walls -> fused
        strips = []
        for a_, b_ in (((x0, y0), (x1, y1)), ((x0, y1), (x1, y0))):
            d = np.subtract(b_, a_); d = d / np.linalg.norm(d) * 3.0
            strips.append(LineString([tuple(np.subtract(a_, d)), tuple(np.add(b_, d))]).buffer(RIB_W / 2, cap_style=2))
        strips = unary_union(strips).intersection(Pw)
        hit = avoid.intersection(Pw)
        collars = []
        for k in getattr(hit, "geoms", [hit]):
            if not k.is_empty and k.intersects(strips):
                collars.append(k.buffer(RIB_W, join_style=1).difference(k))
        net = clean(unary_union([strips] + collars).intersection(Pw).difference(avoid))
        # keep only pieces anchored to the pocket wall (directly or through a collar)
        wall_band = Pw.difference(P.buffer(-0.05))
        for g in getattr(net, "geoms", [net]):
            if g.is_empty or g.area < 2.0 or not g.intersects(wall_band):
                continue
            layout.append(g)
    layout = unary_union(layout)

    # 3D: each part of the layout rises exactly to the ceiling above it; the 0.6 mm wall overlap rises with it,
    # but only into wall that is solid all the way up (a low pad / step with air above is not a wall)
    levels = sorted(ceil)
    if not levels or not pockets:
        build_r44_optimized.last_ribs = None
        return r44_raw
    hollow = []
    for z in np.arange(Z_BED + 0.5, max(levels) + 0.6, 0.25):
        mat = unary_union(polys_at(m, float(z)))
        hollow.append(base.difference(mat))
    not_wall = unary_union([g for g in hollow if not g.is_empty]).buffer(0.05)
    rib = None
    for zc in levels:
        reg = ceil[zc].union(ceil[zc].buffer(0.7, join_style=2).difference(pocket_all).difference(not_wall))
        piece = clean(layout.intersection(reg), 0.05)
        for g in getattr(piece, "geoms", [piece]):
            if g.is_empty or g.area < 0.3 or g.geom_type != "Polygon":
                continue
            t = OB._extrude_xy_poly(list(g.exterior.coords)[:-1], Z_BED, zc + 0.3)   # 0.3 into the ceiling slab
            for h in g.interiors:
                t = t - OB._extrude_xy_poly(list(h.coords)[:-1], Z_BED - 0.1, zc + 0.5)
            rib = t if rib is None else rib + t
    if rib is None:
        return r44_raw
    for _k, o in (others or {}).items():                                   # safety: never touch a neighbour
        if isinstance(o, bd.Shape):
            ob = o.bounding_box(); rb = rib.bounding_box()
            if not (ob.min.X > rb.max.X or ob.max.X < rb.min.X or ob.min.Y > rb.max.Y or ob.max.Y < rb.min.Y
                    or ob.min.Z > rb.max.Z or ob.max.Z < rb.min.Z):
                rib = rib - o
    keep_sol = [sol for sol in rib.solids() if sol.volume > 2.0]
    build_r44_optimized.last_ribs = bd.Compound(keep_sol) if keep_sol else None
    part = r44_raw
    for sol in keep_sol:
        part = part + sol
    return part


def r44_mesh(r44_raw: bd.Part, ribs) -> "trimesh.Trimesh":
    """Watertight R44-FK mesh: raw part + ribs joined by manifold3d (OCC's fuse leaves tessellation seams where
    ribs meet existing faces; the manifold union is closed by construction)."""
    import tempfile
    import trimesh

    def to_mesh(shape):
        tmp = tempfile.mktemp(suffix=".stl")
        bd.export_stl(shape, tmp, tolerance=0.015, angular_tolerance=0.12)
        mm = trimesh.load(tmp, force="mesh"); os.remove(tmp)
        return mm
    base = to_mesh(r44_raw)
    if ribs is None:
        return base
    parts = [base] + [to_mesh(s) for s in ribs.solids()]
    parts = [q for q in parts if q.is_volume]
    return trimesh.boolean.union(parts, engine="manifold")


def main():
    os.makedirs(BEFORE_DIR, exist_ok=True)
    os.makedirs(AFTER_DIR, exist_ok=True)
    os.makedirs(SUPP_DIR, exist_ok=True)

    # Copy exact original STLs into BEFORE_DIR (zero edits to original folders!)
    orig_map = {
        "R41": os.path.join(ROOT, "models/components/option1_body/opt1_body_tray_boom_R41.stl"),
        "R40": os.path.join(ROOT, "models/components/option1_body/opt1_body_column_collar_R40.stl"),
        "R46B": os.path.join(ROOT, "models/components/objects_compartment/R46B_fork_rear_cradle_B01.stl"),
        "P01": os.path.join(ROOT, "models/components/t_slot_option1/opt1_carriage_pod_40t.stl"),
    }
    for k, src in orig_map.items():
        shutil.copy2(src, os.path.join(BEFORE_DIR, f"{k}.stl"))

    # Build fresh optimized duplicates into AFTER_DIR
    r40_raw, _ = OB.build_body_column_collar()
    r41_raw, _, _, _ = OB.build_tray_boom_and_loadcell()
    r42_raw, _, _ = OB.build_battery_pod()
    fork_parts = OC.build_objects_base_and_forklift()
    r46b_raw = fork_parts["fork_rear_cradle"]
    r58_raw = fork_parts["fork_bay_cover"]
    o1_parts = O1.build_assembled_parts()
    p01_raw = o1_parts["carriage_pod"]
    p04_raw = o1_parts["body_mount"]

    # R40, R41, R42, P01 DfAM edits are now ported directly into canonical cad/ scripts (Stage 15 == 8905 100%!)
    after_shapes = {
        "R41": r41_raw,
        "R40": r40_raw,
        "R42": r42_raw,
        "R46B": build_r46b_optimized(r46b_raw),
        "R58": r58_raw,
        **({"R44-FK": build_r44_optimized(fork_parts["tray_deck"], {k: v for k, v in fork_parts.items() if k != "tray_deck"})}
           if len(fork_parts["tray_deck"].solids()) > 0 else {}),
        "P01": p01_raw,
        "P04": build_p04_optimized(p04_raw),
    }

    ap = argparse.ArgumentParser()
    ap.add_argument("--only", help="Comma-separated part IDs to slice (e.g. R41,P01)")
    ap.add_argument("--workers", type=int, default=4, help="Parallel OrcaSlicer workers")
    ap.add_argument("--force", action="store_true", help="Re-slice even if support STLs already exist")
    args = ap.parse_args()

    only_set = set(x.strip() for x in args.only.split(",") if x.strip()) if args.only else None
    existing = {}
    if os.path.exists(META_PATH):
        with open(META_PATH, "r", encoding="utf-8") as f:
            existing = json.load(f)

    # Copy untouched baseline STLs into before/ and baseline-copy unoptimized ones into after/
    for pid, _name, _grp, rel_path in ALL_PARTS:
        if only_set and pid not in only_set:
            continue
        src = os.path.join(ROOT, rel_path)
        b_stl = os.path.join(BEFORE_DIR, f"{pid}.stl")
        shutil.copy2(src, b_stl)
        if pid not in after_shapes:
            shutil.copy2(b_stl, os.path.join(AFTER_DIR, f"{pid}.stl"))

    for k, sh in after_shapes.items():
        if only_set and k not in only_set:
            continue
        sols = len(sh.solids())
        assert sols == 1, f"{k} expected 1 solid, got {sols}"
        if k == "R44-FK" and getattr(build_r44_optimized, "last_ribs", None) is not None:
            r44_mesh(fork_parts["tray_deck"], build_r44_optimized.last_ribs).export(os.path.join(AFTER_DIR, f"{k}.stl"))
            continue
        bd.export_stl(sh, os.path.join(AFTER_DIR, f"{k}.stl"), tolerance=0.015, angular_tolerance=0.12)

    metrics = dict(existing) if only_set else {}
    targets = [p for p in ALL_PARTS if not only_set or p[0] in only_set]

    def process_part(item, tmp_root):
        pid, pname, grp, _rel = item
        is_dfam = pid in after_shapes
        b_stl = os.path.join(BEFORE_DIR, f"{pid}.stl")
        a_stl = os.path.join(AFTER_DIR, f"{pid}.stl")
        bt = os.path.join(SUPP_DIR, f"{pid}_before_tree.stl")
        bn = os.path.join(SUPP_DIR, f"{pid}_before_normal.stl")
        at = os.path.join(SUPP_DIR, f"{pid}_after_tree.stl")
        an = os.path.join(SUPP_DIR, f"{pid}_after_normal.stl")

        if pid in {"R44-FK", "P01"}:
            reoriented, orient_label = False, "Optimal (0°)"
        else:
            reoriented, orient_label = _auto_orient_stl(a_stl, a_stl)
        is_opt = is_dfam or reoriented

        mb = measure_overhang(b_stl)
        ma = measure_overhang(a_stl)

        if not args.force and pid in existing and os.path.exists(bt) and os.path.exists(bn) and "before_orca" in existing[pid]:
            sb = existing[pid]["before_orca"]
        else:
            sb = generate_support_previews(b_stl, bt, bn, tmp_root)

        if is_opt:
            if not args.force and not reoriented and pid in existing and os.path.exists(at) and os.path.exists(an) and os.path.getmtime(at) >= os.path.getmtime(a_stl) and "after_orca" in existing[pid]:
                sa = existing[pid]["after_orca"]
            else:
                try:
                    sa = generate_support_previews(a_stl, at, an, tmp_root)
                except Exception as exc:
                    print(f"[warn] {pid} reoriented slice failed ({exc}); reverting to baseline orientation")
                    shutil.copy2(b_stl, a_stl)
                    shutil.copy2(bt, at)
                    shutil.copy2(bn, an)
                    sa = sb
                    ma = mb
                    reoriented = False
                    is_opt = is_dfam
                    orient_label = "Optimal (0°)"
        else:
            shutil.copy2(bt, at)
            shutil.copy2(bn, an)
            sa = sb

        red = 100.0 * (mb["overhang_mm2"] - ma["overhang_mm2"]) / max(mb["overhang_mm2"], 1e-6)
        return pid, {
            "name": pname,
            "group": grp,
            "optimized": is_opt,
            "dfam": is_dfam,
            "reoriented": reoriented,
            "orient": orient_label,
            "before_ov_mm2": mb["overhang_mm2"],
            "after_ov_mm2": ma["overhang_mm2"],
            "reduction_pct": round(red, 1),
            "solids": 1,
            "before_orca": sb,
            "after_orca": sa,
        }

    print(f"{'Part':8s} | {'Grp':8s} | {'Before Ov':10s} | {'After Ov':10s} | {'Red.':6s} | {'Tree Supp (B->A)':18s}")
    print("-" * 78)
    with tempfile.TemporaryDirectory(prefix="orca_racklift_") as tmp_root:
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            futs = {pool.submit(process_part, item, tmp_root): item[0] for item in targets}
            results = {}
            for fut in as_completed(futs):
                pid, rec = fut.result()
                results[pid] = rec
                tb = rec["before_orca"]["tree"]["support_g"]
                ta = rec["after_orca"]["tree"]["support_g"]
                tag = "*" if rec["optimized"] else " "
                print(f"{pid:7s}{tag}| {rec['group']:8s} | {rec['before_ov_mm2']:6.0f} mm2 | {rec['after_ov_mm2']:6.0f} mm2 | {rec['reduction_pct']:5.1f}% | {tb:5.2f}g -> {ta:5.2f}g")
        for pid, _n, _g, _r in targets:
            metrics[pid] = results[pid]

    with open(META_PATH, "w", encoding="utf-8") as f:
        json.dump(metrics, f, indent=2)
    print(f"Saved metrics ({len(metrics)} parts) -> {META_PATH}")


if __name__ == "__main__":
    main()
