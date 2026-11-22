"""Generate tear-off supports for every part where Orca's tree support is needed, and verify them.

Per part:
  1. tear-off supports at every place Orca's tree touches the part (tear_supports.build); round holes that were
     converted from teardrops keep their fin inserts (teardrops.insert_solid) instead
  2. slice part + tear-offs with supports OFF  -> grams of tear-off support
  3. slice part + tear-offs with Orca tree ON  -> what the algorithm still adds on top ("residual", shown orange)
  4. save <part>_after_tearoff.stl / _after_residual.stl, metrics["tearoff"], feature registry, print 3MF
Usage:  python support_opt/tearoff_batch.py [PART ...]
"""
import json, os, sys, shutil, tempfile, subprocess, traceback
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path[:0] = [ROOT, HERE]
import numpy as np, trimesh
import tear_supports as ts, teardrops as td, view_compare as vc, optimize_parts as op

MESH = os.path.join(HERE, "meshes"); SUP = os.path.join(MESH, "supports")
HOLES = json.load(open(os.path.join(MESH, "features", "round_holes_inventory.json")))


def slice_plain(stl, efc="0.15"):
    stl = os.path.abspath(stl)
    if op._needs_rot45(stl):                                             # long parts only fit the bed at 45 deg
        r45 = tempfile.mktemp(suffix="_rot45.stl"); op._rotate_stl_z(stl, r45, 45.0)
        try:
            return slice_plain_raw(r45, efc)
        finally:
            os.remove(r45)
    return slice_plain_raw(stl, efc)


def slice_plain_raw(stl, efc="0.15"):
    w = tempfile.mkdtemp(prefix="orca_ns_"); d = os.path.join(w, "dd"); os.makedirs(os.path.join(d, "system"))
    mj, pj = os.path.join(w, "m.json"), os.path.join(w, "p.json")
    json.dump({"type": "machine", "name": "Ender6", "from": "User", "version": "2.5.1", "printable_area": ["0x0", "250x0", "250x250", "0x250"],
               "printable_height": "400", "use_relative_e_distances": "0"}, open(mj, "w"))
    json.dump({"type": "process", "name": "Ender6_020", "from": "User", "version": "2.5.1", "enable_support": "0", "layer_height": "0.2",
               "sparse_infill_density": "25%", "wall_loops": "3", "elefant_foot_compensation": efc, "brim_type": "auto_brim", "brim_width": "6"},
              open(pj, "w"))
    try:
        r = subprocess.run([op.ORCA_BIN, "--datadir", d, "--slice", "0", "--export-statistics", "--outputdir", w,
                            "--load-settings", f"{mj};{pj}", stl], cwd=w, capture_output=True, text=True)
        if r.returncode:
            raise RuntimeError((r.stderr or r.stdout)[-400:])
        s = json.load(open(os.path.join(w, "plate_1.statistics.json")))["summary"]
        return float(s["filaments"][0]["weight"])
    finally:
        shutil.rmtree(w, ignore_errors=True)


def slice_3mf_supports_on(path3mf):
    """Slice a print 3MF the way the user would: Orca tree support ON (build plate only). Returns (total_g, support_g)."""
    w = tempfile.mkdtemp(prefix="orca_3mf_"); d = os.path.join(w, "dd"); os.makedirs(os.path.join(d, "system"))
    mj, pj = os.path.join(w, "m.json"), os.path.join(w, "p.json")
    json.dump({"type": "machine", "name": "Ender6", "from": "User", "version": "2.5.1", "printable_area": ["0x0", "250x0", "250x250", "0x250"],
               "printable_height": "400", "use_relative_e_distances": "0"}, open(mj, "w"))
    json.dump({"type": "process", "name": "Ender6_020", "from": "User", "version": "2.5.1", "enable_support": "1", "support_type": "tree(auto)",
               "support_on_build_plate_only": "1", "layer_height": "0.2", "sparse_infill_density": "25%", "wall_loops": "3",
               "brim_type": "auto_brim"}, open(pj, "w"))
    try:
        r = subprocess.run([op.ORCA_BIN, "--datadir", d, "--slice", "0", "--export-statistics", "--outputdir", w,
                            "--load-settings", f"{mj};{pj}", path3mf], cwd=w, capture_output=True, text=True)
        if r.returncode:
            raise RuntimeError((r.stderr or r.stdout)[-300:])
        f = json.load(open(os.path.join(w, "plate_1.statistics.json")))["summary"]["filaments"][0]
        return round(float(f["weight"]), 2), round(float(f["support"]["weight"]), 2)
    finally:
        shutil.rmtree(w, ignore_errors=True)


