"""Interactive Three.js Before vs. After DfAM Support-Optimization Viewer + Sculpt Editor (isolated in support_opt/).

Loads the untouched original STLs (`support_opt/meshes/before/`) side-by-side or overlaid with the
support-reduced DfAM duplicates (`support_opt/meshes/after/`).

New: the 3D editor now really edits the 'after' model. Paint Fill / Remove / Smooth / Protect brush
strokes, place ADD/CUT boxes, wedges and node hulls, or drag mesh vertices, then press
"Apply to Model". The server (sculpt.py) applies everything, guarantees one watertight solid,
restores protected regions exactly, saves a version in meshes/after/.history/<part>/ and the viewer
reloads the result. Undo / Reset / Download are in the editor panel.

Usage:
  .pixi/envs/default/bin/python support_opt/view_compare.py            (opens http://127.0.0.1:8905/)
  .pixi/envs/default/bin/python support_opt/view_compare.py --no-browser --port 8905
"""

import argparse
import datetime as _dt
import http.server
import json
import os
import re
import shutil
import threading
import traceback
import webbrowser

HERE = os.path.dirname(os.path.abspath(__file__))
MESH_DIR = os.path.join(HERE, "meshes")
PRESET_DIR = os.path.join(HERE, "presets")
VIEWER = os.path.join(HERE, "viewer.html")
PART_RE = re.compile(r"^[A-Za-z0-9_\-]{1,40}$")
APPLY_LOCK = threading.Lock()
ROOT = os.path.dirname(HERE)                      # repo root (models/ lives here)
ARCHIVE_DIR = os.path.join(HERE, "archive")


def _inside(base, path):
    base = os.path.realpath(base)
    path = os.path.realpath(path)
    return os.path.commonpath([base, path]) == base


def _hist_dir(part):
    return os.path.join(MESH_DIR, "after", ".history", part)


def _snapshots(part):
    d = _hist_dir(part)
    if not os.path.isdir(d):
        return []
    return sorted(f for f in os.listdir(d) if f.endswith(".stl"))


def _mesh_fingerprint():
    """Hash of (path, modified time, size) of every mesh / registry file the viewer shows. Pure os.stat polling:
    identical on macOS, Windows and Linux (no inotify / FSEvents / watchdog)."""
    import hashlib
    h = hashlib.md5()
    for dp, dns, fns in os.walk(MESH_DIR):
        dns[:] = [d for d in dns if not d.startswith(".")]            # skip .history (the viewer's own undo snapshots)
        for fn in sorted(fns):
            if fn.lower().endswith((".stl", ".json")):
                path = os.path.join(dp, fn)
                try:
                    st = os.stat(path)
                except OSError:
                    continue
                h.update(f"{path}|{st.st_mtime_ns}|{st.st_size}".encode())
    return h.hexdigest()


def _load_metrics():
    p = os.path.join(MESH_DIR, "metrics.json")
    if os.path.isfile(p):
        with open(p) as f:
            return json.load(f)
    return {}


def _save_metrics(m):
    p = os.path.join(MESH_DIR, "metrics.json")
    tmp = p + ".tmp"
    with open(tmp, "w") as f:
        json.dump(m, f, indent=2)
    os.replace(tmp, p)


def _frame_path(part):
    return os.path.join(_hist_dir(part), "frame.json")


def _frame(part):
    """Accumulated rigid transform from the preset's frame to the current after-mesh (orientation edits)."""
    p = _frame_path(part)
    if os.path.isfile(p):
        with open(p) as f:
            return json.load(f)["M"]
    return [[1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1]]


_BOUNDS = {}


def _bounds(path):
    import numpy as np, trimesh
    if not os.path.isfile(path):
        return None
    mt = os.path.getmtime(path)
    if path not in _BOUNDS or _BOUNDS[path][0] != mt:
        _BOUNDS[path] = (mt, np.asarray(trimesh.load(path, force="mesh").bounds, float))
    return _BOUNDS[path][1]


