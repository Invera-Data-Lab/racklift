"""DfAM sculpt engine (isolated in support_opt/).

Applies an ordered list of edit operations to a closed STL and always returns one watertight solid:

  {"type": "brush", "mode": "fill"|"remove"|"smooth"|"protect",
   "points_stl": [[x,y,z], ...], "radius": mm, "strength": 0..1}
  {"type": "prim", "shape": "box"|"wedge", "op": "ADD"|"CUT", "matrix_stl": [16 floats, column-major]}
  {"type": "hull", "op": "ADD"|"CUT", "vertices_stl": [[x,y,z], ...]}          (>= 4 points)
  {"type": "vertex_moves", "moves": [{"from_stl": [..], "to_stl": [..]}, ...]}
  {"type": "solid", "op": "ADD"|"CUT", "kind": "box", "min": [..], "max": [..]}          exact box (STL mm)
  {"type": "solid", "op": "ADD"|"CUT", "kind": "extrude_x", "polygon": [[y,z],...], "x0": mm, "x1": mm}
                                                          (y,z) profile extruded along X: fillets, coves, gussets
  {"type": "solid", "op": "ADD"|"CUT", "kind": "extrude_z", "polygon": [[x,y],...], "z0": mm, "z1": mm}
  {"type": "solid", "op": "ADD"|"CUT", "kind": "revolve_z", "profile": [[r,z],...]}    (about the Z axis)
  {"type": "solid", "op": "ADD"|"CUT", "kind": "intersect", "parts": [<solid spec>, ...]}
  {"type": "solid", "op": "ADD"|"CUT", "kind": "stl", "path": "/abs/solid.stl"}        (lettering, inserts)
  {"type": "solid", "op": "ADD"|"CUT", "kind": "extrude_y", "polygon": [[x,z],...], "y0": mm, "y1": mm}
  {"type": "smooth_mesh", "min": [..], "max": [..], "feather": mm, "iterations": n}
                                                          Taubin smoothing of the existing triangles inside a box
                                                          (feathered edge, protected regions stay fixed): removes
                                                          ripple/dimples without re-meshing or shrinking the part
  {"type": "protect", "shape": "cyl", "p0": [..], "p1": [..], "r": mm}       (also used by presets)
  {"type": "protect", "shape": "box", "min": [..], "max": [..]}
  {"type": "transform", "R": [9 floats, row-major 3x3]}   rigid re-orientation (rotate about the bbox
                                                          centre, keep the same min Z); apply it on its own

Brush strokes are evaluated on a local signed-distance field (voxel grid around the strokes only):
  fill   = smooth union with a swept sphere along the stroke   (adds material, blends with curvature)
  remove = smooth subtraction of the swept sphere              (carves, rounded edges)
  smooth = Gaussian relaxation of the distance field, weighted by the brush falloff
           (fills inside corners and rounds outside edges, like Blender's smooth brush)
Only the region that actually changed is re-meshed and spliced back; everything else stays the exact
original triangles. Protect regions (brush mode "protect" or preset shapes) are restored exactly from
the input mesh afterwards, so bores, slots and mating faces never move.

CLI:  python sculpt.py in.stl ops.json out.stl [--preset presets/P04.json]
"""
import json, math, sys, time
import numpy as np
import trimesh
from scipy import ndimage
from skimage import measure
from shapely import contains_xy

ENGINE = "manifold"
MAX_VOXELS = 36_000_000


# ----------------------------------------------------------------------------- mesh helpers
def U(ms): return trimesh.boolean.union(ms, engine=ENGINE)
def D(ms): return trimesh.boolean.difference(ms, engine=ENGINE)
def I(ms): return trimesh.boolean.intersection(ms, engine=ENGINE)


