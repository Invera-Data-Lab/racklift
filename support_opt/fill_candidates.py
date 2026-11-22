"""Possible FILLS: turn tear-off braces into real part material (solid 45-deg gussets in the joints).

For each part:
  1. build the tear-offs (tear_vox) and take every 45-deg brace region it made;
  2. make a clean convex gusset from each region (planar faces), reaching up to the overhang and into the wall it
     leans on, never past the overhang edge;
  3. it must print without support itself (no face flatter than 45 deg from vertical facing down);
  4. collision test in the ASSEMBLY frame against every other part and all hardware the CAD scripts build
     (motors, rails, bearings, ...) - an overlap rejects it, < 0.3 mm clearance marks it "tight";
  5. passing gussets are recorded as "possible" features (never applied automatically) + one STL each in
     meshes/features/fill/<part>_F<n>.stl (print frame of the after-mesh).
Run on Modal:  modal run support_opt/modal_tearoff.py --script support_opt/fill_candidates.py \
                   --outputs support_opt/meshes/features/fill_results.tgz
"""
import os, sys, json, tarfile, tempfile
HERE = os.path.dirname(os.path.abspath(__file__)) if "__file__" in dir() else os.path.join(os.getcwd(), "support_opt")
ROOT = os.path.dirname(HERE)
sys.path[:0] = [ROOT, HERE, os.path.join(ROOT, "cad")]
import numpy as np, trimesh
from scipy import ndimage

PARTS = os.environ.get("FILL_PARTS", "P02 P04 P01 R50 R40 R42 R41 R46B R44-FK P03 P07B R56").split()
MIN_CELLS = 40          # brace regions smaller than this are not worth a gusset
CHUNK_MM = 8.0          # gusset = local joint: brace regions are split into blocks this size
MAX_FILL = 2000.0       # mm3 - bigger is not a joint fill
BLOAT = 2.5             # convex gusset may be at most this times its brace volume
LEDGE = 1.6             # mm - flat underside strip allowed next to the wall (prints as a ledge)
TIGHT = 0.3             # mm clearance to a neighbour below which the fill is marked "tight"


def _to_mesh(shape):
    import build123d as bd
    tmp = tempfile.mktemp(suffix=".stl")
    bd.export_stl(shape, tmp, tolerance=0.05, angular_tolerance=0.3)
    m = trimesh.load(tmp, force="mesh"); os.remove(tmp)
    return m


def environment():
    """Every solid the CAD scripts place in the assembly (printed parts + hardware), as meshes."""
    import build123d as bd
    import optimize_parts as op
    shapes = []

    def collect(name, v):
        if isinstance(v, bd.Shape):
            shapes.append((name, v))
        elif isinstance(v, dict):
            for k, x in v.items():
                collect(f"{name}.{k}", x)
        elif isinstance(v, (list, tuple)):
            for n, x in enumerate(v):
                collect(f"{name}[{n}]", x)
    for name, fn in (("pod", lambda: op.O1.build_assembled_parts()), ("fork", lambda: op.OC.build_objects_base_and_forklift()),
                     ("env", lambda: op.OB.build_reference_env()), ("collar", lambda: op.OB.build_body_column_collar()),
                     ("boom", lambda: op.OB.build_tray_boom_and_loadcell()), ("pod42", lambda: op.OB.build_battery_pod()),
                     ("tray", lambda: op.OB.build_tray_and_picker())):
        try:
            collect(name, fn())
        except Exception as e:
            print("  env builder", name, "failed:", repr(e)[:120])
    out = []
    for name, sh in shapes:
        try:
            m = _to_mesh(sh)
            if len(m.faces) and m.is_volume:
                out.append((name, m))
        except Exception:
            pass
    print(f"environment: {len(out)} solids")
    return out


