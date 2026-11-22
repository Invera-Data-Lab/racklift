"""DfAM analysis heatmaps (isolated in support_opt/).

1. Sharpness ("temperature") map
   Discrete mean curvature: every mesh edge contributes  theta_e * len_e  (dihedral angle x length;
   + convex, - concave). Splatted on a grid together with the surface area density and Gaussian-
   blurred at scale sigma, the ratio  kappa = sum(theta*len) / area  is the local curvature
   (k1 + k2) seen at that scale, so  R_eff = 1/kappa  is the effective corner radius in mm.
   A cylinder of radius R gives R_eff = R exactly; a perfectly sharp 90 deg edge reads about
   2.5*sigma/(pi/2) (~0.8 mm at sigma=0.5), i.e. "sharper than the analysis scale".

2. Print / tree-support risk for a given orientation (rotation R, build direction +Z)
   Overhang angle of each face (0 = vertical wall, 90 = flat ceiling) against the threshold.
   Every face that needs support is traced straight down through a voxel column to find where
   its support lands: on the bed (OK) or on the part itself (support scar - and *unsupported*
   when the slicer uses "tree support, touching buildplate only"). Local minima of the surface
   are reported as islands (points that start printing in mid-air).
   Support volume ~ sum(area * drop height); grams = rho * volume * PETG density, with rho
   calibrated from your OrcaSlicer numbers in metrics.json when available.

3. Orientation search over a Fibonacci sphere of build directions (fast bound), with the top
   candidates re-scored by the full landing analysis.
"""
import json, math, os
import numpy as np
import trimesh
from scipy import ndimage

PETG_G_PER_MM3 = 1.27e-3
DEFAULT_RHO = 0.15          # fraction of the drop-column volume a tree support really uses
MAX_VOX = 30_000_000


# ----------------------------------------------------------------------------- helpers
def display_mesh(m, max_edge=2.0):
    """Split long faces so per-vertex colours can show detail on big flat CAD faces."""
    v, f = trimesh.remesh.subdivide_to_size(m.vertices, m.faces, max_edge=max_edge, max_iter=12)
    return trimesh.Trimesh(v, f, process=False)


def _grid(lo, hi, h):
    n = np.prod((hi - lo) / h)
    if n > MAX_VOX:
        h *= (n / MAX_VOX) ** (1 / 3)
    shape = tuple(np.ceil((hi - lo) / h).astype(int) + 1)
    return h, shape


def _splat(grid, lo, h, pts, w):
    idx = np.floor((pts - lo) / h + 0.5).astype(int)
    idx = np.clip(idx, 0, np.array(grid.shape) - 1)
    np.add.at(grid, (idx[:, 0], idx[:, 1], idx[:, 2]), w)


def _sample(field, lo, h, pts):
    c = ((pts - lo) / h).T
    return ndimage.map_coordinates(field, c, order=1, mode="nearest")


def _turbo(t):
    """Compact 'temperature' colour map: blue -> cyan -> green -> yellow -> orange -> red."""
    stops = np.array([[0.00, 0.20, 0.35, 0.90], [0.25, 0.15, 0.75, 0.95], [0.45, 0.20, 0.80, 0.35],
                      [0.65, 0.98, 0.85, 0.15], [0.82, 0.98, 0.50, 0.10], [1.00, 0.85, 0.08, 0.08]])
    t = np.clip(t, 0, 1)
    out = np.empty((len(t), 3))
    for k in range(3):
        out[:, k] = np.interp(t, stops[:, 0], stops[:, k + 1])
    return out


def _export_colored(d, rgb, path):
    rgba = np.c_[np.clip(rgb * 255, 0, 255).astype(np.uint8), np.full(len(rgb), 255, np.uint8)]
    t = trimesh.Trimesh(d.vertices, d.faces, vertex_colors=rgba, process=False)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    t.export(path, file_type="ply")