def _preset(part, transformed=True):
    p = os.path.join(PRESET_DIR, part + ".json")
    if not os.path.isfile(p):
        return None
    with open(p) as f:
        pre = json.load(f)
    if not transformed:
        return pre
    import numpy as np
    M = np.asarray(_frame(part), float)
    ab = pre.get("authored_bounds")
    if ab:                                   # shift the preset onto this part's stored position (same size only)
        base = os.path.join(_hist_dir(part), "000_original.stl")
        ref = base if os.path.isfile(base) else os.path.join(MESH_DIR, "after", part + ".stl")
        bb = _bounds(ref)
        ab = np.asarray(ab, float)
        if bb is None or np.abs((bb[1] - bb[0]) - (ab[1] - ab[0])).max() > 1.0:
            return None                      # different shape: a stale preset must not protect random places
        S = np.eye(4); S[:3, 3] = bb[0] - ab[0]
        M = M @ S
    if np.allclose(M, np.eye(4)):
        return pre
    tp = lambda q: (M @ np.r_[np.asarray(q, float), 1.0])[:3].tolist()
    out = []
    for r in pre["protect"]:
        r = dict(r)
        if r["shape"] == "cyl":
            r["p0"], r["p1"] = tp(r["p0"]), tp(r["p1"])
        elif r["shape"] == "box":
            lo, hi = np.asarray(r["min"], float), np.asarray(r["max"], float)
            cs = np.array([[x, y, z] for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])])
            ct = np.array([tp(c) for c in cs])
            r["min"], r["max"] = ct.min(0).tolist(), ct.max(0).tolist()
        out.append(r)
    pre = dict(pre); pre["protect"] = out; pre["note"] = pre.get("note", "") + " (rotated with the part)"
    return pre


FEATURE_DIR = os.path.join(MESH_DIR, "features")


def _features(part):
    p = os.path.join(FEATURE_DIR, part + ".json")
    if os.path.isfile(p):
        with open(p) as f:
            return json.load(f)
    return {"part": part, "permanent": [], "removable": []}


def _save_features(part, reg):
    os.makedirs(FEATURE_DIR, exist_ok=True)
    tmp = os.path.join(FEATURE_DIR, part + ".json.tmp")
    with open(tmp, "w") as f:
        json.dump(reg, f, indent=2)
    os.replace(tmp, os.path.join(FEATURE_DIR, part + ".json"))


def record_feature(part, kind, title, ops=None, details=None, snapshot=None):
    """Feature registry: everything added to a part, so it can be found, explained, removed or rebuilt later."""
    reg = _features(part)
    lst = reg.setdefault(kind, [])
    fid = f"{'P' if kind == 'permanent' else 'S'}{len(lst) + 1}"
    lst.append({"id": fid, "title": title, "when": _dt.datetime.now().strftime("%Y-%m-%d %H:%M"),
                "snapshot_before": snapshot, "details": details or {}, "ops": ops or []})
    _save_features(part, reg)
    return fid


def apply_edit(part, ops, use_preset=True, title=None):
    import sculpt  # heavy imports only when editing
    after = os.path.join(MESH_DIR, "after", part + ".stl")
    if not os.path.isfile(after):
        raise FileNotFoundError(f"no after mesh for {part}")
    d = _hist_dir(part)
    os.makedirs(d, exist_ok=True)
    if not os.path.isfile(os.path.join(d, "000_original.stl")):
        shutil.copy2(after, os.path.join(d, "000_original.stl"))
    mesh = sculpt.load_mesh(after)
    pre = _preset(part) if use_preset else None
    out, rep = sculpt.apply_ops(mesh, ops, pre["protect"] if pre else None)
    if not rep["watertight"]:
        raise RuntimeError("result is not a clean watertight solid - model NOT changed. "
                           "Try a smaller brush or fewer strokes. Log: " + "; ".join(rep["log"] + rep["warnings"]))
    n = len(_snapshots(part))
    stamp = _dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    snap = os.path.join(d, f"{n:03d}_{stamp}.stl")
    shutil.copy2(after, snap)                                         # previous state, for undo
    with open(snap + ".frame.json", "w") as f:
        json.dump({"M": _frame(part)}, f)
    if rep.get("transform"):
        import numpy as np
        newM = (np.asarray(rep["transform"]) @ np.asarray(_frame(part))).tolist()
        with open(_frame_path(part), "w") as f:
            json.dump({"M": newM}, f)
    tmp = after + ".tmp.stl"
    out.export(tmp)
    os.replace(tmp, after)
    record_feature(part, "permanent", title or "; ".join(rep["log"])[:160], ops=ops,
                   details={"log": rep["log"], "volume_mm3": rep["volume_mm3"]}, snapshot=os.path.basename(snap))
    m = _load_metrics()
    rec = m.setdefault(part, {"name": part})
    before_ov = rec.get("before_ov_mm2")
    rec["live"] = {
        "after_ov_mm2": rep["overhang_mm2"],
        "faces": rep["faces"],
        "volume_mm3": rep["volume_mm3"],
        "watertight": rep["watertight"],
        "updated": stamp,
        "edits": len(_snapshots(part)) - 1,
    }
    if before_ov:
        rec["live"]["reduction_pct_vs_before"] = round(100 * (1 - rep["overhang_mm2"] / before_ov), 1)
    rec["orca_stale"] = True
    _save_metrics(m)
    return rep, rec