def load_mesh(path):
    m = trimesh.load(path, force="mesh")          # merges identical vertices; keeps zero-area faces (they
    if m.is_volume:                                # are part of a valid closed topology after booleans)
        return m
    k = m.copy()
    trimesh.repair.fix_normals(k)
    if k.is_volume:
        return k
    k.update_faces(k.nondegenerate_faces()); k.merge_vertices(); trimesh.repair.fill_holes(k); trimesh.repair.fix_normals(k)
    if k.is_volume:
        return k
    k = split_pinches(k)                         # surfaces touching along an edge: separate them per face fan
    if k.is_volume:
        return k
    raise ValueError(f"{path} is not a closed solid (watertight={m.is_watertight}) - repair it before sculpting")


def split_pinches(m):
    """Make a mesh with pinch edges (an edge shared by 4+ faces: two solids touching along a line) a proper
    2-manifold without moving anything. At each pinch edge the faces are paired so every pair has opposite
    edge direction and encloses solid material between them; vertices are then split per fan of faces that are
    connected through ordinary edges or those pairings. heal_pinches() later bridges the touching spots."""
    from collections import defaultdict
    F = m.faces.copy(); V = np.asarray(m.vertices, float)
    fn = m.face_normals
    edge_faces = defaultdict(list)
    for fi, f in enumerate(F):
        for k in range(3):
            a, b = int(f[k]), int(f[(k + 1) % 3])
            edge_faces[(min(a, b), max(a, b))].append((fi, a, b))
    adj = defaultdict(set)
    pinch_v = set()
    for (a, b), lst in edge_faces.items():
        if len(lst) == 2:
            adj[lst[0][0]].add(lst[1][0]); adj[lst[1][0]].add(lst[0][0])
            continue
        if len(lst) < 2:
            continue
        pinch_v.update((a, b))
        e = V[b] - V[a]; e /= (np.linalg.norm(e) + 1e-12)
        x0 = None; info = []
        for fi, ia, ib in lst:
            third = [v for v in F[fi] if v not in (a, b)][0]
            w = V[third] - V[a]; w = w - e * (w @ e)
            if x0 is None:
                x0 = w / (np.linalg.norm(w) + 1e-12); y0 = np.cross(e, x0)
            ang = math.atan2(w @ y0, w @ x0) % (2 * math.pi)
            info.append((ang, fi, ia == a))                              # True: face runs a->b
        info.sort()
        n = len(info)
        best = None
        for shift in (0, 1):                                              # pair angular neighbours
            pairs = [(info[(shift + 2 * i) % n], info[(shift + 2 * i + 1) % n]) for i in range(n // 2)]
            score = 0
            for (a1, f1, d1), (a2, f2, d2) in pairs:
                if d1 == d2:
                    score -= 10; continue                                 # must run opposite ways along the edge
                da = (a2 - a1) % (2 * math.pi)
                mid = a1 + da / 2
                md = math.cos(mid) * x0 + math.sin(mid) * y0               # into the wedge between the two faces
                score += (fn[f1] @ md < 0) + (fn[f2] @ md < 0)            # outward normals point away from solid
            if best is None or score > best[0]:
                best = (score, pairs)
        for (a1, f1, d1), (a2, f2, d2) in best[1]:
            adj[f1].add(f2); adj[f2].add(f1)
    if not pinch_v:
        return m
    vf = defaultdict(list)
    for fi, f in enumerate(F):
        for v in f:
            if v in pinch_v:
                vf[int(v)].append(fi)
    newV = [V]; nxt = len(V)
    for v, faces in vf.items():
        faces = set(faces); seen = set(); first = True
        for f0 in sorted(faces):
            if f0 in seen:
                continue
            comp = [f0]; seen.add(f0); stack = [f0]
            while stack:
                f = stack.pop()
                for g in adj[f]:
                    if g in faces and g not in seen:
                        seen.add(g); comp.append(g); stack.append(g)
            if first:
                first = False
                continue
            newV.append(V[v][None])
            for f in comp:
                F[f][F[f] == v] = nxt
            nxt += 1
    return trimesh.Trimesh(np.vstack(newV), F, process=False)


def _fuse(g, r=0.08):
    """Grow a convex ADD shape by r so a shape that only touches the surface (snapped nodes) fuses."""
    s = trimesh.creation.icosphere(subdivisions=1, radius=r).vertices
    return trimesh.convex.convex_hull((g.vertices[:, None, :] + s[None, :, :]).reshape(-1, 3))


def single_body(m):
    """Return the outer body. Negative-volume components are internal voids (filled by dropping them);
    positive ones are loose fragments (removed). Returns (mesh, loose_volume, n_loose, n_voids)."""
    import manifold3d as m3
    mf = m3.Manifold(m3.Mesh(vert_properties=np.asarray(m.vertices, np.float32),
                             tri_verts=np.asarray(m.faces, np.uint32)))
    parts = sorted(mf.decompose(), key=lambda p: -p.volume())
    rest = parts[1:]
    loose = [p.volume() for p in rest if p.volume() > 0]
    voids = [p for p in rest if p.volume() <= 0]
    mm = parts[0].to_mesh()
    return (trimesh.Trimesh(mm.vert_properties[:, :3], mm.tri_verts, process=False),
            float(sum(loose)), len(loose), len(voids))


def _roundtrip(m):
    return trimesh.Trimesh(np.asarray(m.vertices, np.float32).astype(float), m.faces, process=True)


def heal_pinches(m, log, tries=4):
    """Bridge edges shared by 4 faces (two surfaces touching exactly) with tiny beads."""
    for _ in range(tries):
        rt = _roundtrip(m)
        e = rt.edges_sorted
        u, c = np.unique(e, axis=0, return_counts=True)
        bad = u[c != 2]
        if len(bad) == 0 and rt.is_volume:
            return m
        mids = rt.vertices[bad].mean(1)
        beads = []
        for p in mids:
            b = trimesh.creation.icosphere(subdivisions=1, radius=0.1); b.apply_translation(p); beads.append(b)
        zmin = float(m.bounds[0][2])
        m = U([m] + beads)
        if m.bounds[0][2] < zmin - 1e-6:                  # never let a bead poke below the bed face
            cut = trimesh.creation.box(extents=[1e4, 1e4, 10.0]); cut.apply_translation([0, 0, zmin - 5.0])
            m = D([m, cut])
        m, _, _, _ = single_body(m)
        log.append(f"healed {len(bad)} pinch edge(s) with 0.1 mm beads")
    return m


def capsule(p0, p1, r, sections=40):
    p0, p1 = np.asarray(p0, float), np.asarray(p1, float)
    s = trimesh.creation.icosphere(subdivisions=3, radius=r)
    if np.linalg.norm(p1 - p0) < 1e-6:
        s.apply_translation(p0)
        return s
    return trimesh.convex.convex_hull(np.vstack([s.vertices + p0, s.vertices + p1]))


def cyl_between(p0, p1, r):
    p0, p1 = np.asarray(p0, float), np.asarray(p1, float)
    return trimesh.creation.cylinder(radius=r, segment=[p0, p1], sections=96)


def box_minmax(a, b):
    a, b = np.asarray(a, float), np.asarray(b, float)
    bx = trimesh.creation.box(extents=b - a)
    bx.apply_translation((a + b) / 2)
    return bx


def prim_mesh(shape, matrix_cm):
    M = np.asarray(matrix_cm, float).reshape(4, 4).T          # three.js elements are column-major
    if shape == "box":
        g = trimesh.creation.box(extents=[10, 10, 10])
    elif shape == "wedge":
        from shapely.geometry import Polygon
        g = trimesh.creation.extrude_polygon(Polygon([(-5, -5), (5, -5), (-5, 5)]), height=10)
        g.apply_translation([0, 0, -5])
    else:
        raise ValueError(f"unknown primitive {shape}")
    g.apply_transform(M)
    if g.volume < 0:
        g.invert()
    return g


def overhang_mm2(m, thr_deg=50.0):
    """Area of downward faces steeper than thr_deg from vertical, excluding the bed face."""
    n = m.face_normals
    sel = (-n[:, 2] > math.sin(math.radians(thr_deg))) & (m.triangles[:, :, 2].max(1) > m.bounds[0][2] + 0.05)
    return float(m.area_faces[sel].sum())


# ----------------------------------------------------------------------------- field helpers
def _smin(a, b, k):
    if k <= 0:
        return np.minimum(a, b)
    h = np.clip(k - np.abs(a - b), 0, None)
    return np.minimum(a, b) - h * h / (4 * k)


def _voxelize(mesh, xs, ys, zs):
    occ = np.zeros((len(xs), len(ys), len(zs)), bool)
    GX, GY = np.meshgrid(xs, ys, indexing="ij")
    for k, z in enumerate(zs):
        s = mesh.section(plane_origin=[0, 0, z], plane_normal=[0, 0, 1])
        if s is None:
            continue
        p2, M = s.to_2D()
        polys = list(p2.polygons_full)
        if not polys:
            continue
        P = np.c_[GX.ravel(), GY.ravel(), np.full(GX.size, z), np.ones(GX.size)] @ np.linalg.inv(M).T
        inside = np.zeros(GX.size, bool)
        for pp in polys:
            inside ^= contains_xy(pp, P[:, 0], P[:, 1])
        occ[:, :, k] = inside.reshape(GX.shape)
    return occ


def _stroke_distance(pts, G, h, origin, reach):
    """Distance from every grid point to the stroke polyline (only near the stroke; elsewhere inf)."""
    d = np.full(G, np.inf, np.float32)
    pts = np.asarray(pts, float)
    segs = [(pts[i], pts[i + 1]) for i in range(len(pts) - 1)] or [(pts[0], pts[0])]
    for a, b in segs:
        lo = np.floor((np.minimum(a, b) - reach - origin) / h).astype(int)
        hi = np.ceil((np.maximum(a, b) + reach - origin) / h).astype(int) + 1
        lo = np.clip(lo, 0, np.array(G)); hi = np.clip(hi, 0, np.array(G))
        if np.any(hi <= lo):
            continue
        ax = [origin[i] + h * np.arange(lo[i], hi[i]) for i in range(3)]
        X, Y, Z = np.meshgrid(*ax, indexing="ij")
        P = np.stack([X, Y, Z], -1)
        ab = b - a
        L2 = float(ab @ ab)
        t = np.zeros(P.shape[:3]) if L2 < 1e-12 else np.clip(((P - a) @ ab) / L2, 0, 1)
        Q = a + t[..., None] * ab
        dd = np.linalg.norm(P - Q, axis=-1).astype(np.float32)
        sl = tuple(slice(lo[i], hi[i]) for i in range(3))
        d[sl] = np.minimum(d[sl], dd)
    return d


def _marching(field, origin, h, pad_value):
    f = np.pad(field, 1, constant_values=pad_value)
    v, fcs, _, _ = measure.marching_cubes(f, 0.0, spacing=(h, h, h))
    v += np.asarray(origin) - h
    m = trimesh.Trimesh(v, fcs[:, ::-1], process=True)
    if m.volume < 0:
        m.invert()
    return m


# ----------------------------------------------------------------------------- brush batch
def apply_brushes(mesh, strokes, log):
    """strokes: list of brush ops (fill/remove/smooth). Returns new mesh."""
    if not strokes:
        return mesh
    t0 = time.time()
    rmax = max(s["radius"] for s in strokes)
    rmin = min(s["radius"] for s in strokes)
    reach = 2.6 * rmax + 2.0
    allp = np.vstack([np.asarray(s["points_stl"], float) for s in strokes])
    lo = np.maximum(allp.min(0) - reach, mesh.bounds[0] - 3.0)
    hi = np.minimum(allp.max(0) + reach, mesh.bounds[1] + 3.0)
    h = float(np.clip(rmin / 8.0, 0.08, 0.25))
    n = np.prod((hi - lo) / h)
    if n > MAX_VOXELS:
        h *= (n / MAX_VOXELS) ** (1 / 3)
    xs = np.arange(lo[0], hi[0] + h / 2, h); ys = np.arange(lo[1], hi[1] + h / 2, h)
    zs = np.arange(lo[2], hi[2] + h / 2, h) + 1.37e-4             # avoid slicing exactly on a face
    origin = np.array([xs[0], ys[0], zs[0]])
    G = (len(xs), len(ys), len(zs))
    log.append(f"brush grid {G} @ {h:.3f} mm")

    occ = _voxelize(mesh, xs, ys, zs)
    edt = lambda a: ndimage.distance_transform_edt(a, sampling=h).astype(np.float32)
    f0 = np.where(occ, -(edt(occ) - h / 2), edt(~occ) - h / 2).astype(np.float32)
    f0 = ndimage.gaussian_filter(f0, 0.8)
    f = f0.copy()

    for s in strokes:
        R = float(s["radius"]); k = float(np.clip(s.get("strength", 0.7), 0.05, 1.0))
        d = _stroke_distance(s["points_stl"], G, h, origin, 2.6 * R + 2.0)
        if s["mode"] == "fill":
            blob = d - R * (0.35 + 0.65 * k)
            f = _smin(f, blob, 0.6 * R)
        elif s["mode"] == "remove":
            blob = d - R * (0.35 + 0.65 * k)
            f = -_smin(-f, blob, 0.6 * R)
        elif s["mode"] == "smooth":
            w = np.clip(1 - d / R, 0, 1); w = w * w * (3 - 2 * w)
            sig = max(0.35 * R * k / h, 1.0)
            fs = ndimage.gaussian_filter(f, sig)
            f = f + w.astype(np.float32) * (fs - f)
        else:
            raise ValueError(f"unknown brush mode {s['mode']}")

    changed = np.abs(f - f0) > 0.01
    if not changed.any():
        log.append("brush strokes did not touch the surface (no change)")
        return mesh
    changed = ndimage.binary_dilation(changed, iterations=3)
    env = ndimage.gaussian_filter(changed.astype(np.float32), 1.0)
    E = _marching(0.5 - env, origin, h, 1.0)                     # envelope of the changed region
    S = _marching(f, origin, h, 10.0)                             # new surface in the box
    out = U([D([mesh, E]), I([S, E])])
    log.append(f"brush batch: {len(strokes)} stroke(s), re-meshed {changed.sum() * h**3:.0f} mm3 region "
               f"in {time.time() - t0:.1f}s")
    return out


# ----------------------------------------------------------------------------- agent ops: exact solids + mesh smoothing
def _protect_mask(V, protect, pad):
    from scipy.spatial import cKDTree
    m = np.zeros(len(V), bool)
    for kind, p in protect:
        if kind == "cyl":
            a = np.asarray(p["p0"], float); b = np.asarray(p["p1"], float); ab = b - a
            t = np.clip(((V - a) @ ab) / max(float(ab @ ab), 1e-12), 0, 1)
            m |= np.linalg.norm(V - (a + t[:, None] * ab), axis=1) <= p["r"] + pad
        elif kind == "box":
            m |= np.all((V >= np.asarray(p["min"], float) - pad) & (V <= np.asarray(p["max"], float) + pad), axis=1)
        else:
            pts = np.asarray(p["points_stl"], float)
            m |= cKDTree(pts).query(V)[0] <= float(p["radius"]) + pad
    return m


def smooth_region(mesh, o, protect):
    """Feathered Taubin smoothing of the existing triangles inside a box. Protected vertices never move."""
    from scipy import sparse
    from scipy.spatial import cKDTree
    V = np.array(mesh.vertices, float); F = mesh.faces; n = len(V)
    lo = np.asarray(o["min"], float); hi = np.asarray(o["max"], float)
    fe = max(float(o.get("feather", 3.0)), 1e-6)
    d = np.linalg.norm(np.maximum(np.maximum(lo - V, V - hi), 0), axis=1)
    w = np.clip(1 - d / fe, 0, 1); w = w * w * (3 - 2 * w)
    pm = _protect_mask(V, protect, float(o.get("protect_pad", 0.3)))
    if pm.any():
        dp = np.full(n, 9.9); act = w > 0
        dp[act] = cKDTree(V[pm]).query(V[act])[0]
        w *= np.clip(dp / 1.5, 0, 1)                      # fade out toward protected features
        w[pm] = 0
    E = mesh.edges_unique
    A = sparse.coo_matrix((np.ones(len(E) * 2), (np.r_[E[:, 0], E[:, 1]], np.r_[E[:, 1], E[:, 0]])), shape=(n, n)).tocsr()
    deg = np.asarray(A.sum(1)).ravel(); deg[deg == 0] = 1
    # only touch finely meshed (re-meshed / rippled) areas: vertices that touch a long edge sit on big flat or
    # sharp-edged faces, where a Laplacian would drag them far away
    el = np.linalg.norm(V[E[:, 0]] - V[E[:, 1]], axis=1)
    longest = np.zeros(n); np.maximum.at(longest, E[:, 0], el); np.maximum.at(longest, E[:, 1], el)
    w[longest > float(o.get("max_edge", 0.6))] = 0
    w = np.asarray(sparse.diags(1.0 / deg) @ (A @ w)) * 0.5 + w * 0.5      # soften the on/off border of that mask
    w[pm] = 0 if pm.any() else w[pm]
    V0 = V.copy()
    it = int(o.get("iterations", 120))
    cap = float(o.get("max_move", 0.8))
    for _ in range(it):
        for k in (0.5, -0.53):
            V += (w * k)[:, None] * ((A @ V) / deg[:, None] - V)
        dv = V - V0; dn = np.linalg.norm(dv, axis=1)
        over = dn > cap
        if over.any():
            V[over] = V0[over] + dv[over] * (cap / dn[over])[:, None]
    out = trimesh.Trimesh(V, F, process=False)
    moved = np.linalg.norm(V - mesh.vertices, axis=1)
    msg = f"smoothed {int((w > 0.01).sum())} vertices ({it} Taubin iterations, max move {moved.max():.2f} mm)"
    return out, msg, bool(out.is_volume)


def solid_mesh(o):
    if o["kind"] == "box":
        return box_minmax(np.asarray(o["min"], float), np.asarray(o["max"], float))
    if o["kind"] == "extrude_x":
        from shapely.geometry import Polygon
        g = trimesh.creation.extrude_polygon(Polygon([(float(a), float(b)) for a, b in o["polygon"]]),
                                             height=float(o["x1"]) - float(o["x0"]))
        g.apply_transform(np.array([[0, 0, 1, float(o["x0"])], [1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 0, 1]], float))
        if g.volume < 0:
            g.invert()
        return g
    if o["kind"] == "stl":                             # ready-made solid (already placed in STL coordinates)
        g = trimesh.load(o["path"], force="mesh")
        if g.volume < 0:
            g.invert()
        return g
    if o["kind"] == "revolve_z":                       # (r,z) profile revolved about the Z axis
        prof = [list(map(float, q)) for q in o["profile"]]
        if prof[0] != prof[-1] and min(q[0] for q in prof) > 1e-9:   # ring profile (does not touch the axis): close it
            prof.append(prof[0])
        g = trimesh.creation.revolve(np.array(prof, float), sections=int(o.get("sections", 192)))
        if g.volume < 0:
            g.invert()
        return g
    if o["kind"] == "intersect":                       # intersection of several solid specs
        return I([solid_mesh(q) for q in o["parts"]])
    if o["kind"] == "extrude_y":                       # (x,z) polygon extruded between y0 and y1
        from shapely.geometry import Polygon
        g = trimesh.creation.extrude_polygon(Polygon([(float(a), float(b)) for a, b in o["polygon"]]),
                                             height=float(o["y1"]) - float(o["y0"]))
        g.apply_transform(np.array([[1, 0, 0, 0], [0, 0, 1, float(o["y0"])], [0, 1, 0, 0], [0, 0, 0, 1]], float))
        if g.volume < 0:
            g.invert()
        return g
    if o["kind"] == "extrude_z":                       # (x,y) polygon (+ optional holes) extruded between z0 and z1
        from shapely.geometry import Polygon
        poly = Polygon([(float(a), float(b)) for a, b in o["polygon"]],
                       [[(float(a), float(b)) for a, b in h] for h in o.get("holes", [])]).buffer(0)
        if poly.geom_type != "Polygon":
            poly = max(poly.geoms, key=lambda q: q.area)
        g = trimesh.creation.extrude_polygon(poly, height=float(o["z1"]) - float(o["z0"]))
        g.apply_translation([0, 0, float(o["z0"])])
        if g.volume < 0:
            g.invert()
        return g
    raise ValueError(f"unknown solid kind {o['kind']!r}")


# ----------------------------------------------------------------------------- main entry
def apply_ops(mesh, ops, preset=None, protect_pad=0.05):
    """Apply ops in order. Returns (new_mesh, report dict)."""
    log, warn = [], []
    orig = mesh.copy()
    protect = []
    for p in (preset or []) + [o for o in ops if o.get("type") == "protect"]:
        if p["shape"] == "cyl":
            protect.append(("cyl", p))
        elif p["shape"] == "box":
            protect.append(("box", p))
    pending = []
    cur = mesh
    transform_total = np.eye(4)
    has_transform = any(o.get("type") == "transform" for o in ops)
    if has_transform:
        if len(ops) > 1:
            warn.append("re-orientation should be applied on its own; protect regions were skipped this time")
        protect = []

    def flush():
        nonlocal cur, pending
        if pending:
            cur = apply_brushes(cur, pending, log)
            pending = []

    for o in ops:
        t = o.get("type")
        if t == "brush":
            pts = np.asarray(o.get("points_stl", []), float)
            if len(pts) == 0:
                continue
            if o["mode"] == "protect":
                protect.append(("stroke", o))
                continue
            pending.append(o)
        elif t == "prim":
            flush()
            g = prim_mesh(o["shape"], o["matrix_stl"])
            cur = U([cur, _fuse(g)]) if o.get("op", "ADD") == "ADD" else D([cur, g])
            log.append(f"{o.get('op', 'ADD')} {o['shape']} ({g.volume:.0f} mm3)")
        elif t == "hull":
            flush()
            v = np.asarray(o["vertices_stl"], float)
            if len(v) < 4:
                warn.append(f"hull with {len(v)} nodes has no volume - skipped (needs >= 4 nodes)")
                continue
            g = trimesh.convex.convex_hull(v)
            if g.volume < 1e-3:
                warn.append("hull nodes are flat (no volume) - skipped")
                continue
            cur = U([cur, _fuse(g)]) if o.get("op", "ADD") == "ADD" else D([cur, g])
            log.append(f"{o.get('op', 'ADD')} hull of {len(v)} nodes ({g.volume:.0f} mm3)")
        elif t == "vertex_moves":
            flush()
            V = cur.vertices.copy()
            moved = 0
            for mv in o.get("moves", []):
                a = np.asarray(mv["from_stl"], float); b = np.asarray(mv["to_stl"], float)
                idx = np.where(np.linalg.norm(V - a, axis=1) < 2e-3)[0]
                if len(idx) == 0:
                    idx = np.array([np.argmin(np.linalg.norm(V - a, axis=1))])
                    if np.linalg.norm(V[idx[0]] - a) > 0.02:
                        warn.append(f"vertex {a.round(2).tolist()} not found - skipped")
                        continue
                V[idx] = b; moved += 1
            test = trimesh.Trimesh(V, cur.faces, process=False)
            if test.is_volume:
                cur = test
                log.append(f"moved {moved} vertex group(s)")
            else:
                try:
                    cur = U([test, trimesh.creation.box(extents=[1e-3] * 3)])   # let manifold resolve it
                    log.append(f"moved {moved} vertex group(s) (self-intersection resolved)")
                except Exception:
                    warn.append("vertex moves made the mesh invalid - skipped")
        elif t == "solid":
            flush()
            g = solid_mesh(o)
            if g is None or g.is_empty or len(g.faces) == 0 or abs(g.volume) < 1e-6:
                continue                                   # e.g. an intersection that came out empty
            cur = U([cur, g]) if o.get("op", "ADD") == "ADD" else D([cur, g])
            log.append(f"{o.get('op', 'ADD')} {o['kind']} ({abs(g.volume):.0f} mm3)")
        elif t == "smooth_mesh":
            flush()
            sm, msg, ok = smooth_region(cur, o, protect)
            if ok:
                cur = sm; log.append(msg)
            else:
                warn.append("smoothing produced an invalid mesh - skipped")
        elif t == "protect":
            continue
        elif t == "transform":
            flush()
            R3 = np.asarray(o["R"], float).reshape(3, 3)
            if abs(np.linalg.det(R3) - 1) > 1e-3:
                warn.append("transform is not a pure rotation - skipped"); continue
            c = cur.bounds.mean(0); z0 = cur.bounds[0][2]
            M = np.eye(4); M[:3, :3] = R3; M[:3, 3] = c - R3 @ c
            cur = cur.copy(); cur.apply_transform(M)
            M2 = np.eye(4); M2[2, 3] = z0 - cur.bounds[0][2]
            cur.apply_transform(M2)
            transform_total = M2 @ M @ transform_total
            log.append("re-oriented the part (rigid rotation, nothing else changed)")
        else:
            warn.append(f"unknown op type {t!r} - skipped")
    flush()

    # exact restore of protected regions: (cur - P) U (orig ∩ P+)
    if protect:
        def vol(item, pad):
            kind, p = item
            if kind == "cyl":
                return cyl_between(p["p0"], p["p1"], p["r"] + pad)
            if kind == "box":
                return box_minmax(np.asarray(p["min"]) - pad, np.asarray(p["max"]) + pad)
            pts = np.asarray(p["points_stl"], float); r = float(p["radius"]) + pad
            caps = [capsule(pts[i], pts[i + 1], r) for i in range(len(pts) - 1)] or [capsule(pts[0], pts[0], r)]
            return U(caps) if len(caps) > 1 else caps[0]
        P0 = U([vol(it, 0.0) for it in protect]) if len(protect) > 1 else vol(protect[0], 0.0)
        P1 = U([vol(it, protect_pad) for it in protect]) if len(protect) > 1 else vol(protect[0], protect_pad)
        cur = U([D([cur, P0]), I([orig, P1])])
        log.append(f"restored {len(protect)} protected region(s) exactly")

    cur, loose_v, n_loose, n_voids = single_body(cur)
    if n_voids:
        log.append(f"filled {n_voids} tiny internal void(s) left by the splice")
    if n_loose:
        (warn if loose_v > 1.0 else log).append(
            f"removed {n_loose} loose fragment(s), {loose_v:.2f} mm3 total"
            + (" - an ADD shape/stroke did not touch the part; move it into the surface" if loose_v > 1.0 else ""))
    cur = heal_pinches(cur, log)
    rt = _roundtrip(cur)                                          # what a slicer will see
    report = {
        "watertight": bool(rt.is_watertight and rt.is_volume),
        "faces": int(len(cur.faces)),
        "volume_mm3": round(float(cur.volume), 1),
        "volume_before_mm3": round(float(orig.volume), 1),
        "overhang_mm2": round(overhang_mm2(cur), 1),
        "overhang_before_mm2": round(overhang_mm2(orig), 1),
        "bounds": np.round(cur.bounds, 2).tolist(),
        "log": log, "warnings": warn,
        "transform": transform_total.round(9).tolist() if has_transform else None,
    }
    return cur, report


def main(argv):
    if len(argv) < 4:
        print(__doc__); return 2
    preset = None
    if "--preset" in argv:
        preset = json.load(open(argv[argv.index("--preset") + 1]))["protect"]
    m = load_mesh(argv[1])
    ops = json.load(open(argv[2]))
    ops = ops.get("ops", ops) if isinstance(ops, dict) else ops
    out, rep = apply_ops(m, ops, preset)
    out.export(argv[3])
    print(json.dumps(rep, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