def in_holes(part):
    holes = HOLES.get(part) or []
    def frac(pts):
        hit = np.zeros(len(pts), bool)
        for h in holes:
            ax, pe, c0 = np.array(h["axis"]), np.array(h["perp"]), np.array(h["centre_mid"])
            hit |= (np.abs((pts - c0) @ ax) <= h["length"] / 2 + 0.5) & (np.hypot((pts - c0) @ pe, pts[:, 2] - c0[2]) <= h["r"] + 0.3)
        return hit.mean() if len(pts) else 0.0
    return frac


def _is_bridge(pm, p):
    """Is the underside point p (x, y, z) a bridge: part material just below its height on both sides along X or Y
    within tear_vox.BRIDGE_MAX?"""
    import tear_vox
    half = tear_vox.BRIDGE_MAX
    z = p[2] - 0.3
    for d in (np.array([1.0, 0, 0]), np.array([0, 1.0, 0])):
        hits = []
        for sgn in (1, -1):
            o = np.array([[p[0], p[1], z]])
            loc, _, _ = pm.ray.intersects_location(o, (sgn * d)[None, :], multiple_hits=False)
            hits.append(np.linalg.norm(loc[0, :2] - p[:2]) if len(loc) else np.inf)
        if hits[0] + hits[1] <= half:
            return True
    return False


def _too_low(pm, p):
    """Free height under the underside point p (to the part below or the bed) is too small for a tear-off of
    tear_vox.MIN_HEIGHT plus its top gap and foot gap -> nothing grippable fits there."""
    import tear_vox
    loc, _, _ = pm.ray.intersects_location(np.array([[p[0], p[1], p[2] - 0.05]]), np.array([[0, 0, -1.0]]), multiple_hits=False)
    below = loc[0, 2] if len(loc) else pm.bounds[0, 2]
    gaps = tear_vox.GAP_LAYERS * tear_vox.LAYER + (tear_vox.FOOT_GAP_LAYERS * tear_vox.LAYER if len(loc) else 0.0)
    return (p[2] - below) < tear_vox.MIN_HEIGHT + gaps


def _uncovered_tips(pm, res, tear):
    """Tree tips (from an Orca support mesh) that touch the part where no tear-off wall top is right under them."""
    from scipy.spatial import cKDTree
    tips = ts.slicer_contacts(pm, res)
    if len(tips) == 0 or tear is None:
        return tips
    # strict: a tear-off top within 2.5 mm sideways AND 0..1 mm below the tip (edges / corners cannot bridge
    # from one side, so "somewhere within 6 mm" is not support)
    import tear_vox
    tv = tear.vertices
    tree_xy = cKDTree(tv[:, :2])
    span = tear_vox.CELL + 0.6                                          # max bridge between walls
    out = []
    for p in tips:
        idx = tree_xy.query_ball_point(p[:2], 2.5)
        ok = any(-0.1 <= p[2] - tv[j, 2] <= 1.0 for j in idx)
        if not ok:
            # bridged: tear-off wall tops on all four sides within one grid cell (the part spans the open cell)
            near = np.array(tree_xy.query_ball_point(p[:2], span))
            if len(near):
                q = tv[near]; q = q[(p[2] - q[:, 2] >= -0.1) & (p[2] - q[:, 2] <= 1.0)]
                d = q[:, :2] - p[:2]
                bx, by = np.abs(d[:, 1]) <= 0.6, np.abs(d[:, 0]) <= 0.6
                ok = (bx & (d[:, 0] > 0)).any() and (bx & (d[:, 0] < 0)).any() and \
                     (by & (d[:, 1] > 0)).any() and (by & (d[:, 1] < 0)).any()
        if not ok and _is_bridge(pm, p):
            ok = True                                                    # short span anchored both sides: bridges
        if not ok and _too_low(pm, p):
            ok = True                                                    # no room for a >= MIN_HEIGHT tear-off
        if not ok:
            out.append(p)
    return np.array(out).reshape(-1, 3)