def _cluster(points, cell):
    """Connected clusters of points on a coarse voxel grid (26-connectivity)."""
    if len(points) == 0:
        return []
    lo = points.min(0)
    ij = np.floor((points - lo) / cell).astype(int)
    shape = ij.max(0) + 1
    occ = np.zeros(shape, bool); occ[tuple(ij.T)] = True
    lab, n = ndimage.label(occ, structure=np.ones((3, 3, 3)))
    pl = lab[tuple(ij.T)]
    return [np.where(pl == k)[0] for k in range(1, n + 1)]


def _order_path(p):
    """Greedy nearest-neighbour ordering so a hot-spot becomes a sensible brush stroke."""
    if len(p) <= 2:
        return p
    left = list(range(1, len(p))); path = [0]
    while left:
        last = p[path[-1]]
        k = int(np.argmin(np.linalg.norm(p[left] - last, axis=1)))
        path.append(left.pop(k))
    return p[path]


# ----------------------------------------------------------------------------- 1. sharpness
SHARP_BANDS = [(1.0, "razor (<=1 mm)"), (2.0, "sharp (1-2 mm)"), (4.0, "tight (2-4 mm)"), (8.0, "soft (4-8 mm)")]


def sharpness(m, d, sigma=0.5, focus="all", out_ply=None):
    h = max(sigma / 2.0, 0.1)
    lo = m.bounds[0] - 4 * sigma - 1.0
    hi = m.bounds[1] + 4 * sigma + 1.0
    h, shape = _grid(lo, hi, h)
    Wa = np.zeros(shape, np.float32); Ws = np.zeros(shape, np.float32); Ar = np.zeros(shape, np.float32)

    ang = m.face_adjacency_angles
    keep = ang > math.radians(1.0)
    e = m.face_adjacency_edges[keep]
    sgn = np.where(m.face_adjacency_convex[keep], 1.0, -1.0)
    a0, a1 = m.vertices[e[:, 0]], m.vertices[e[:, 1]]
    L = np.linalg.norm(a1 - a0, axis=1)
    th = ang[keep]
    ns = np.maximum(np.ceil(L / (h * 0.5)).astype(int), 1)          # spread long edges along their length
    rep = np.repeat(np.arange(len(L)), ns)
    k = np.arange(len(rep)) - np.repeat(np.cumsum(ns) - ns, ns)
    t = (k + 0.5) / ns[rep]
    P = a0[rep] + t[:, None] * (a1 - a0)[rep]
    w = (th * L / ns)[rep]
    _splat(Wa, lo, h, P, w)
    _splat(Ws, lo, h, P, w * sgn[rep])
    # surface area density (deterministic per-face sampling, long faces subdivided first)
    ns_f = max(int(m.area / (h * h * 0.25)), 1)
    pts, fi = trimesh.sample.sample_surface(m, min(ns_f, 6_000_000), seed=7)
    _splat(Ar, lo, h, pts, np.full(len(pts), m.area / len(pts)))
    s = sigma / h
    Wa = ndimage.gaussian_filter(Wa, s); Ws = ndimage.gaussian_filter(Ws, s); Ar = ndimage.gaussian_filter(Ar, s)

    va = _sample(Wa, lo, h, d.vertices); vs = _sample(Ws, lo, h, d.vertices); vA = _sample(Ar, lo, h, d.vertices)
    kap = va / np.maximum(vA, 1e-9)
    R = 1.0 / np.maximum(kap, 1e-6)
    mix = vs / np.maximum(va, 1e-9)                                   # +1 convex ... -1 concave
    concave = mix < -0.3
    convex = mix > 0.3
    show = np.ones(len(R), bool)
    if focus == "concave":
        show = concave
    elif focus == "convex":
        show = convex

    tcol = np.log(8.0 / np.clip(R, 0.5, 64)) / math.log(8.0 / 1.0)     # 8 mm -> 0, 1 mm -> 1
    rgb = _turbo(tcol)
    neutral = np.array([0.72, 0.73, 0.75])
    flatish = np.clip((R - 8.0) / 12.0, 0, 1)[:, None]                   # fade to grey above 8 mm
    rgb = rgb * (1 - flatish) + neutral * flatish
    rgb[~show] = neutral * 0.9
    if out_ply:
        _export_colored(d, rgb, out_ply)

    # hot spots (vertices sharper than 1.2 mm, within the focus), clustered on a 3 mm grid
    hot = np.where((R <= 1.2) & show)[0]
    spots = []
    chunks = []
    for idx in _cluster(d.vertices[hot], 3.0):
        ids = hot[idx]
        key = np.floor(d.vertices[ids] / 15.0).astype(int)              # split long edge chains into ~15 mm pieces
        _, inv = np.unique(key, axis=0, return_inverse=True)
        for kk in range(inv.max() + 1):
            sub = ids[inv.ravel() == kk]
            if len(sub) >= 3:
                chunks.append(sub)
    for ids in chunks:
        P = d.vertices[ids]
        cave = float(concave[ids].mean()); vex = float(convex[ids].mean())
        kind = "inside corner (stress riser)" if cave > vex else "outside edge"
        # thin to ~1 point / 2 mm for a brush stroke
        cell = np.unique(np.floor(P / 2.0).astype(int), axis=0, return_index=True)[1]
        stroke = _order_path(P[np.sort(cell)][:80])
        ext = float(np.linalg.norm(P.max(0) - P.min(0)))
        spots.append({
            "center": P.mean(0).round(2).tolist(), "min_radius_mm": round(float(R[ids].min()), 2),
            "kind": kind, "concave": cave > vex, "length_mm": round(ext, 1), "n": int(len(ids)),
            "stroke": stroke.round(3).tolist(),
        })
    spots.sort(key=lambda s: (-s["concave"], -s["length_mm"]))
    hist = {lab: int(((R <= lim) & show).sum()) for lim, lab in SHARP_BANDS}
    return {
        "sigma": sigma, "focus": focus, "grid_mm": round(h, 3),
        "vertices": int(len(d.vertices)),
        "razor_area_pct": round(100.0 * float(((R <= 1.0) & show).mean()), 2),
        "bands": hist, "hotspots": spots[:60], "n_hotspots": len(spots),
        "resolution_note": f"edges sharper than ~{2.5 * sigma / (math.pi / 2):.1f} mm all read as razor at this scale",
    }


