"""Tear-off (frangible) supports placed exactly where the slicer's tree-support algorithm wants support.

Idea (like the tear strip of a reusable mailer / Slant 3D support fins): thin vertical walls hold the part up,
but touch it only through a perforated line - a one-layer air gap bridged by small pins with a necked tip.
Pull the tab and the pins snap one after another; the part surface is not torn.

Where: OrcaSlicer's own tree supports (the support preview STL extracted from its G-code) tell us where support
is needed. Every place a tree touches the part becomes a "contact"; contacts are grouped into zones, and each zone
gets a braced wall grid whose top follows the real underside and whose foot stands on the bed or on the part.

Design rules (from the strength model, PETG):
  * pin necked to 0.5 mm at the joint (39 % of the pin body) -> breaks at the joint, not in the part
  * walls form closed cells (no free wall strips) -> no wobble under the nozzle
  * one-layer air gap (0.2 mm) under the part and above a part it stands on
"""
import math
import numpy as np
import trimesh
from shapely.geometry import LineString, MultiPoint, Point, box
from shapely.ops import unary_union
from scipy.spatial import cKDTree

WALL = 0.6        # wall = one wide extrusion line
GAP = 0.2         # one layer: the perforation
PIN = 0.8         # pin body
NECK = 0.5        # pin tip at the joint (weak point by design)
NECK_H = 0.4      # height of the necked tip
PIN_PITCH = 4.0   # pins along a wall
CELL = 8.0        # closed cell size of the wall grid
STEP = 0.5        # wall is built from slices this long (follows sloped / curved surfaces)
MIN_H = 1.0       # do not build supports shorter than this (the slicer bridges it)


# ----------------------------------------------------------------------------- where the slicer puts support
def slicer_contacts(part, tree, reach=1.2):
    """Points (x, y, z_underside) where the slicer's tree support touches the part from below."""
    pts = tree.vertices                                                  # support preview = extrusion ribbons (no top faces)
    if len(pts) == 0:
        return np.zeros((0, 3))
    loc, idx, _ = part.ray.intersects_location(pts + [0, 0, 0.01], np.tile([0, 0, 1.0], (len(pts), 1)),
                                               multiple_hits=False)
    keep = (loc[:, 2] - pts[idx, 2]) < reach
    c = loc[keep]
    if len(c) == 0:
        return c
    q = np.round(c / [0.5, 0.5, 0.25])                                   # thin out duplicates
    _, first = np.unique(q, axis=0, return_index=True)
    return c[first]