def run(part, max_rounds=6):
    m = vc._load_metrics(); rec = m.get(part, {})
    orca = (rec.get("after_orca") or {}).get("tree", {}).get("support_g", 0) or 0
    after = os.path.join(MESH, "after", part + ".stl"); tree_f = os.path.join(SUP, f"{part}_after_tree.stl")
    if orca <= 0 or not os.path.isfile(tree_f):
        return {"part": part, "skipped": f"Orca tree support {orca} g"}
    pm = trimesh.load(after, force="mesh")
    import tear_vox as tv
    forced = np.zeros((0, 3))
    tear, vinfo = tv.build(pm)                                        # slicer-style layer analysis
    zones, nh, pins = 0, 0, vinfo.get("pins", 0)
    rounds, left_tips, tmpd = [], None, tempfile.mkdtemp(prefix="tearbatch_")
    try:
        # rounds: Orca tree support ON over part + tear-offs -> tips it still needs -> force support there, rebuild
        for k in range(1, max_rounds + 1):
            comb = os.path.join(tmpd, f"{part}_r{k}.stl")
            trimesh.util.concatenate([pm] + ([tear] if tear is not None else [])).export(comb)
            res_stl = os.path.join(tmpd, f"res_r{k}.stl")
            try:
                r = op._orca_slice(comb, "tree(auto)", res_stl, tmpd)
            except RuntimeError as e:                                    # Orca can choke on the combined mesh
                rounds.append({"round": k, "error": str(e)[-120:]}); break
            tips = _uncovered_tips(pm, trimesh.load(res_stl, force="mesh"), tear) if (os.path.isfile(res_stl) and r["tris"] > 0) else np.zeros((0, 3))
            rounds.append({"round": k, "orca_tree_g": r["support_g"], "missed_spots": int(len(tips))})
            left_tips = tips
            if len(tips) == 0:
                break
            forced = np.vstack([forced, tips])
            new_tear, vinfo = tv.build(pm, extra_points=forced)
            if new_tear is None:
                rounds[-1]["note"] = "could not build support at the remaining spots"
                break
            tear = new_tear; pins = vinfo.get("pins", 0)
        if tear is None:
            return {"part": part, "skipped": "no tear-off zones could be built", "rounds": rounds}
        try:                                                             # diagnostic only - must never kill a part
            u = trimesh.boolean.union([tear], engine="manifold"); i = trimesh.boolean.intersection([u, pm], engine="manifold")
            overlap = 0.0 if i.is_empty else float(i.volume)
        except Exception:
            overlap = -1.0
        tf = os.path.join(tmpd, "tear.stl"); tear.export(tf)
        comb = os.path.join(tmpd, f"{part}_with_tearoff.stl"); trimesh.util.concatenate([pm, tear]).export(comb)
        g_part = slice_plain(after)
        try:
            g_comb = slice_plain(comb)
        except RuntimeError:                                             # weighing must never kill a part
            try:
                g_comb = g_part + (slice_plain(comb, efc="0") - slice_plain(after, efc="0"))
            except RuntimeError:
                g_comb = g_part + abs(float(tear.volume)) * 1.27e-3       # PETG 1.27 g/cm3, walls are solid
    finally:
        shutil.rmtree(tmpd, ignore_errors=True)
    tear_g = round(g_comb - g_part, 2)
    converged = bool(rounds) and rounds[-1].get("missed_spots", -1) == 0
    resf = os.path.join(SUP, f"{part}_after_residual.stl")
    if (tear_g > 1.5 * orca + 5.0) or (tear_g >= 0.9 * orca and not converged):   # far too costly / incomplete
        if os.path.isfile(resf):
            os.remove(resf)
        tv.preview(tear).export(os.path.join(SUP, f"{part}_after_tearoff.stl"))   # viewer only (light copy)
        info = {"rejected": f"tear-offs would need {tear_g} g vs Orca tree {round(orca, 2)} g{'' if converged else ' and still miss spots'} - keeping Orca tree support",
                "tear_g": tear_g, "orca_tree_g": round(orca, 2), "rounds": rounds, "saved": True}
        m = vc._load_metrics(); m.setdefault(part, {})["tearoff"] = info; vc._save_metrics(m)
        reg = vc._features(part); reg["removable"] = [e for e in reg.get("removable", []) if "tear" not in e["title"].lower()]
        vc._save_features(part, reg)
        return {"part": part, **info}
    tear.export(os.path.join(SUP, f"{part}_after_tearoff.stl"))
    if left_tips is not None and len(left_tips):                        # show only the spots still missed
        marks = [trimesh.creation.icosphere(subdivisions=1, radius=0.8).apply_translation(p) for p in left_tips[:400]]
        trimesh.util.concatenate(marks).export(resf)
    elif os.path.isfile(resf):
        os.remove(resf)
    info = {"tear_g": tear_g, "orca_tree_g": round(orca, 2), "converged": converged,
            "missed_spots_left": int(0 if left_tips is None else len(left_tips)), "rounds": rounds,
            "residual_uncovered_g": rounds[-1].get("orca_tree_g") if not converged else 0.0,
            "zones": zones, "hole_inserts": nh, "pins": pins, "overlap_mm3": round(overlap, 1)}
    m = vc._load_metrics(); m.setdefault(part, {})["tearoff"] = info; vc._save_metrics(m)
    reg = vc._features(part); reg["removable"] = [e for e in reg.get("removable", []) if "tear" not in e["title"].lower()]
    vc._save_features(part, reg)
    open_note = "" if converged else f" - {info['missed_spots_left']} spot(s) still open"
    vc.record_feature(part, "removable",
                      f"Tear-off supports: {zones} zones + {nh} hole inserts, refined in {len(rounds)} Orca round(s){open_note}",
                      details={"file": f"support_opt/meshes/supports/{part}_after_tearoff.stl", "sliced": info,
                               "print": "Orca supports OFF - tear-offs only",
                               "remove": "peel / pull off after printing; never part of models/"})
    try:
        src = vc._source_path(part)
        if src and os.path.isfile(src):
            _, R, t, fit = vc._fit_to_source(after, src)
            if fit["ok"]:
                p3, _ = vc.write_print_package(part, R, t, hybrid=False)      # print: tear-offs only, no trees
                info["print_3mf"] = True
                tot, sg = slice_3mf_supports_on(p3)                           # profile with trees ON: must add 0 g
                info["print_total_g"] = tot; info["orca_adds_when_printing_g"] = sg
                mm = vc._load_metrics(); mm[part]["tearoff"] = info; vc._save_metrics(mm)
    except Exception as e:
        info["print_3mf"] = f"skipped: {e}"
    tv.preview(tear).export(os.path.join(SUP, f"{part}_after_tearoff.stl"))   # viewer copy (full mesh is in the 3MF)
    return {"part": part, **info}


if __name__ == "__main__":
    parts = sys.argv[1:] or sorted(vc._load_metrics().keys())
    for p in parts:
        try:
            print(json.dumps(run(p)), flush=True)
        except Exception as e:
            print(json.dumps({"part": p, "error": repr(e)[:300]}), flush=True); traceback.print_exc()