# ----------------------------------------------------------------------------- 2. print risk
def _rot4(R3):
    M = np.eye(4); M[:3, :3] = np.asarray(R3, float).reshape(3, 3); return M


def _landing(mr, pts, h=0.5):
    """For points on downward faces of the (rotated) mesh: z where a vertical support lands
    (bed = mesh min z) and whether it lands on the part."""
    from sculpt import _voxelize
    lo = mr.bounds[0] - h; hi = mr.bounds[1] + h
    h, shape = _grid(lo, hi, h)
    xs = lo[0] + h * np.arange(shape[0]); ys = lo[1] + h * np.arange(shape[1])
    zs = lo[2] + h * np.arange(shape[2]) + 1.37e-4
    occ = _voxelize(mr, xs, ys, zs)
    zi = np.where(occ, np.arange(shape[2])[None, None, :], -1)
    below = np.maximum.accumulate(zi, axis=2)                          # highest solid index <= z
    ix = np.clip(np.round((pts[:, 0] - xs[0]) / h).astype(int), 0, shape[0] - 1)
    iy = np.clip(np.round((pts[:, 1] - ys[0]) / h).astype(int), 0, shape[1] - 1)
    iz = np.floor((pts[:, 2] - 1.5 * h - zs[0]) / h).astype(int)
    ok = iz >= 0
    land = np.full(len(pts), -1)
    land[ok] = below[ix[ok], iy[ok], iz[ok]]
    z0 = mr.bounds[0][2]
    landz = np.where(land >= 0, zs[np.clip(land, 0, None)] + h / 2, z0)
    on_part = (land >= 0) & (landz > z0 + 1.5 * h)
    landz = np.where(on_part, landz, z0)
    return landz, on_part


