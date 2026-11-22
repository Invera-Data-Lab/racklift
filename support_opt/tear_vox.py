"""Tear-off supports from a slicer-style layer analysis (replaces the contact-point heuristics for coverage).

1. Rasterise the part per layer (LAYER mm) on an XY grid (PITCH mm): occ[k, i, j] = material at that cell.
2. A cell needs support at layer k if it is material there, but further than d = LAYER / tan(ANGLE) from any
   material of layer k-1 (ANGLE = overhang threshold from horizontal; Orca uses 30 deg with our settings).
   Edges, corners and vertices fall out exactly - there is no contact-point guessing.
3. Each such cell gets a column from what is below (bed or the part) up to one layer under it (0.2 mm snap gap).
4. Columns become tear-off structure: a perimeter that follows the supported area's edge exactly (0 mm inset,
   every corner included) + an inner wall grid; thin pins (1 cell) cross the gaps at every corner and every ~4 mm.
   Walls are WALL_CELLS cells thick, pins 1 cell -> the pin is the weak point (necked by construction).
5. extra_points (x, y, z_underside) force support at given spots (used by the Orca refine loop).
"""
import math
import numpy as np
import trimesh
from shapely.geometry import Polygon
from shapely import contains_xy
from scipy import ndimage

LAST = {}            # internals of the last build (brace cells etc.) for fill_candidates.py
PITCH = 0.4          # XY grid (mm)
LAYER = 0.2          # Z layer (mm) - same as the print
ANGLE = 30.0         # overhang threshold from horizontal (Orca support_threshold_angle)
BRACE_MAX = 30.0     # longest 45-deg brace (mm of drop) leaning on a side wall of the part
BRACE_MIN_SAVING = 3.0  # only consider a brace when the column would be taller than this (mm)
MIN_HEIGHT = 1.0     # every tear-off piece / column is at least this tall (mm) - something to grip and pull
FOOT_GAP_LAYERS = 2  # gap under a foot that stands on the part (0.3-0.5 mm in the model, 2 empty print layers)
GAP_LAYERS = 1       # snap gap between support top and the part (1 layer = 0.2 mm)
WALL_CELLS = 1       # wall thickness in cells (0.4 mm = one extrusion line, like a slicer's support lines)
CELL = 6.0           # inner wall grid spacing (mm) - the part bridges across each open cell
PIN_EVERY = 4.0      # pins along walls (mm)
ZIGZAG = 3.0         # spacing (mm) of the zig-zag body walls (accordion, peels like a strip)
TRUNK = 12.0         # body wall grid spacing (mm) under the interface
CHUNK = 24.0         # removability: no support piece larger than this (mm) - split by gaps
SLENDER_CELLS = 40   # a whole piece whose footprint is smaller than this (cells, 6.4 mm2) is a pillar
SLENDER_MIN_H = 10.0 # ...and at least this tall (mm)
FLARE_LAYERS = 12    # +1 cell of foot every 12 layers (2.4 mm) going down
FLARE_MAX = 5        # foot grows at most 5 cells (2 mm) each side
REACH = 0.6          # a piece whose top is further than this under the part supports nothing: deleted
MIN_PIECE_CELLS = 6  # a support piece with a smaller footprint (cells, ~1 mm2) is a needle: deleted
BRIDGE_MAX = 5.0     # an overhang anchored on two opposite sides within this span (mm) is a bridge: no support
SIDE_GAP_CELLS = 2   # XY clearance to the part's vertical faces (cells -> 0.8 mm)
GAP_CELLS = 2        # width of the split gaps (cells -> 0.8 mm, a trivial bridge)