_AN_CACHE = {}
DEFAULT_CAL = {"rho": 0.1156, "g_per_cell": 0.0207, "parts": ["P04 (built-in default)"]}


def _an_mesh(part, side="after"):
    import trimesh, analyze
    p = os.path.join(MESH_DIR, side, part + ".stl")
    if not os.path.isfile(p):
        raise FileNotFoundError(f"no {side} mesh for {part}")
    key = (part, side)
    mt = os.path.getmtime(p)
    if key in _AN_CACHE and _AN_CACHE[key][0] == mt:
        return _AN_CACHE[key][1], _AN_CACHE[key][2]
    m = trimesh.load(p, force="mesh")
    d = analyze.display_mesh(m)
    _AN_CACHE[key] = (mt, m, d)
    return m, d


def _calibration():
    p = os.path.join(MESH_DIR, ".analysis", "calibration.json")
    if os.path.isfile(p):
        with open(p) as f:
            return json.load(f)
    return DEFAULT_CAL


def run_analysis(req):
    import numpy as np, analyze
    part = req["part"]; side = req.get("side", "after")
    if side not in ("after", "before"):
        raise ValueError("side must be after or before")
    m, d = _an_mesh(part, side)
    kind = req.get("kind")
    stamp = _dt.datetime.now().strftime("%H%M%S%f")
    ply = os.path.join(MESH_DIR, ".analysis", f"{part}_{side}_{kind}.ply")
    url = f"/meshes/.analysis/{part}_{side}_{kind}.ply?v={stamp}"
    if kind == "sharp":
        sigma = float(np.clip(float(req.get("sigma", 0.5)), 0.2, 2.0))
        focus = req.get("focus", "all")
        res = analyze.sharpness(m, d, sigma, focus if focus in ("all", "concave", "convex") else "all", ply)
    elif kind == "print":
        R3 = np.asarray(req.get("R", np.eye(3).ravel()), float).reshape(3, 3)
        if abs(np.linalg.det(R3) - 1) > 1e-3:
            raise ValueError("R must be a rotation")
        cal = _calibration()
        res = analyze.print_risk(m, d, R3, float(req.get("thr", 50)), bool(req.get("bed_only", True)),
                                 cal["rho"], ply, g_cell=cal["g_per_cell"])
        res["calibrated_on"] = cal.get("parts", [])
    elif kind == "orient":
        cal = _calibration()
        return {"candidates": analyze.search_orientations(m, d, float(req.get("thr", 50)), bool(req.get("bed_only", True)),
                                                          cal["rho"], cal["g_per_cell"]),
                "calibrated_on": cal.get("parts", [])}
    else:
        raise ValueError("kind must be sharp, print or orient")
    res["ply"] = url
    return res


# ----------------------------------------------------------------------------- confirm: replace the source model
def _source_path(part):
    """models/... STL that this part was optimized from (the table lives in optimize_parts.py)."""
    import ast
    with open(os.path.join(HERE, "optimize_parts.py"), "r", encoding="utf-8") as f:
        tree = ast.parse(f.read())
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and any(getattr(t, "id", None) == "ALL_PARTS" for t in node.targets):
            for el in node.value.elts:
                vals = [ast.literal_eval(e) for e in el.elts]
                if vals[0] == part:
                    return os.path.join(ROOT, vals[3])
    return None


def _axis_rotations():
    import itertools
    import numpy as np
    out = []
    for perm in itertools.permutations(range(3)):
        for sg in itertools.product((1, -1), repeat=3):
            R = np.zeros((3, 3))
            for i, (j, sgn) in enumerate(zip(perm, sg)):
                R[i, j] = sgn
            if np.linalg.det(R) > 0:
                out.append(R)
    return out