def islands(mr, thr_mm=0.2):
    """Local minima of the surface that are not on the bed: points that start in mid-air."""
    z = mr.vertices[:, 2]
    e = mr.edges_unique
    mn = np.full(len(z), np.inf)
    np.minimum.at(mn, e[:, 0], z[e[:, 1]]); np.minimum.at(mn, e[:, 1], z[e[:, 0]])
    cand = np.where((z < mn - 1e-4) & (z > mr.bounds[0][2] + thr_mm))[0]
    out = []
    for idx in _cluster(mr.vertices[cand], 2.0):
        ids = cand[idx]
        j = ids[np.argmin(z[ids])]
        out.append(mr.vertices[j])
    return np.array(out).reshape(-1, 3)


def calibrate(mesh_dir, metrics):
    """Fit grams = rho*PETG*drop_volume + g_cell*n_cells over every (part, before/after) that has an
    OrcaSlicer tree-support result and an STL (stored orientation = sliced orientation)."""
    cache = os.path.join(mesh_dir, ".analysis", "calibration.json")
    sig = sorted((k, json.dumps(v.get("before_orca"), sort_keys=True), json.dumps(v.get("after_orca"), sort_keys=True))
                 for k, v in metrics.items())
    sig = str(hash(str(sig)))
    try:
        c = json.load(open(cache))
        if c.get("sig") == sig:
            return c
    except Exception:
        pass
    X, y, used = [], [], []
    for pid, rec in metrics.items():
        for side in ("before", "after"):
            g = (rec.get(side + "_orca") or {}).get("tree", {}).get("support_g")
            p = os.path.join(mesh_dir, side, pid + ".stl")
            if g is None or not os.path.isfile(p):
                continue
            try:
                m = trimesh.load(p, force="mesh")
                r = print_risk(m, display_mesh(m, 3.0), np.eye(3), summary_only=True)
                X.append([PETG_G_PER_MM3 * r["drop_volume_mm3"], r["support_cells"]]); y.append(g); used.append(f"{pid}/{side}")
            except Exception:
                continue
    X = np.array(X, float).reshape(-1, 2); y = np.array(y, float)
    rho, gcell = DEFAULT_RHO, 0.0
    if len(y) >= 2 and np.linalg.matrix_rank(X) == 2:
        from scipy.optimize import nnls
        (rho, gcell), _ = nnls(X, y)
    elif len(y) >= 1 and X[:, 0].sum() > 0:
        rho = float(np.median(y / np.maximum(X[:, 0], 1e-9)))
    c = {"rho": float(rho), "g_per_cell": float(gcell), "parts": used, "sig": sig,
         "fit": [{"part": u, "orca_g": float(g), "model_g": float(rho * xx[0] + gcell * xx[1])} for u, g, xx in zip(used, y, X)]}
    os.makedirs(os.path.dirname(cache), exist_ok=True)
    json.dump(c, open(cache, "w"), indent=1)
    return c