def gussets(pm):
    import tear_vox as tv
    t, info = tv.build(pm)
    L = tv.LAST
    br, occ, near, xs, ys, zs = L["brace"], L["occ"], L["near"], L["xs"], L["ys"], L["zs"]
    # split brace regions into CHUNK_MM x CHUNK_MM blocks: a gusset is a local joint, not one hull round a whole part
    I, J = np.meshgrid(np.arange(br.shape[1]), np.arange(br.shape[2]), indexing="ij")
    nch = max(4, int(round(CHUNK_MM / tv.PITCH)))
    block = (I // nch) * 100000 + (J // nch)
    lab0, n0 = ndimage.label(br)
    res = []
    comps = []
    for c in range(1, n0 + 1):
        m = lab0 == c
        ids = np.unique(block[m.any(axis=0)])
        for b in ids:
            sub = m & (block == b)[None, :, :]
            l2, n2 = ndimage.label(sub)
            comps += [l2 == q for q in range(1, n2 + 1)]
    for comp in comps:
        if comp.sum() < MIN_CELLS:
            continue
        # reach the overhang (up through the gap) and the wall (sideways through the side gap), nothing else
        up = np.zeros_like(comp)
        for g in range(1, tv.GAP_LAYERS + 2):
            up[g:] |= comp[:-g]
        side = np.zeros_like(comp)
        for k in np.unique(np.nonzero(comp)[0]):
            side[k] = ndimage.binary_dilation(comp[k], iterations=tv.SIDE_GAP_CELLS + 1) & near[k]
        cells = comp | (up & ~occ) | (side & ~occ) | (up & occ) | (side & occ)
        k, i, j = np.nonzero(cells)
        h = np.array([tv.PITCH / 2, tv.PITCH / 2, tv.LAYER / 2])
        ctr = np.c_[xs[i], ys[j], zs[k]]
        pts = np.vstack([ctr + h * np.array(s) for s in np.array(np.meshgrid([-1, 1], [-1, 1], [-1, 1])).T.reshape(-1, 3)])
        try:
            hull = trimesh.convex.convex_hull(pts)
        except Exception:
            continue
        res.append((hull, float(comp.sum()) * tv.PITCH * tv.PITCH * tv.LAYER))
    return res, t


def main():
    import view_compare as vc
    env = environment()
    out_files = []
    fill_dir = os.path.join(HERE, "meshes", "features", "fill"); os.makedirs(fill_dir, exist_ok=True)
    for f in os.listdir(fill_dir):
        if f.split("_F")[0] in PARTS:
            os.remove(os.path.join(fill_dir, f))
    for part in PARTS:
        after = os.path.join(HERE, "meshes", "after", part + ".stl")
        src = vc._source_path(part)
        if not (os.path.isfile(after) and src and os.path.isfile(src)):
            print(part, "skip (no after/source)"); continue
        pm = trimesh.load(after, force="mesh")
        _, R, t, fit = vc._fit_to_source(after, src)
        S = trimesh.load(src, force="mesh")
        # neighbours: everything in the assembly except the part itself (identified by overlap with its source)
        nb = []
        for name, m in env:
            if not (np.all(m.bounds[0] <= S.bounds[1] + 5) and np.all(m.bounds[1] >= S.bounds[0] - 5)):
                continue
            try:
                inter = trimesh.boolean.intersection([m, S], engine="manifold")
                iv = 0 if inter.is_empty else inter.volume
            except Exception:
                iv = 0
            if iv > 0.5 * min(abs(m.volume), abs(S.volume)):
                continue                                                 # this IS the part (or a copy of it)
            nb.append((name, m))
        gs, tear = gussets(pm)
        reg = vc._features(part)
        reg["possible"] = []
        kept = 0
        pq = trimesh.proximity.ProximityQuery(pm)
        n = 0
        for g, brace_vol in gs:
            try:
                add = trimesh.boolean.difference([g, pm], engine="manifold")
            except Exception:
                continue
            if add.is_empty or add.volume < 2.0:
                continue
            if add.volume > MAX_FILL or add.volume > BLOAT * max(brace_vol, 1.0) + 20:
                continue                                                 # not a joint gusset (hull bridges open space)
            n += 1
            # self-supporting: downward faces flatter than 45 deg are only allowed as the narrow ledge growing out of
            # the wall (within LEDGE mm of the part)
            dn = (add.face_normals[:, 2] < -np.cos(np.radians(40))) & (add.triangles_center[:, 2] > pm.bounds[0, 2] + 0.3)
            flat_area = 0.0
            if dn.any():
                dist = np.abs(pq.signed_distance(add.triangles_center[dn]))
                flat_area = float(add.area_faces[dn][dist > LEDGE].sum())
            # into the assembly frame: source = R @ print + t
            addS = add.copy(); addS.vertices = add.vertices @ R.T + t
            hit, tight = [], []
            q = addS.sample(1500)
            for name, m in nb:
                if not (np.all(m.bounds[0] <= addS.bounds[1] + 1) and np.all(m.bounds[1] >= addS.bounds[0] - 1)):
                    continue
                try:
                    iv = trimesh.boolean.intersection([addS, m], engine="manifold")
                    if not iv.is_empty and iv.volume > 0.01:
                        hit.append((name, round(float(iv.volume), 2))); continue
                except Exception:
                    pass
                d = trimesh.proximity.ProximityQuery(m).signed_distance(q)
                if (-d).min() < TIGHT:
                    tight.append((name, round(float((-d).min()), 2)))
            ok = not hit and flat_area < 1.0
            info = {"volume_mm3": round(float(add.volume), 1), "grams": round(float(add.volume) * 1.27e-3, 2),
                    "self_supporting": flat_area < 1.0, "flat_down_area_mm2": round(flat_area, 1),
                    "collision": hit, "tight_clearance": tight,
                    "z_range": [round(float(add.bounds[0, 2]), 1), round(float(add.bounds[1, 2]), 1)]}
            status = "free" if ok else ("collides" if hit else "needs support")
            info["status"] = status
            info["color"] = "blue" if ok else "red"                      # viewer: blue = can be real material
            if n <= 4 or ok:
                print(f"{part} F{n}: {info['volume_mm3']} mm3 self-supp {info['self_supporting']} hits {[h[0] for h in hit][:3] or 'none'} -> {status}")
            kept += ok
            f = os.path.join(fill_dir, f"{part}_F{n}.stl"); add.export(f); out_files.append(f)
            what = {"free": "collision-free - can be real material", "collides": "COLLIDES with " + ", ".join(h[0] for h in hit),
                    "needs support": "would need support itself"}[status]
            reg["possible"].append({"id": f"F{n}", "title": f"Fill F{n}: solid 45-deg gusset ({info['volume_mm3']} mm3, {info['grams']} g) - {what}"
                                    + (" (tight clearance)" if ok and tight else ""),
                                    "details": {**info, "file": os.path.relpath(f, ROOT)}})
        vc._save_features(part, reg)
        out_files.append(os.path.join(HERE, "meshes", "features", f"{part}.json"))
        print(f"SUMMARY {part}: {len(reg['possible'])} joint gussets -> {kept} collision-free (blue), {len(reg['possible']) - kept} red")
    with tarfile.open(os.path.join(HERE, "meshes", "features", "fill_results.tgz"), "w:gz") as tf:
        for f in out_files:
            tf.add(f, arcname=os.path.relpath(f, ROOT))


main()