def _fit_to_source(upd_path, src_path):
    """Find the rigid transform (axis rotation + translation) that puts the updated mesh back into the
    source model's own coordinate frame, and measure how well it lines up. Most of a part's surface is
    untouched by the optimization, so a good fit means (almost) all points sit on the source surface."""
    import numpy as np, trimesh
    from scipy.spatial import cKDTree
    U = trimesh.load(upd_path, force="mesh")
    S = trimesh.load(src_path, force="mesh")
    pu = U.sample(30000)
    tree = cKDTree(S.sample(120000))
    sub = pu[::10]
    sb = S.bounds
    cands = []                                            # best (score, R, t) for every axis rotation
    for R in _axis_rotations():
        ub = (U.vertices @ R.T)
        lo, hi = ub.min(0), ub.max(0)
        opts = [[sb[0][k] - lo[k], sb[1][k] - hi[k], (sb[0][k] + sb[1][k]) / 2 - (lo[k] + hi[k]) / 2] for k in range(3)]
        rb = None
        for tx in opts[0]:
            for ty in opts[1]:
                for tz in opts[2]:
                    t = np.array([tx, ty, tz])
                    sc = float(np.median(tree.query(sub @ R.T + t)[0]))
                    if rb is None or sc < rb[0]:
                        rb = (sc, R, t)
        cands.append(rb)
    cands.sort(key=lambda c: c[0])
    ev = U.sample(1500)
    scored = []
    for sc, R, t in cands[:3]:                            # refine the 3 best orientations, judge on the exact surface
        q = pu @ R.T
        for _ in range(12):                               # translation-only refinement on the closest 60%
            d, i = tree.query(q + t)
            keep = d <= np.quantile(d, 0.6)
            t = t + np.median(tree.data[i[keep]] - (q[keep] + t), axis=0)
        _, dist, _ = trimesh.proximity.closest_point(S, ev @ R.T + t)
        scored.append({"match": float((dist < 0.05).mean()), "p50": float(np.median(dist)),
                       "p75": float(np.quantile(dist, 0.75)), "p90": float(np.quantile(dist, 0.9)), "R": R, "t": t})
    scored.sort(key=lambda c: -c["match"])
    best, nxt = scored[0], scored[1]
    R, t = best["R"], best["t"]
    # a runner-up that maps the source onto itself (symmetric part) gives the same geometry -> not ambiguous
    Rr = nxt["R"] @ R.T; tr = nxt["t"] - Rr @ t
    sp = S.sample(1200); _, dsym, _ = trimesh.proximity.closest_point(S, sp @ Rr.T + tr)
    symmetric = bool((dsym < 0.05).mean() > 0.97)
    fit = {"p50_mm": round(best["p50"], 4), "p75_mm": round(best["p75"], 4), "p90_mm": round(best["p90"], 4),
           "matching_surface_pct": round(100 * best["match"], 1),
           "next_best_matching_pct": round(100 * nxt["match"], 1),
           "runner_up_is_symmetric_twin": symmetric}
    # accept only if most of the surface sits exactly on the source AND the choice is unambiguous
    fit["ok"] = bool(best["match"] >= 0.5 and (best["match"] - nxt["match"] >= 0.03 or symmetric))
    fit["next_best_orientation_gap_mm"] = round(nxt["p50"], 3)
    fit["rotation"] = [[int(round(v)) for v in row] for row in R]
    fit["translation_mm"] = [round(float(v), 4) for v in t]
    return U, R, t, fit


PRINT_DIR = os.path.join(HERE, "print")


def _axes_text(A):
    """3x3 signed permutation -> 'x,-y,-z' (row i says which CAD axis becomes print axis i)."""
    out = []
    for row in A:
        j = int(max(range(3), key=lambda k: abs(row[k])))
        out.append(("-" if row[j] < 0 else "") + "xyz"[j])
    return ",".join(out)


def _write_stl(path, V, F, header):
    """Binary STL with our own 80-byte header (trimesh would overwrite it)."""
    import numpy as np
    V = np.asarray(V, np.float64); F = np.asarray(F, np.int64)
    tri = V[F]
    nrm = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    ln = np.linalg.norm(nrm, axis=1, keepdims=True); ln[ln == 0] = 1
    rec = np.zeros(len(F), dtype=[("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")])
    rec["n"] = nrm / ln; rec["v"] = tri
    h = header.encode("ascii", "replace")[:80]
    if h.lower().startswith(b"solid"):
        h = b"#" + h[:79]
    with open(path, "wb") as f:
        f.write(h.ljust(80, b" ")); f.write(np.uint32(len(F)).tobytes()); f.write(rec.tobytes())