def print_risk(m, d, R3, thr=50.0, bed_only=True, rho=DEFAULT_RHO, out_ply=None, summary_only=False, g_cell=0.0):
    M = _rot4(R3)
    mr = m.copy(); mr.apply_transform(M)
    dr = d.copy(); dr.apply_transform(M)
    z0 = mr.bounds[0][2]
    n = dr.face_normals; c = dr.triangles_center; a = dr.area_faces
    down = -n[:, 2]
    ang = np.degrees(np.arcsin(np.clip(down, -1, 1)))                   # 0 = wall, 90 = ceiling
    fz_min = dr.triangles[:, :, 2].min(1); fz_max = dr.triangles[:, :, 2].max(1)
    bed = (fz_max < z0 + 0.05) & (down > 0.98)
    need = (ang > thr) & ~bed & (fz_min > z0 + 0.05)
    landz, on_part = np.full(len(a), z0), np.zeros(len(a), bool)
    if need.any():
        lz, op = _landing(mr, c[need])
        landz[need] = lz; on_part[need] = op
    drop = np.where(need, c[:, 2] - landz, 0.0)
    vol = float((a * drop).sum())
    isl = islands(mr)
    ov_area = float(a[need].sum())
    part_area = float(a[need & on_part].sum())
    ncell = int(len(np.unique(np.floor(c[need, :2] / 4.0).astype(int), axis=0))) if need.any() else 0
    res = {
        "threshold_deg": thr, "bed_only": bed_only,
        "overhang_mm2": round(ov_area, 1),
        "lands_on_part_mm2": round(part_area, 1),
        "lands_on_part_pct": round(100 * part_area / ov_area, 1) if ov_area else 0.0,
        "drop_volume_mm3": round(vol, 0),
        "est_support_g": round(rho * vol * PETG_G_PER_MM3 + g_cell * ncell, 2),
        "support_cells": ncell,
        "rho": round(rho, 4),
        "islands": int(len(isl)),
        "height_mm": round(float(mr.bounds[1][2] - z0), 1),
        "bed_contact_mm2": round(float(a[bed].sum()), 1),
    }
    if summary_only:
        return res

    # colours per face -> per vertex (most severe incident face wins)
    sev = np.zeros(len(a))                                             # 0..1 overhang severity
    sev = np.where(ang > 0, np.clip(ang / thr, 0, 1) * 0.5, 0.0)          # 0..0.5 below threshold
    sev = np.where(need, 0.5 + 0.5 * np.clip((ang - thr) / (90 - thr), 0, 1), sev)
    code = np.zeros(len(a), int)                                       # 0 ok, 1 support->bed, 2 support->part, 3 bed contact
    code[need] = 1; code[need & on_part] = 2; code[bed] = 3
    vsev = np.zeros(len(dr.vertices)); np.maximum.at(vsev, dr.faces.ravel(), np.repeat(sev, 3))
    vcode = np.zeros(len(dr.vertices), int); np.maximum.at(vcode, dr.faces.ravel(), np.repeat(code, 3))
    base = np.array([0.70, 0.76, 0.72])
    yel = np.array([0.98, 0.84, 0.25]); org = np.array([1.0, 0.50, 0.10]); red = np.array([0.82, 0.08, 0.08])
    mag = np.array([0.88, 0.18, 0.88]) if bed_only else np.array([0.62, 0.32, 0.95])
    s = vsev[:, None]
    rgb = np.where(s <= 0.5, base + (yel - base) * np.clip(s / 0.5, 0, 1) ** 2,
                   org + (red - org) * np.clip((s - 0.5) / 0.5, 0, 1))
    rgb[vcode == 2] = rgb[vcode == 2] * 0.35 + mag * 0.65
    rgb[vcode == 3] = np.array([0.30, 0.55, 1.0])
    if out_ply:
        _export_colored(d, rgb, out_ply)                               # colours on the UNrotated mesh

    # trunk preview: one vertical line per 4 mm XY cell of supported area (highest point in the cell)
    trunks = []
    if need.any():
        ci = np.where(need)[0]
        cell = np.floor(c[ci, :2] / 4.0).astype(int)
        order = np.lexsort((-c[ci, 2], cell[:, 1], cell[:, 0]))
        cs = cell[order]
        first = np.r_[True, np.any(cs[1:] != cs[:-1], axis=1)]
        pick = ci[order[first]]
        Rinv = np.asarray(R3, float).reshape(3, 3).T
        for j in pick[:800]:
            top = c[j]; bot = np.array([top[0], top[1], landz[j]])
            trunks.append({"a": (Rinv @ top).round(2).tolist(), "b": (Rinv @ bot).round(2).tolist(),
                           "on_part": bool(on_part[j])})
    Rinv = np.asarray(R3, float).reshape(3, 3).T
    res["trunks"] = trunks
    res["island_points"] = [(Rinv @ p).round(2).tolist() for p in isl[:200]]
    return res