def group_contacts(c, link=3.0, dz=1.5, min_pts=3):
    """Connected groups of contacts (close in XY and in height) -> zones."""
    if len(c) == 0:
        return []
    t = cKDTree(c * [1, 1, link / dz])
    pairs = t.query_pairs(link)
    parent = list(range(len(c)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    for i, j in pairs:
        a, b = find(i), find(j)
        if a != b:
            parent[a] = b
    groups = {}
    for i in range(len(c)):
        groups.setdefault(find(i), []).append(i)
    return [c[g] for g in groups.values() if len(g) >= min_pts]


# ----------------------------------------------------------------------------- geometry helpers
def _inside(part, pts, batch=2000):
    """Point-in-solid by ray parity (trimesh.contains needs far too much memory on large point sets)."""
    pts = np.asarray(pts, float)
    out = np.zeros(len(pts), bool)
    d = np.array([0.0123, 0.0071, 1.0]); d /= np.linalg.norm(d)            # slightly skewed: avoids edge hits
    for a in range(0, len(pts), batch):
        p = pts[a:a + batch]
        _, ray_idx = part.ray.intersects_id(p, np.tile(d, (len(p), 1)), multiple_hits=True)
        cnt = np.bincount(ray_idx, minlength=len(p))
        out[a:a + batch] = cnt % 2 == 1
    return out


def _ray(part, xy, z, direction):
    """First hit straight up/down from (x, y, z); returns z or nan."""
    out = np.full(len(xy), np.nan)
    if len(xy) == 0:
        return out
    o = np.c_[xy, np.full(len(xy), z)]
    loc, idx, _ = part.ray.intersects_location(o, np.tile([0, 0, direction], (len(o), 1)), multiple_hits=False)
    if len(idx):
        out[idx] = np.asarray(loc).reshape(-1, 3)[:, 2]
    return out


def _ray_from(part, o, direction):
    out = np.full(len(o), np.nan)
    if len(o) == 0:
        return out
    loc, idx, _ = part.ray.intersects_location(np.asarray(o, float), np.tile([0, 0, direction], (len(o), 1)), multiple_hits=False)
    if len(idx):
        out[idx] = np.asarray(loc).reshape(-1, 3)[:, 2]
    return out


def _underside_region(part, pts, reach=3.0):
    """XY footprint of the part's real downward-facing faces around these contacts - its outline IS the overhang
    edge, so walls and corner posts can sit exactly on it."""
    from shapely.geometry import Polygon as _P
    zc = float(np.median(pts[:, 2]))
    n = part.face_normals; c = part.triangles_center
    cand = np.where((n[:, 2] < -0.3) & (c[:, 2] > pts[:, 2].min() - 1.0) & (c[:, 2] < pts[:, 2].max() + 1.0))[0]
    if len(cand) == 0:
        return None
    d, _ = cKDTree(pts[:, :2]).query(c[cand, :2])
    cand = cand[d < reach]
    tris = [_P(part.triangles[k][:, :2]) for k in cand]
    tris = [t for t in tris if t.is_valid and t.area > 1e-6]
    if not tris:
        return None
    reg = unary_union(tris).buffer(0.01).buffer(-0.01)
    return reg if not reg.is_empty else None


def _corner_slices(region, ln=0.8):
    """One short wall slice exactly at every corner (vertex) of the overhang outline, so corners get a post."""
    out = []
    inner = region.buffer(-WALL / 2, join_style=2)
    for g in (inner.geoms if hasattr(inner, "geoms") else [inner]):
        for ring in [g.exterior] + list(g.interiors):
            P = np.array(ring.coords)[:-1]
            if len(P) < 3:
                continue
            for i in range(len(P)):
                a, b, c = P[i - 1], P[i], P[(i + 1) % len(P)]
                v1, v2 = b - a, c - b
                n1, n2 = np.linalg.norm(v1), np.linalg.norm(v2)
                if n1 < 1e-6 or n2 < 1e-6:
                    continue
                turn = math.degrees(math.acos(np.clip(np.dot(v1, v2) / (n1 * n2), -1, 1)))
                if turn > 20:                                           # a real corner, not a smooth curve point
                    ang = math.atan2(v1[1] / n1 + v2[1] / n2, v1[0] / n1 + v2[0] / n2)
                    out.append((float(b[0]), float(b[1]), ang, ln))
    return out


def _grid_lines(region):
    """Closed-cell wall grid inside a region (plus its outline)."""
    inner = region.buffer(-WALL / 2, join_style=2)                    # perimeter wall flush with the edge (0 mm)
    if inner.is_empty:
        return []
    lines = []
    for g in (inner.geoms if hasattr(inner, "geoms") else [inner]):
        lines.append(g.exterior)
    x0, y0, x1, y1 = inner.bounds
    nx = max(1, int(round((x1 - x0) / CELL))); ny = max(1, int(round((y1 - y0) / CELL)))
    for i in range(1, nx):
        x = x0 + (x1 - x0) * i / nx
        lines.append(LineString([(x, y0 - 1), (x, y1 + 1)]).intersection(inner))
    for j in range(1, ny):
        y = y0 + (y1 - y0) * j / ny
        lines.append(LineString([(x0 - 1, y), (x1 + 1, y)]).intersection(inner))
    return [l for l in lines if not l.is_empty]


def _samples(lines, step):
    pts = []
    for l in lines:
        for seg in (l.geoms if hasattr(l, "geoms") else [l]):
            if seg.length < 1e-6:
                continue
            n = max(1, int(math.ceil(seg.length / step)))
            p = [seg.interpolate(i / n, normalized=True) for i in range(n + 1)]
            for a, b in zip(p[:-1], p[1:]):
                pts.append(((a.x + b.x) / 2, (a.y + b.y) / 2, math.atan2(b.y - a.y, b.x - a.x), a.distance(b)))
    return pts


def _box(cx, cy, ang, length, width, z0, z1):
    b = trimesh.creation.box(extents=[length, width, z1 - z0])
    T = trimesh.transformations.rotation_matrix(ang, [0, 0, 1])
    T[:3, 3] = [cx, cy, (z0 + z1) / 2]
    b.apply_transform(T)
    return b


# ----------------------------------------------------------------------------- one zone
def build_zone(part, pts, bed_z):
    region = _underside_region(part, pts)
    if region is None or region.is_empty:
        region = unary_union([Point(x, y).buffer(2.0, 12) for x, y, _ in pts]).buffer(1.0).buffer(-1.0)
    lines = _grid_lines(region)
    segmented = False
    holes = [h for g in (region.geoms if hasattr(region, "geoms") else [region]) for h in g.interiors]
    centre = None
    if holes:
        from shapely.geometry import Polygon as _Poly
        centre = _Poly(max(holes, key=lambda h: _Poly(h).area)).centroid.coords[0]
    else:                                                               # open ring that still wraps > 300 degrees
        hc = region.convex_hull.centroid
        if not region.buffer(0.5).contains(hc):
            b = np.array([p for g in (region.geoms if hasattr(region, "geoms") else [region]) for p in g.exterior.coords])
            ang = np.sort(np.degrees(np.arctan2(b[:, 1] - hc.y, b[:, 0] - hc.x)) % 360)
            gap = max(np.max(np.diff(ang)) if len(ang) > 1 else 360, 360 - ang[-1] + ang[0])
            if 360 - gap > 300:
                centre = (hc.x, hc.y)
    if centre is not None and lines:
        # the zone wraps around something (e.g. a bearing tower): cut it into C-segments with 2 mm radial gaps
        # so every piece can slide straight out sideways instead of being trapped around the obstacle
        cx, cy = centre
        R = max(region.bounds[2] - region.bounds[0], region.bounds[3] - region.bounds[1])
        cut = unary_union([LineString([(cx, cy), (cx + R * math.cos(a), cy + R * math.sin(a))]).buffer(1.0, cap_style=2)
                           for a in (math.pi / 4, 3 * math.pi / 4, 5 * math.pi / 4, 7 * math.pi / 4)])
        lines = [l.difference(cut) for l in lines]
        lines = [l for l in lines if not l.is_empty]
        segmented = True
    if not lines:
        return [], {}
    zc = float(np.median(pts[:, 2]))
    samp = _samples(lines, STEP)
    corners = _corner_slices(region)
    samp = samp + corners
    if not samp:
        return [], {}

    def evaluate(sl):
        """top, foot, on_part, ok for a list of wall slices (cx, cy, ang, length)."""
        xy = np.array([(q[0], q[1]) for q in sl])
        below = _ray(part, xy, zc - 0.6, -1)                             # what it stands on: part ...
        on_part = np.isfinite(below)
        start = np.where(on_part, below + 0.05, zc - 3.0)               # look up from the surface below (narrow gaps)
        top = _ray_from(part, np.c_[xy, start], +1)                      # underside above each slice
        foot = np.where(on_part, below + GAP + NECK_H, bed_z)           # ... or the bed
        first_up = _ray_from(part, np.c_[xy, foot + 0.05], +1)
        probes = []                                                      # side clearance: corners (+0.2 mm) at 1/4..3/4
        for (cx, cy, ang, ln), zf0, zt0 in zip(sl, foot, np.nan_to_num(top)):
            ca, sa = math.cos(ang), math.sin(ang)
            for u in (-ln / 2 - 0.2, ln / 2 + 0.2):
                for v in (-WALL / 2 - 0.2, WALL / 2 + 0.2):
                    wt = zt0 - GAP - NECK_H
                    for zz in (zf0 + 0.25 * (wt - zf0), zf0 + 0.5 * (wt - zf0), zf0 + 0.75 * (wt - zf0),
                               wt - 1.5, wt - 0.3):                     # incl. just under the wall top
                        probes.append((cx + u * ca - v * sa, cy + u * sa + v * ca, max(zz, zf0 + 0.05)))
        inside = _inside(part, probes).reshape(len(sl), -1).any(axis=1)
        ok = (np.isfinite(top) & np.isfinite(first_up) & (np.abs(first_up - top) < 0.05) & ~inside
              & (np.nan_to_num(top) - GAP - NECK_H - foot >= MIN_H) & (np.nan_to_num(top, nan=1e9) <= zc + 4.0))
        return top, foot, on_part, ok

    top, foot, on_part, ok = evaluate(samp)
    # corners / next to vertical faces: a rejected slice is nudged sideways (away from the face) and retried,
    # instead of leaving the corner unsupported
    bad = np.where(~ok)[0]
    for shift in (0.5, -0.5, 1.0, -1.0):
        if len(bad) == 0:
            break
        cand = []
        for i in bad:
            cx, cy, ang, ln = samp[i]
            cand.append((cx - shift * math.sin(ang), cy + shift * math.cos(ang), ang, ln))
        t2, f2, o2, k2 = evaluate(cand)
        for j, i in enumerate(bad):
            if k2[j]:
                samp[i] = cand[j]; top[i] = t2[j]; foot[i] = f2[j]; on_part[i] = o2[j]; ok[i] = True
        bad = np.where(~ok)[0]

    bodies, pins, n_pins = [], [], 0
    def pin(cx, cy, ang, zt, zf, op):
        wall_top = zt - GAP - NECK_H
        pins.append(_box(cx, cy, ang, PIN, PIN, wall_top - 0.3, wall_top + 0.01))
        pins.append(_box(cx, cy, ang, NECK, NECK, wall_top, zt + 0.1))
        if op:                                                           # necked foot on the part below
            pins.append(_box(cx, cy, ang, NECK, NECK, zf - NECK_H - GAP - 0.1, zf + 0.01))
    run = PIN_PITCH
    for i, ((cx, cy, ang, ln), zt, zf, op) in enumerate(zip(samp, top, foot, on_part)):
        if not ok[i]:
            run = PIN_PITCH                                              # next wall run starts with a pin
            continue
        bodies.append(_box(cx, cy, ang, ln + 0.05, WALL, zf, zt - GAP - NECK_H))
        run += ln
        end_of_run = (i + 1 >= len(samp)) or (not ok[i + 1])
        if run >= PIN_PITCH or end_of_run:                               # pins: run start, every 4 mm, and run end
            run = 0.0
            pin(cx, cy, ang, zt, zf, op)
            n_pins += 1
    if not bodies:                                                      # tiny spot: one snap-off post instead
        post = _single_post(part, pts, bed_z, zc)
        if post is None:
            return [], {}
        return post, {"z_underside": round(zc, 1), "area_mm2": round(region.area, 0), "pins": 1, "stands_on": "post",
                      "c_segments": False, "volume_mm3": round(sum(b.volume for b in post), 1)}
    info = {"z_underside": round(zc, 1), "area_mm2": round(region.area, 0), "pins": n_pins,
            "stands_on": "part" if on_part.mean() > 0.5 else "bed", "c_segments": segmented,
            "volume_mm3": round(sum(b.volume for b in bodies + pins), 0)}
    return bodies + pins, info


def _single_post(part, pts, bed_z, zc, side=0.8):
    """A single 0.8 mm column with necked ends under a small overhang spot; tries positions around the spot."""
    cx, cy = np.median(pts[:, 0]), np.median(pts[:, 1])
    cands = [(cx, cy)] + [(cx + r * math.cos(a), cy + r * math.sin(a)) for r in (0.5, 1.0, 1.5) for a in np.linspace(0, 2 * math.pi, 8, endpoint=False)]
    for x, y in cands:
        below = _ray(part, np.array([[x, y]]), zc - 0.6, -1)[0]
        top = _ray_from(part, np.array([[x, y, below + 0.05 if np.isfinite(below) else zc - 3.0]]), +1)[0]
        if not np.isfinite(top) or top > zc + 4.0:
            continue
        on_part = np.isfinite(below)
        foot = below + GAP + NECK_H if on_part else bed_z
        wall_top = top - GAP - NECK_H
        if wall_top - foot < MIN_H:
            continue
        if abs(_ray_from(part, np.array([[x, y, foot + 0.05]]), +1)[0] - top) > 0.05:
            continue
        probes = [(x + dx, y + dy, z) for dx in (-0.6, 0.6) for dy in (-0.6, 0.6)
                  for z in np.linspace(foot + 0.1, wall_top - 0.1, 5)]
        if _inside(part, probes).any():
            continue
        out = [_box(x, y, 0.0, side, side, foot, wall_top), _box(x, y, 0.0, NECK, NECK, wall_top - 0.01, top + 0.1)]
        if on_part:
            out.append(_box(x, y, 0.0, NECK, NECK, below - 0.1, foot + 0.01))
        return out
    return None


def build_from_contacts(part, contacts, bed_z=None):
    """Tear-offs for given contact points (e.g. the spots Orca still supported in the previous round)."""
    bed_z = part.bounds[0][2] if bed_z is None else bed_z
    allb, report = [], []
    for z in sorted(group_contacts(contacts, min_pts=1), key=len, reverse=True):
        b, info = build_zone(part, z, bed_z)
        if b:
            allb += b
            report.append(info)
    return (trimesh.util.concatenate(allb) if allb else None), report


def build(part, tree, bed_z=None, keep=None):
    """Tear-off supports for `part` wherever `tree` (slicer tree-support preview) touches it.
    keep(points) -> bool can limit it to some zones (e.g. only inside holes)."""
    bed_z = part.bounds[0][2] if bed_z is None else bed_z
    c = slicer_contacts(part, tree)
    zones = group_contacts(c)
    if keep is not None:
        zones = [z for z in zones if keep(z)]
    allb, report = [], []
    for z in sorted(zones, key=len, reverse=True):
        b, info = build_zone(part, z, bed_z)
        if b:
            allb += b
            report.append(info)
    return (trimesh.util.concatenate(allb) if allb else None), report, len(c)