def _write_3mf(path, V, F, A, b, name, extra=None, paint=None, support_on=None):
    """3MF: meshes stay in CAD coordinates; the print pose is the build-item transform (p_print = A p + b).
    extra = [(V, F, label)] are print-only pieces (tear-off supports). Part and supports form ONE object made of
    components, so the slicer keeps them aligned; Orca's own supports are switched off for that object."""
    import zipfile
    import numpy as np

    def mesh_xml(oid, V_, F_, label, paint_=None):
        vtx = "\n".join('<vertex x="%.5f" y="%.5f" z="%.5f"/>' % tuple(p) for p in np.asarray(V_, float))
        F_ = np.asarray(F_, int)
        if paint_ is None:
            tri = "\n".join('<triangle v1="%d" v2="%d" v3="%d"/>' % tuple(t) for t in F_)
        else:                                       # Bambu/Orca support paint: "8" = blocker, "4" = enforcer
            tri = "\n".join(('<triangle v1="%d" v2="%d" v3="%d" paint_supports="%s"/>' % (t[0], t[1], t[2], pv)) if pv
                             else ('<triangle v1="%d" v2="%d" v3="%d"/>' % tuple(t)) for t, pv in zip(F_, paint_))
        return f'<object id="{oid}" name="{label}" type="model"><mesh><vertices>\n{vtx}\n</vertices><triangles>\n{tri}\n</triangles></mesh></object>\n'
    M = " ".join("%.6g" % v for v in [A[0][0], A[1][0], A[2][0], A[0][1], A[1][1], A[2][1],
                                         A[0][2], A[1][2], A[2][2], b[0], b[1], b[2]])
    objs = [mesh_xml(1, V, F, name, paint)]
    for k, ex in enumerate(extra or []):
        Ve, Fe, lab = ex[:3]
        objs.append(mesh_xml(2 + k, Ve, Fe, lab, ex[3] if len(ex) > 3 else None))
    top = 1
    if extra:
        top = len(objs) + 1
        comps = "".join(f'<component objectid="{i + 1}"/>' for i in range(len(objs)))
        objs.append(f'<object id="{top}" name="{name}" type="model"><components>{comps}</components></object>\n')
    model = ('<?xml version="1.0" encoding="UTF-8"?>\n'
             '<model unit="millimeter" xml:lang="en-US" xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02">\n'
             f'<metadata name="Title">{name}</metadata>\n'
             f'<metadata name="Description">RackLift5 {name}: mesh in CAD/assembly coordinates; build transform = print orientation'
             f'{"; includes tear-off supports (print only)" if extra else ""}</metadata>\n'
             '<resources>\n' + "".join(objs) + '</resources>\n'
             f'<build><item objectid="{top}" transform="{M}"/></build>\n</model>\n')
    ctypes = ('<?xml version="1.0" encoding="UTF-8"?>\n<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
              '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
              '<Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/>'
              '<Default Extension="config" ContentType="application/xml"/></Types>\n')
    rels = ('<?xml version="1.0" encoding="UTF-8"?>\n<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Target="/3D/3dmodel.model" Id="rel0" Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/></Relationships>\n')
    part_names = [f"{name} part"] + [("%s tear-off support (peel off)" % name) for _ in (extra or [])]
    parts_xml = "".join(f'    <part id="{i + 1}" subtype="normal_part">\n      <metadata key="name" value="{pn}"/>\n    </part>\n'
                        for i, pn in enumerate(part_names)) if extra else ""
    settings = ('<?xml version="1.0" encoding="UTF-8"?>\n<config>\n'
                f'  <object id="{top}">\n    <metadata key="name" value="{name}"/>\n'
                f'    <metadata key="enable_support" value="{("1" if support_on else "0") if support_on is not None else ("0" if extra else "1")}"/>\n'
                + parts_xml + '  </object>\n</config>\n')
    tmp = path + ".tmp"
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", ctypes); z.writestr("_rels/.rels", rels)
        z.writestr("3D/3dmodel.model", model); z.writestr("Metadata/model_settings.config", settings)
    os.replace(tmp, path)


def write_print_package(part, R, t, hybrid=True):
    """print/<part>.3mf: part (+ its tear-off supports) in CAD coordinates with the print pose.
    hybrid: Orca's tree support stays ON, but every part face that our tear-offs already hold up is painted as a
    support BLOCKER (and the tear-off pieces too) - Orca then grows trees only at the spots tear-offs do not reach.
    The part's faces are split to <= 3 mm in this print copy only, so the paint follows the tear-off zones closely."""
    import numpy as np, trimesh
    from scipy.spatial import cKDTree
    A = R.T; b = -(R.T @ t)
    U = trimesh.load(os.path.join(MESH_DIR, "after", part + ".stl"), force="mesh")
    tf = os.path.join(MESH_DIR, "supports", f"{part}_after_tearoff.stl")
    extra, paint, info = [], None, {"blocked_faces": 0}
    if os.path.isfile(tf):
        Sm = trimesh.load(tf, force="mesh")
        if hybrid:
            V2, F2 = trimesh.remesh.subdivide_to_size(U.vertices, U.faces, max_edge=3.0, max_iter=12)
            U = trimesh.Trimesh(V2, F2, process=False)
            c = U.triangles_center; nz = U.face_normals[:, 2]
            d, _ = cKDTree(Sm.vertices * [1, 1, 4]).query(c * [1, 1, 4] - [0, 0, 3.0])
            covered = (nz < -0.2) & (d <= 6.0)                         # a tear-off wall top right under it, at height
            paint = np.where(covered, "8", "")
            info["blocked_faces"] = int(covered.sum())
            extra.append((Sm.vertices @ R.T + t, Sm.faces, f"{part} tear-off supports (print only - peel off)",
                          np.full(len(Sm.faces), "8")))
        else:
            extra.append((Sm.vertices @ R.T + t, Sm.faces, f"{part} tear-off supports (print only - peel off)"))
    os.makedirs(PRINT_DIR, exist_ok=True)
    p3 = os.path.join(PRINT_DIR, part + ".3mf")
    _write_3mf(p3, U.vertices @ R.T + t, U.faces, A, b, part, extra, paint=paint,
               support_on=(True if (hybrid and extra) else None))
    return p3, bool(extra)