def preview(mesh):
    """Light copy for the VIEWER only (never sliced / printed): marching cubes puts a triangle on every 0.2 mm of
    every wall; quadric decimation to ~1/12 keeps the look. The full mesh goes into the print 3MF."""
    try:
        if len(mesh.faces) > 60000:
            return mesh.simplify_quadric_decimation(face_count=len(mesh.faces) // 12)
    except Exception:
        pass
    return mesh


def _occupancy(m, xs, ys, zs):
    """Material per layer. Each closed body is filled on its own (even-odd is only valid inside one closed body) and
    the bodies are OR-ed: overlapping shells (a boss modelled as its own body through a plate) stay solid."""
    bodies = m.split(only_watertight=False) if m.body_count > 1 else [m]
    occ = None
    for b in bodies:
        o = _occupancy_one(b, xs, ys, zs)
        occ = o if occ is None else (occ | o)
    return occ


def _occupancy_one(m, xs, ys, zs):
    X, Y = np.meshgrid(xs, ys, indexing="ij")
    flatx, flaty = X.ravel(), Y.ravel()
    occ = np.zeros((len(zs), len(xs), len(ys)), bool)
    for k, z in enumerate(zs):
        sec = m.section(plane_origin=[0, 0, z], plane_normal=[0, 0, 1])
        if sec is None:
            continue
        par = np.zeros(flatx.size, np.int32)
        for d in sec.discrete:
            if len(d) < 3:
                continue
            p = Polygon(d[:, :2])
            if not p.is_valid:
                p = p.buffer(0)
            if p.is_empty:
                continue
            par += contains_xy(p, flatx, flaty).astype(np.int32)
        occ[k] = (par % 2 == 1).reshape(X.shape)
    return occ


def _make_removable(walls, xs, ys, occ):
    """Split the support into pieces that can always be pulled out:
    (1) a piece whose footprint encloses something (ring / frame around a tower or boss) is cut by gaps through
        the enclosed area's centre in X and Y -> C-shaped pieces that slide out sideways;
    (2) large grids are split every CHUNK mm so no piece is bigger than CHUNK x CHUNK.
    Gaps are vertical (all layers) and GAP_CELLS wide."""
    foot = walls.any(axis=0)
    ni, nj = foot.shape
    cut = np.zeros_like(foot)
    I, J = np.meshgrid(np.arange(ni), np.arange(nj), indexing="ij")
    n_chunk = max(4, int(round(CHUNK / PITCH)))
    cut |= ((I % n_chunk) < GAP_CELLS) | ((J % n_chunk) < GAP_CELLS)
    lab, n = ndimage.label(foot)
    rings = 0
    for c in range(1, n + 1):
        comp = lab == c
        ks_c = np.nonzero(walls[:, comp].any(axis=1))[0]
        filled = ndimage.binary_fill_holes(comp)
        holes = filled & ~comp
        hl, hn = ndimage.label(holes)
        for h in range(1, hn + 1):
            hm = hl == h
            if hm.sum() < 4:
                continue
            # trapped only if, at the SAME layer, part material is inside the hole AND the support closes around
            # it there (a frame round a post). Part material above or below the frame does not trap it.
            ring = ndimage.binary_dilation(hm, iterations=WALL_CELLS + 1) & comp
            nring = max(int(ring.sum()), 1)
            trapped = False
            for k in ks_c:
                if occ[k][hm].any() and walls[k][ring].sum() >= 0.8 * nring:
                    trapped = True; break
            # a closed ring (a piece with only one or two openings - a collar round a hole / boss) is always cut:
            # a full ring cannot bend; 4 arcs each bend inward and snap off. Grids (many cells) are not ring-cut;
            # they are already split into CHUNK pieces.
            if hn <= 2:
                trapped = True
            if not trapped:
                continue                                                 # nothing is trapped: keep the piece whole
            ci, cj = [int(round(v)) for v in ndimage.center_of_mass(hm)]
            ii, jj = np.nonzero(comp)
            # cut lines through the enclosed area's centre, across the whole piece
            cut[min(ii):max(ii) + 1, max(cj - GAP_CELLS // 2, 0):cj + GAP_CELLS - GAP_CELLS // 2] |= comp[min(ii):max(ii) + 1, max(cj - GAP_CELLS // 2, 0):cj + GAP_CELLS - GAP_CELLS // 2]
            cut[max(ci - GAP_CELLS // 2, 0):ci + GAP_CELLS - GAP_CELLS // 2, min(jj):max(jj) + 1] |= comp[max(ci - GAP_CELLS // 2, 0):ci + GAP_CELLS - GAP_CELLS // 2, min(jj):max(jj) + 1]
            rings += 1
    out = walls & ~cut[None, :, :]
    pieces = ndimage.label(out.any(axis=0))[1]
    return out, pieces, rings


CARRY_LAYERS = 10    # an inner wall from above runs at most this many layers (2 mm) further down
IFACE_LAYERS = 2     # interface layers at the top of each column
IFACE_GAP = 2.0      # interface line spacing (mm)


def _well_composed(v):
    """No two cells may touch only along an edge or at a corner (marching cubes turns those into zero-width
    slivers -> slicer error 'negative spacing'). Fill one bridging cell for every such contact, in all 3 planes."""
    v = v.copy()
    for _ in range(3):
        changed = False
        for ax in ((1, 2), (0, 1), (0, 2)):                           # planes: XY, Z-X, Z-Y
            a, b = ax
            sl = lambda i0, j0: tuple(slice(i0, -1 if i0 == 0 else None) if d == a else
                                      slice(j0, -1 if j0 == 0 else None) if d == b else slice(None) for d in range(3))
            p00, p11, p01, p10 = v[sl(0, 0)], v[sl(1, 1)], v[sl(0, 1)], v[sl(1, 0)]
            d1 = p00 & p11 & ~p01 & ~p10                                 # diagonal only
            d2 = p01 & p10 & ~p00 & ~p11
            if d1.any() or d2.any():
                v[sl(0, 1)] |= d1                                        # fill one of the two empty cells
                v[sl(0, 0)] |= d2
                changed = True
        if not changed:
            break
    return v


def _dir_dist(a, axis, forward):
    """Cells from each cell to the nearest True of `a` along +axis (forward) or -axis; large if none."""
    b = np.moveaxis(a, axis, -1)
    n = b.shape[-1]
    idx = np.arange(n)
    if forward:
        pos = np.where(b, idx, n * 10)
        nxt = np.minimum.accumulate(pos[..., ::-1], axis=-1)[..., ::-1]
        d = nxt - idx
    else:
        pos = np.where(b, idx, -n * 10)
        prv = np.maximum.accumulate(pos, axis=-1)
        d = idx - prv
    return np.moveaxis(d, -1, axis)


def bridged(below, cells_max):
    """True where a cell has part material (layer below) on BOTH sides along X or along Y within cells_max total."""
    sx = _dir_dist(below, 0, True) + _dir_dist(below, 0, False)
    sy = _dir_dist(below, 1, True) + _dir_dist(below, 1, False)
    return (sx <= cells_max) | (sy <= cells_max)


def _brace_path(occ, cache, top, i, j, max_drop):
    """45-deg path from support cell (top, i, j) down to the nearest part wall it can reach: drop m layers, reach
    m * LAYER mm sideways. Returns [((k, i, j), is_root), ...] or None (no wall in reach / path hits the part)."""
    ratio = LAYER / PITCH                                                # cells sideways per layer at 45 deg
    for m in range(max(2, int(MIN_HEIGHT / LAYER)), max_drop + 1):
        kk = top - m
        if kk < 0:
            return None
        if not occ[kk].any():
            continue
        if kk not in cache:
            d, ind = ndimage.distance_transform_edt(~occ[kk], return_indices=True)
            cache[kk] = (d.astype(np.float32), ind.astype(np.int32))
        d, ind = cache[kk]
        reach = m * ratio
        if d[i, j] > reach or d[i, j] < 1.0:
            continue
        ai, aj = int(ind[0, i, j]), int(ind[1, i, j])
        path = []
        n_root = SIDE_GAP_CELLS * 2 + 2                                  # last cells: within the side gap -> root
        for s_ in range(m + 1):
            f = min(1.0, (s_ * ratio) / max(d[i, j], 1e-6))              # move toward the wall at 45 deg, then down
            pi = int(round(i + (ai - i) * f * (1 - 1.0 / max(d[i, j], 1.0))))
            pj = int(round(j + (aj - j) * f * (1 - 1.0 / max(d[i, j], 1.0))))
            pk = top - s_
            if occ[pk, pi, pj]:
                return None                                              # would cut through the part
            path.append(((pk, pi, pj), s_ >= m + 1 - n_root))
        return path
    return None


def _zigzag(s, I, J, n):
    """Peelable body pattern for one layer: parallel walls every n cells along Y, joined ALTERNATELY at their two
    ends (accordion). No closed cell, no full ring round the outline - grab one end and peel it off like a strip.
    Edges parallel to the walls are kept (they are walls themselves), so outline corners stay supported."""
    if not s.any():
        return s
    lines = s & (I % n == 0)
    inner = ndimage.binary_erosion(s)
    edge = s & ~inner
    up = np.zeros_like(s); up[:, :-1] = s[:, 1:]                        # s continues in +J
    dn = np.zeros_like(s); dn[:, 1:] = s[:, :-1]                        # s continues in -J
    low_end = edge & up & ~dn                                           # end of a wall run at its -J side
    high_end = edge & dn & ~up                                          # end at its +J side
    side = edge & ~low_end & ~high_end                                  # edges parallel to the walls
    seg = (I // n) % 2
    links = (low_end & (seg == 0)) | (high_end & (seg == 1))            # alternate the joining end -> zig-zag
    return lines | links | side


def _is_corner(w, i, j):
    """Wall end or turn at cell (i, j): a vertex of the support outline (not a straight run or a T)."""
    ni, nj = w.shape
    nbr = [(di, dj) for di in (-1, 0, 1) for dj in (-1, 0, 1) if (di or dj)
           and 0 <= i + di < ni and 0 <= j + dj < nj and w[i + di, j + dj]]
    if WALL_CELLS > 1:
        return len(nbr) <= 3
    if len(nbr) <= 1:
        return True                                                     # end of a line
    if len(nbr) == 2:
        (a, b), (c, d) = nbr
        return not (a == -c and b == -d)                               # 2 neighbours not opposite -> a turn
    return False


def build(m, extra_points=None, angle=ANGLE):
    lo, hi = m.bounds
    xs = np.arange(lo[0] - 2 * PITCH, hi[0] + 2 * PITCH, PITCH)
    ys = np.arange(lo[1] - 2 * PITCH, hi[1] + 2 * PITCH, PITCH)
    zs = np.arange(lo[2] + LAYER / 2, hi[2], LAYER)                    # layer mid-heights
    occ = _occupancy(m, xs, ys, zs)
    nk = len(zs)
    allow = (LAYER / math.tan(math.radians(angle))) / PITCH           # allowed overhang per layer, in cells
    need = np.zeros_like(occ)
    forced = np.zeros_like(occ)                                         # spots the Orca check found missing
    for k in range(1, nk):
        if not occ[k].any():
            continue
        dist = ndimage.distance_transform_edt(~occ[k - 1]) if occ[k - 1].any() else np.full(occ[k].shape, 1e9)
        need[k] = occ[k] & (dist > allow + 0.5)
        if need[k].any() and occ[k - 1].any():
            need[k] &= ~bridged(occ[k - 1], int(BRIDGE_MAX / PITCH))       # short spans bridge (PETG, Orca default)
    if extra_points is not None and len(extra_points):
        for x, y, z in extra_points:
            i = int(round((x - xs[0]) / PITCH)); j = int(round((y - ys[0]) / PITCH)); k = int(round((z - zs[0]) / LAYER))
            for di in (-1, 0, 1):
                for dj in (-1, 0, 1):
                    ii, jj = i + di, j + dj
                    if 0 <= ii < len(xs) and 0 <= jj < len(ys):
                        kk = min(max(k, 1), nk - 1)
                        while kk < nk - 1 and not occ[kk, ii, jj]:
                            kk += 1
                        if occ[kk, ii, jj]:
                            need[kk, ii, jj] = True
                            forced[kk, ii, jj] = True
    # columns: from the material below (or the bed) up to GAP_LAYERS under the supported cell
    sup = np.zeros_like(occ)
    pinmask = np.zeros_like(occ)
    brace_root = np.zeros_like(occ)
    brace_mask = np.zeros_like(occ)
    edt_cache = {}
    n_brace = 0
    ks, iis, jjs = np.nonzero(need)
    for k, i, j in zip(ks, iis, jjs):
        top = k - 1 - GAP_LAYERS                                         # last support layer
        below = np.nonzero(occ[:k, i, j])[0]
        if len(below):
            b = below[-1]
            if k - b - 1 <= GAP_LAYERS:
                continue                                                 # tiny step: nothing to support
            bot = b + 1 + FOOT_GAP_LAYERS                                # foot gap above the part (tears off too)
        else:
            bot = 0
        col_h = top - bot + 1
        # 45-deg BRACE: lean on a side wall of the part instead of standing on the bed / a far-down surface, when the
        # brace is shorter than the column (a 10 mm plate edge -> ~10 mm brace instead of a full-height wall)
        if col_h * LAYER > BRACE_MIN_SAVING and top > 0:
            path = _brace_path(occ, edt_cache, top, i, j, min(col_h - 1, int(BRACE_MAX / LAYER)))
            if path is not None:
                for (pk, pi, pj), is_root in path:
                    sup[pk, pi, pj] = True
                    brace_mask[pk, pi, pj] = True
                    if is_root:
                        brace_root[pk, pi, pj] = True
                n_brace += 1
                continue
        if col_h * LAYER >= MIN_HEIGHT - 1e-6:                            # shorter than MIN_HEIGHT: cannot be gripped
            sup[bot:top + 1, i, j] = True
    # forced spots stay solid (5x5 columns = 2 mm), never hollowed out by the grid
    fcol = np.zeros_like(occ)
    for k, i, j in zip(*np.nonzero(forced)):
        fcol[:k, max(i - 2, 0):i + 3, max(j - 2, 0):j + 3] = True
    # keep cells clear of part material beside them (no wall may touch a vertical face)
    # side clearance SIDE_GAP_CELLS (0.8 mm) from any part material at the same layer: a support wall can never weld
    # to a vertical face (PETG fuses across 0.2-0.4 mm). Only the pins touch the part, on purpose.
    # Narrow spots (counterbore steps, slots) where 0.8 mm on both sides leaves no room fall back to 0.4 mm there only.
    near_part = np.zeros_like(occ); near1 = np.zeros_like(occ)
    for k in range(nk):
        if occ[k].any():
            near1[k] = ndimage.binary_dilation(occ[k])
            near_part[k] = ndimage.binary_dilation(occ[k], iterations=SIDE_GAP_CELLS)
    for a in (near_part, near1):
        a[1:] |= occ[:-1]; a[:-1] |= occ[1:]                            # and one layer above / below
    wide = sup & ~near_part
    narrow = sup & ~near1
    for k in range(nk):
        if narrow[k].any():
            lab, n = ndimage.label(narrow[k])
            has_wide = np.zeros(n + 1, bool); has_wide[np.unique(lab[wide[k]])] = True
            keep_narrow = ~has_wide[lab] & (lab > 0)                     # region where 0.8 mm would leave nothing
            near_part[k] &= ~keep_narrow
    sup &= ~(near_part & ~brace_root)                                    # brace roots lean on the wall (tear joint)
    LAST.clear(); LAST.update(brace=brace_mask, occ=occ, near=near_part, xs=xs, ys=ys, zs=zs)   # for fill_candidates
    if not sup.any():
        return None, {"cells": 0}
    # tear-off structure (like a slicer's own support, but designed to peel):
    #   body      = perimeter band of the supported footprint (0 mm inset, all corners) + sparse TRUNK wall grid
    #   interface = top IFACE_LAYERS layers: single lines every IFACE_GAP mm (alternating X / Y) spanning the
    #               body walls, 0.2 mm under the part -> flat surface for the part's underside, peels off
    #   every wall continues straight down to whatever is below (nothing floats)
    I, J = np.meshgrid(np.arange(len(xs)), np.arange(len(ys)), indexing="ij")
    n_tr = max(2, int(round(TRUNK / PITCH)))
    grid = (I % n_tr < WALL_CELLS) | (J % n_tr < WALL_CELLS)
    depth = np.zeros(sup.shape, np.int32)                                # layers below the column's local top
    for k in range(nk - 2, -1, -1):
        depth[k] = np.where(sup[k] & sup[k + 1], depth[k + 1] + 1, 0)
    n_if = max(2, int(round(IFACE_GAP / PITCH)))
    n_zz = max(3, int(round(ZIGZAG / PITCH)))
    walls = np.zeros_like(sup)
    age = np.zeros(sup.shape[1:], np.int32)                              # layers a carried-down wall has run
    for k in range(nk - 1, -1, -1):
        s = sup[k]
        if not s.any():
            continue
        w = _zigzag(s, I, J, n_zz) | (s & fcol[k])
        if k + 1 < nk:
            # walls from above continue down only CARRY_LAYERS (stiff edge), then rest on the trunk grid / outer
            # outline: tall supports stay light (only outline + grid reach the bed)
            carry = walls[k + 1] & s & (depth[k + 1] >= IFACE_LAYERS) & ~w & (age < CARRY_LAYERS)
            age = np.where(carry, age + 1, 0)
            w |= carry
        else:
            age[:] = 0
        lines = (I % n_if == 0) if (k % 2 == 0) else (J % n_if == 0)
        w |= s & (depth[k] < IFACE_LAYERS) & lines                      # interface lines
        walls[k] = w
    # slender pieces (a lone column / short wall end) get a flared foot going down - like a tree trunk - so a
    # tall thin piece cannot wobble or be knocked over by the nozzle: +1 cell every FLARE_LAYERS layers, up to
    # FLARE_MAX cells, only over the bed (nothing of the part below) and clear of the part
    on_bed = ~np.maximum.accumulate(occ, axis=0)                         # no part material at or below this layer
    lab3, n3 = ndimage.label(walls)
    if n3:
        objs = ndimage.find_objects(lab3)
        grow_all = np.zeros_like(walls)
        for c, sl in enumerate(objs, start=1):
            sub = lab3[sl] == c
            foot = sub.any(axis=0)
            height = (sl[0].stop - sl[0].start) * LAYER
            if foot.sum() >= SLENDER_CELLS or height < SLENDER_MIN_H:
                continue                                                 # not a lone tall pillar
            k0, k1 = sl[0].start, sl[0].stop
            core = np.zeros(walls.shape[1:], bool); core[sl[1], sl[2]] = foot
            # 4 thin fins (+X, -X, +Y, -Y) growing out of the pillar going down: stiff like a tree base, light
            for k in range(k1 - 1, k0 - 1, -1):
                r = min(FLARE_MAX, (k1 - 1 - k) // FLARE_LAYERS)
                if r <= 0:
                    continue
                ii, jj = np.nonzero(core)
                ci, cj = int(round(ii.mean())), int(round(jj.mean()))
                fin = np.zeros_like(core)
                fin[max(ii.min() - r, 0):ii.max() + r + 1, cj] = True        # one line along X through the centre
                fin[ci, max(jj.min() - r, 0):jj.max() + r + 1] = True        # one line along Y
                grow_all[k] |= fin & on_bed[k] & ~near_part[k]
        walls |= grow_all
    # first 2 layers on the bed 2 cells wide: survives the slicer's elephant-foot compensation and sticks to the bed
    for k in range(min(2, nk)):
        if walls[k].any():
            walls[k] |= ndimage.binary_dilation(walls[k]) & ~near_part[k]
    # removability (the tear-off principle): every piece must come out easily
    walls, n_pieces, n_rings = _make_removable(walls, xs, ys, occ)
    # pins: 1-cell columns through the top gap (and bottom gap on the part) at corners and every PIN_EVERY
    n_pin = max(2, int(round(PIN_EVERY / PITCH)))
    # pins spaced evenly ALONG the walls (a ring around a hole gets pins evenly round the circle, like rods),
    # plus every corner / wall end and every forced spot; corners first so spacing works around them
    ks, iis, jjs = np.nonzero(need)
    ni, nj = len(xs), len(ys)
    r_pin = max(1, n_pin - 1)
    yy, xx = np.mgrid[-r_pin:r_pin + 1, -r_pin:r_pin + 1]
    disk = (xx * xx + yy * yy) <= r_pin * r_pin
    taken = {}
    order = []
    for k, i, j in zip(ks, iis, jjs):
        t = k - 1 - GAP_LAYERS
        if t < 0 or not walls[t, i, j]:
            continue
        order.append((0 if (_is_corner(walls[t], i, j) or forced[k, i, j]) else 1, k, i, j))
        taken.setdefault(t, np.zeros((ni, nj), bool))
    order.sort()
    ks = [o[1] for o in order]; iis = [o[2] for o in order]; jjs = [o[3] for o in order]
    pins_top = 0
    for k, i, j in zip(ks, iis, jjs):
        t = k - 1 - GAP_LAYERS
        if t < 0 or not walls[t, i, j]:
            continue
        corner = _is_corner(walls[t], i, j)                              # wall end / turn (a vertex)
        if corner or forced[k, i, j] or not taken[t][i, j]:
            pinmask[t + 1:k + 1, i, j] = True                             # through the gap into the part (fused)
            pins_top += 1
            taken[t][max(i - r_pin, 0):i + r_pin + 1, max(j - r_pin, 0):j + r_pin + 1] |= disk[
                max(r_pin - i, 0):r_pin + min(ni - i, r_pin + 1), max(r_pin - j, 0):r_pin + min(nj - j, r_pin + 1)]
    # bottom (foot) pins where a column stands on the part: the foot sits GAP_LAYERS above the part and is held only
    # by pins at corners / wall ends and evenly along the walls - same rule as the top, so the foot tears off too
    first = np.full((ni, nj), -1, np.int32)
    has = walls.any(axis=0)
    first[has] = np.argmax(walls[:, has], axis=0)
    cand = []
    for i, j in zip(*np.nonzero(has)):
        k = first[i, j]
        if k > 0 and occ[:k, i, j].any():
            b = np.nonzero(occ[:k, i, j])[0][-1]
            if k - b - 1 > FOOT_GAP_LAYERS + 1:
                continue                                                 # not a foot (brace underside in mid-air)
            cand.append((0 if _is_corner(walls[k], i, j) else 1, int(k), int(i), int(j)))
    cand.sort()
    taken_b = {}
    pins_bot = 0
    for c0, k, i, j in cand:
        tb = taken_b.setdefault(k, np.zeros((ni, nj), bool))
        if c0 == 0 or not tb[i, j]:
            b = np.nonzero(occ[:k, i, j])[0][-1]
            pinmask[b:k, i, j] = True                                    # through the foot gap into the part
            pins_bot += 1
            tb[max(i - r_pin, 0):i + r_pin + 1, max(j - r_pin, 0):j + r_pin + 1] |= disk[
                max(r_pin - i, 0):r_pin + min(ni - i, r_pin + 1), max(r_pin - j, 0):r_pin + min(nj - j, r_pin + 1)]
    vol = walls | pinmask
    lab3, n3 = ndimage.label(vol)
    if n3:
        reach = np.zeros(n3 + 1, bool)
        touch = np.zeros_like(vol)
        touch[:-1] = occ[1:]                                             # part directly above (pins)
        for g in range(1, GAP_LAYERS + 2):
            touch[:-g] |= occ[g:]                                        # part within the snap gap above
        reach[np.unique(lab3[vol & touch])] = True
        reach[0] = False
        for c, sl in enumerate(ndimage.find_objects(lab3), start=1):     # needles: too weak to print / to hold
            if reach[c] and (lab3[sl] == c).any(axis=0).sum() < MIN_PIECE_CELLS:
                reach[c] = False
        vol &= reach[lab3]                                               # a piece that supports nothing is deleted
    vol = _well_composed(vol)
    cav = ndimage.binary_fill_holes(vol) & ~vol                          # sealed cavities
    if cav.any():                                                        # fill only pinholes inside walls - never a
        lc, nc = ndimage.label(cav)                                      # whole closed box (a brace wedge is one)
        sz = ndimage.sum(np.ones_like(lc, dtype=np.int32), lc, index=np.arange(1, nc + 1))
        small = np.nonzero(np.asarray(sz) < 30)[0] + 1
        vol |= np.isin(lc, small)
    if not vol.any():
        return None, {"cells": 0, "note": "nothing left that reaches the part (all bridged / too small)"}
    # voxels -> mesh (marching cubes on the padded volume, scaled to mm)
    from skimage import measure
    # 2x sub-cells in XY so a 1-cell wall / pin comes out a true 0.4 mm wide (marching cubes on single cells gives
    # 0.28 mm diamonds -> below one nozzle line -> slicer 'negative spacing' / not printed)
    up = np.repeat(np.repeat(vol, 2, axis=1), 2, axis=2)
    h = PITCH / 2
    pad = np.pad(up, 1).astype(np.float32)
    v, f, _, _ = measure.marching_cubes(pad, 0.5, spacing=(LAYER, h, h))
    v = v - np.array([LAYER, h, h])                                      # undo padding
    pts = np.c_[xs[0] - h / 2 + v[:, 1], ys[0] - h / 2 + v[:, 2], zs[0] + v[:, 0]]
    mesh = trimesh.Trimesh(pts, f[:, ::-1], process=True)
    if mesh.volume < 0:
        mesh.invert()
    # final check on the real mesh: every piece must have top surface within REACH mm under the part
    keep = []
    for q in mesh.split(only_watertight=False):
        if q.volume <= 0:
            continue
        c = q.triangles_center[q.face_normals[:, 2] > 0.9]
        if len(c) == 0:
            continue
        loc, idx, _ = m.ray.intersects_location(c + [0, 0, 0.005], np.tile([0, 0, 1.0], (len(c), 1)), multiple_hits=False)
        if len(idx) and (loc[:, 2] - c[idx, 2]).min() <= REACH and np.ptp(q.bounds[:, 2]) >= MIN_HEIGHT - 0.05:
            keep.append(q)
    if not keep:
        return None, {"cells": 0}
    mesh = trimesh.util.concatenate(keep)
    info = {"cells_needing_support": int(need.sum()), "support_cells": int(vol.sum()), "pins": int(pins_top), "foot_pins": int(pins_bot), "braces": int(n_brace),
            "pieces": int(n_pieces), "rings_cut": int(n_rings),
            "volume_mm3": round(float(vol.sum()) * PITCH * PITCH * LAYER, 1)}
    return mesh, info