# ----------------------------------------------------------------------------- 3. orientation search
def fib_sphere(n):
    i = np.arange(n) + 0.5
    phi = np.arccos(1 - 2 * i / n); th = math.pi * (1 + 5 ** 0.5) * i
    return np.c_[np.cos(th) * np.sin(phi), np.sin(th) * np.sin(phi), np.cos(phi)]


def rot_to_z(u):
    """Rotation matrix taking unit vector u (the chosen 'up') onto +Z."""
    u = np.asarray(u, float); u = u / np.linalg.norm(u)
    z = np.array([0, 0, 1.0])
    v = np.cross(u, z); s = np.linalg.norm(v); c = float(u @ z)
    if s < 1e-9:
        return np.eye(3) if c > 0 else np.diag([1.0, -1.0, -1.0])
    K = np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]])
    return np.eye(3) + K + K @ K * ((1 - c) / s ** 2)


def search_orientations(m, d, thr=50.0, bed_only=True, rho=DEFAULT_RHO, g_cell=0.0, n_dirs=600, top=8):
    N = m.face_normals; C = m.triangles_center; A = m.area_faces; V = m.vertices
    # candidate 'up' directions: lying on each big flat face (up = -normal), plus a sphere sweep
    key = np.round(N, 2)
    uk, inv = np.unique(key, axis=0, return_inverse=True)
    area = np.bincount(inv.ravel(), A)
    flat = [-(uk[i] / np.linalg.norm(uk[i])) for i in np.argsort(-area)[:40] if area[i] > 30]
    U = np.vstack([np.array([[0, 0, 1.0], [0, 0, -1.0]])] + ([np.array(flat)] if flat else []) + [fib_sphere(n_dirs)])
    sn = math.sin(math.radians(thr))
    rows = []
    for k0 in range(0, len(U), 24):
        Uc = U[k0:k0 + 24]
        dn = N @ Uc.T
        hz = V @ Uc.T
        zmin = hz.min(0); hmax = hz.max(0)
        hc = C @ Uc.T - zmin
        need = (-dn > sn) & (hc > 0.1)
        vub = (A[:, None] * need * hc).sum(0)
        bed = (A[:, None] * ((dn < -0.995) & (hc < 0.15))).sum(0)
        for j in range(len(Uc)):
            rows.append((float(vub[j]), float(bed[j]), Uc[j], k0 + j))
    fixed = [r for r in rows if r[3] < 2]
    rest = sorted([r for r in rows if r[3] >= 2 and r[1] >= 20], key=lambda r: r[0])
    cand = [r[2] for r in fixed]
    for r in rest:
        if all(np.dot(r[2], q) < 0.985 for q in cand):
            cand.append(r[2])
        if len(cand) >= top + 2:
            break
    out = []
    for u in cand:
        R3 = rot_to_z(u)
        r = print_risk(m, d, R3, thr, bed_only, rho, summary_only=True, g_cell=g_cell)
        penalty = r["lands_on_part_mm2"] * (0.02 if bed_only else 0.005)   # unsupported / scarred area
        r["score"] = round(r["est_support_g"] + penalty + 0.3 * r["islands"], 2)
        r["up"] = np.round(u, 4).tolist()
        r["R"] = np.round(R3, 6).ravel().tolist()
        tilt = math.degrees(math.acos(np.clip(u[2], -1, 1)))
        r["label"] = "current" if tilt < 0.5 else "flipped 180°" if tilt > 179.5 else f"on face, tilt {tilt:.0f}°"
        out.append(r)
    out.sort(key=lambda r: r["score"])
    return out