def confirm_part(part, dry_run=False, expect_source=None):
    after = os.path.join(MESH_DIR, "after", part + ".stl")
    if not os.path.isfile(after):
        raise FileNotFoundError(f"no after mesh for {part}")
    src = _source_path(part)
    if not src or not os.path.isfile(src):
        raise FileNotFoundError(f"cannot find the source model of {part} (looked for {src})")
    rel = lambda p: os.path.relpath(p, ROOT)
    if expect_source is not None and expect_source != rel(src):
        raise RuntimeError(f"this request was for {expect_source}, but part {part} maps to {rel(src)} - "
                           "NOTHING was replaced (did the selected part change?)")
    U, R, t, fit = _fit_to_source(after, src)
    info = {"source": rel(src), "fit": fit, "archive_root": rel(os.path.join(ARCHIVE_DIR, part)),
            "edits_in_history": max(len(_snapshots(part)) - 1, 0)}
    if dry_run:
        return info
    if not fit["ok"]:
        raise RuntimeError("could not verify the orientation of the updated model against the source "
                           f"({fit['matching_surface_pct']}% of the surface matches; next-best orientation "
                           f"{fit['next_best_matching_pct']}%) - "
                           "NOTHING was replaced. The source file is unchanged.")
    import numpy as np, trimesh
    V = U.vertices @ R.T + t
    # STL stores 32-bit floats: shifting the part can make two almost-identical vertices identical.
    # Merge them the way any STL reader will, drop the faces that collapse, and require a clean solid.
    import sculpt
    out = sculpt.heal_pinches(trimesh.Trimesh(V, U.faces, process=False), [])
    out = sculpt._roundtrip(out)                      # exactly what an STL reader will see
    if not out.is_volume:
        raise RuntimeError("the updated mesh is not a closed solid - NOTHING was replaced.")
    stamp = _dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    adir = os.path.join(ARCHIVE_DIR, part, stamp)
    os.makedirs(adir, exist_ok=True)
    shutil.copy2(src, os.path.join(adir, os.path.basename(src)))                 # the old model
    if os.path.isdir(_hist_dir(part)):
        shutil.copytree(_hist_dir(part), os.path.join(adir, "history"))
    shutil.copy2(after, os.path.join(adir, f"{part}_updated_print_orientation.stl"))
    A = R.T; b = -(R.T @ t)                                                       # CAD -> print pose
    tag = f"RL5 {part} CAD frame; print pose p=A*c+b A={_axes_text(A)} b={b[0]:.3f},{b[1]:.3f},{b[2]:.3f}"
    tmp = src + ".tmp.stl"
    _write_stl(tmp, out.vertices, out.faces, tag)
    os.replace(tmp, src)                                                          # the new model (CAD frame)
    os.makedirs(PRINT_DIR, exist_ok=True)
    p3 = os.path.join(PRINT_DIR, part + ".3mf")
    if os.path.isfile(p3):
        shutil.copy2(p3, os.path.join(adir, part + "_previous_print.3mf"))
    write_print_package(part, R, t)                                               # part (+ tear-offs) + print pose
    info.update({"archive": rel(adir), "archived_file": os.path.basename(src), "confirmed": stamp,
                 "print_3mf": rel(p3), "stl_header": tag})
    with open(os.path.join(adir, "manifest.json"), "w") as f:
        json.dump({"part": part, "replaced": rel(src), "when": stamp, "fit": fit,
                   "note": "old source model is in this folder; the updated model was written back into the "
                           "source's own coordinate frame. Any .step next to the STL was not changed."}, f, indent=2)
    info["round"] = rebaseline_part(part, adir, stamp)
    return info


def _reslice_after(part):
    """Fresh OrcaSlicer support previews + numbers for the current after-mesh (same settings as the pipeline)."""
    import sys, tempfile
    for p in (ROOT, HERE):
        if p not in sys.path:
            sys.path.insert(0, p)
    import optimize_parts as op
    sd = os.path.join(MESH_DIR, "supports")
    with tempfile.TemporaryDirectory(prefix="orca_confirm_") as tmp:
        return op.generate_support_previews(os.path.join(MESH_DIR, "after", part + ".stl"),
                                            os.path.join(sd, f"{part}_after_tree.stl"),
                                            os.path.join(sd, f"{part}_after_normal.stl"), tmp)


def rebaseline_part(part, adir, stamp):
    """Start the next optimization round: the confirmed model becomes the viewer's Before (print orientation,
    with its own supports and numbers); After stays as the working copy; edit history restarts here.
    The previous Before, its supports and the old history are kept in adir."""
    import sculpt, trimesh
    after = os.path.join(MESH_DIR, "after", part + ".stl")
    before = os.path.join(MESH_DIR, "before", part + ".stl")
    sd = os.path.join(MESH_DIR, "supports")
    m = _load_metrics(); rec = m.setdefault(part, {"name": part})
    if rec.get("orca_stale") or not rec.get("after_orca") or \
            not os.path.isfile(os.path.join(sd, f"{part}_after_tree.stl")):
        rec["after_orca"] = _reslice_after(part)
    vb = os.path.join(adir, "viewer_before"); os.makedirs(vb, exist_ok=True)
    if os.path.isfile(before):
        shutil.copy2(before, os.path.join(vb, part + ".stl"))
    for k in ("tree", "normal"):
        b = os.path.join(sd, f"{part}_before_{k}.stl"); a = os.path.join(sd, f"{part}_after_{k}.stl")
        if os.path.isfile(b):
            shutil.copy2(b, os.path.join(vb, os.path.basename(b)))
        if os.path.isfile(a):
            shutil.copy2(a, b)
    with open(os.path.join(vb, "metrics_before_round.json"), "w") as f:
        json.dump(rec, f, indent=2)
    shutil.copy2(after, before)
    ov = round(sculpt.overhang_mm2(trimesh.load(after, force="mesh")), 1)
    rnd = int(rec.get("round", 1)) + 1
    hist = rec.setdefault("rounds", [])
    hist.append({"confirmed": stamp, "archive": os.path.relpath(adir, ROOT), "overhang_mm2": ov,
                 "tree_support_g": rec["after_orca"]["tree"]["support_g"],
                 "original_overhang_mm2": rec.get("before_ov_mm2"),
                 "original_tree_support_g": (rec.get("before_orca") or {}).get("tree", {}).get("support_g")})
    rec.update({"confirmed": stamp, "round": rnd, "before_ov_mm2": ov, "after_ov_mm2": ov, "reduction_pct": 0.0,
                "before_orca": rec["after_orca"], "orca_stale": False, "optimized": True})
    rec.pop("live", None)
    _save_metrics(m)
    if os.path.isdir(_hist_dir(part)):                    # already copied into adir/history by confirm
        shutil.rmtree(_hist_dir(part))
    return rnd


def undo_edit(part, reset=False):
    snaps = _snapshots(part)
    after = os.path.join(MESH_DIR, "after", part + ".stl")
    if not snaps:
        raise RuntimeError("nothing to undo")
    d = _hist_dir(part)
    def restore_frame(snap):
        side = os.path.join(d, snap + ".frame.json")
        if os.path.isfile(side):
            shutil.copy2(side, _frame_path(part)); os.remove(side)
        elif os.path.isfile(_frame_path(part)):
            os.remove(_frame_path(part))
    if reset:
        shutil.copy2(os.path.join(d, snaps[0]), after)
        for s in snaps[1:]:
            os.remove(os.path.join(d, s))
            if os.path.isfile(os.path.join(d, s + ".frame.json")):
                os.remove(os.path.join(d, s + ".frame.json"))
        if os.path.isfile(_frame_path(part)):
            os.remove(_frame_path(part))
    elif len(snaps) > 1:
        shutil.copy2(os.path.join(d, snaps[-1]), after)
        os.remove(os.path.join(d, snaps[-1]))
        restore_frame(snaps[-1])
    else:
        shutil.copy2(os.path.join(d, snaps[0]), after)
    m = _load_metrics()
    rec = m.get(part, {})
    if len(_snapshots(part)) <= 1:
        rec.pop("live", None)
        rec.pop("orca_stale", None)
    elif "live" in rec:
        rec["live"]["edits"] = len(_snapshots(part)) - 1
        rec["live"]["note"] = "undone - re-apply or re-slice to refresh numbers"
    if part in m:
        _save_metrics(m)
    return rec


class Handler(http.server.BaseHTTPRequestHandler):
    def _send(self, code, body, ctype="application/json", extra=None):
        if isinstance(body, (dict, list)):
            body = json.dumps(body).encode("utf-8")
        elif isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass                                   # browser cancelled the download (e.g. switched parts)

    def do_GET(self):
        path, _, query = self.path.partition("?")
        q = dict(p.split("=", 1) for p in query.split("&") if "=" in p)
        if path in ("/", "/index.html"):
            with open(VIEWER, "rb") as f:
                return self._send(200, f.read(), "text/html; charset=utf-8")
        if path == "/api/fingerprint":
            return self._send(200, {"fp": _mesh_fingerprint()})
        if path.startswith("/meshes/"):
            full = os.path.join(MESH_DIR, path[len("/meshes/"):])
            if _inside(MESH_DIR, full) and os.path.isfile(full):
                with open(full, "rb") as f:
                    data = f.read()
                ctype = "application/json" if full.endswith(".json") else "application/octet-stream"
                extra = {}
                if q.get("download"):
                    extra["Content-Disposition"] = f'attachment; filename="{os.path.basename(full)}"'
                return self._send(200, data, ctype, extra)
            return self.send_error(404)
        if path == "/api/history":
            part = q.get("part", "")
            if not PART_RE.match(part):
                return self._send(400, {"ok": False, "error": "bad part id"})
            return self._send(200, {"ok": True, "snapshots": _snapshots(part)})
        if path == "/api/preset":
            part = q.get("part", "")
            if not PART_RE.match(part):
                return self._send(400, {"ok": False, "error": "bad part id"})
            return self._send(200, {"ok": True, "preset": _preset(part)})
        return self.send_error(404)

    def do_POST(self):
        n = int(self.headers.get("Content-Length", "0"))
        if n > 50_000_000:
            return self._send(413, {"ok": False, "error": "request too large"})
        try:
            req = json.loads(self.rfile.read(n) or b"{}")
        except Exception:
            return self._send(400, {"ok": False, "error": "bad JSON"})
        if self.path == "/api/calibrate":
            try:
                import analyze
                c = analyze.calibrate(MESH_DIR, _load_metrics())
                return self._send(200, {"ok": True, "calibration": c})
            except Exception as e:
                traceback.print_exc()
                return self._send(500, {"ok": False, "error": str(e)})
        part = str(req.get("part", ""))
        if not PART_RE.match(part):
            return self._send(400, {"ok": False, "error": "bad part id"})
        if self.path == "/api/analyze":
            try:
                return self._send(200, {"ok": True, **run_analysis(dict(req, part=part))})
            except Exception as e:
                traceback.print_exc()
                return self._send(500, {"ok": False, "error": str(e)})
        if not APPLY_LOCK.acquire(blocking=False):
            return self._send(409, {"ok": False, "error": "another edit is still running"})
        try:
            if self.path == "/api/apply":
                rep, rec = apply_edit(part, req.get("ops", []), bool(req.get("use_preset", True)))
                return self._send(200, {"ok": True, "report": rep, "metrics": rec, "snapshots": _snapshots(part)})
            if self.path == "/api/confirm":
                info = confirm_part(part, bool(req.get("dry_run", False)), req.get("expect_source"))
                return self._send(200, {"ok": True, "dry_run": bool(req.get("dry_run", False)), **info})
            if self.path in ("/api/undo", "/api/reset"):
                rec = undo_edit(part, reset=self.path == "/api/reset")
                return self._send(200, {"ok": True, "metrics": rec, "snapshots": _snapshots(part)})
            return self._send(404, {"ok": False, "error": "unknown endpoint"})
        except Exception as e:
            traceback.print_exc()
            return self._send(500, {"ok": False, "error": str(e)})
        finally:
            APPLY_LOCK.release()

    def log_message(self, *args):
        pass


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8905)
    ap.add_argument("--no-browser", action="store_true")
    a = ap.parse_args()
    http.server.ThreadingHTTPServer.allow_reuse_address = True
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", a.port), Handler)
    url = f"http://127.0.0.1:{a.port}/"
    print(f"DfAM Support Optimization Compare + Sculpt UI -> {url}")
    if not a.no_browser:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
