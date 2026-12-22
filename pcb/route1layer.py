"""Single-layer PCB router for hand-made boards: every track on B.Cu; where a track is blocked it hops over with a wire link.

What it is: a grid A* router (0.25 mm cells) over the pads that pcb/build_pcb.py exports (pads.json).
  * Clearance: for each net the track centre stays clearance + half the track width (+ MARGIN) away from every other
    net's copper and from the board edge (a distance map), so the result passes KiCad's DRC.
  * Hops (wire links): when there is no way round, a track jumps straight over other tracks
    (never over a pad) from one free spot to another: two extra holes joined by an insulated wire on the component side.
    build_pcb.py draws each hop as two pads + an F.Cu track (the wire), so DRC sees it connected.
  * Each net grows as a tree, nearest pad first, with a turn penalty so tracks stay straight. Nets go short-first.
  * GND is not routed as tracks: the GND copper fill (modelled here like KiCad fills it) joins the GND pads, and every
    fill island cut off by other tracks is joined to the main one with the shortest track / hop.
How to use: python route1layer.py <out_dir> [--tries N] [--gnd-first]
       python route1layer.py <out_dir> --repair     (after Freerouting: state.json + drc_pre.json -> repair.json:
                                                     join what DRC finds unconnected, place the copper labels)   (reads <out_dir>/pads.json, writes <out_dir>/routes.json).
With --tries it reruns with other net orders (nets that needed hops first) and keeps the result with the fewest hops.
"""
import heapq
import json
import math
import random
import sys

import numpy as np
from scipy import ndimage

RES = 0.25                 # mm per cell
MARGIN = 0.3               # extra clearance for the grid's rounding
TURN = 0.6                 # cost of changing direction (in cells)
HOP_COST = 120.0           # cost of one wire link (in cells): ~30 mm of detour
HOP_MAX = 16.0             # longest wire link, mm
HOP_PAD = 1.9              # wire-link pad diameter, mm (drill 0.8)
HOP_WIRE_W = 0.8           # the wire link's F.Cu track width, mm
FILL_CLEAR_EXTRA = 0.2     # the GND fill keeps clearance + this from other copper
FILL_MIN_W = 0.8           # thinnest GND fill KiCad keeps
DIRS = [(1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1), (0, -1), (1, -1)]


def inside_polygon(poly, W, H):
    """grid cells (RES mm) whose centre lies inside the polygon (even-odd rule)"""
    ys, xs = np.mgrid[0:H, 0:W]
    px, py = xs * RES, ys * RES
    inside = np.zeros((H, W), dtype=bool)
    n = len(poly)
    for i in range(n):
        (x1, y1), (x2, y2) = poly[i], poly[(i + 1) % n]
        if y1 == y2:
            continue
        cross = ((py >= min(y1, y2)) & (py < max(y1, y2)) & (px < x1 + (py - y1) * (x2 - x1) / (y2 - y1)))
        inside ^= cross
    return inside


class Router:
    def __init__(self, d):
        self.d = d
        self.W, self.H = int(math.ceil(d["w"] / RES)) + 1, int(math.ceil(d["h"] / RES)) + 1
        xs, ys = np.arange(self.W) * RES, np.arange(self.H) * RES
        self.gx, self.gy = np.meshgrid(xs, ys)
        self.nets = sorted({p["net"] for p in d["pads"] if p["net"]})
        self.nid = {n: i for i, n in enumerate(self.nets)}
        self.occ = np.full((self.H, self.W), -1, dtype=np.int16)      # copper owner: net id, -2 = pad with no net
        self.pad_masks = []
        anypad = np.zeros((self.H, self.W), dtype=bool)
        for p in d["pads"]:
            x0, y0, x1, y1 = p["bbox"]
            if p["round"]:
                r = (x1 - x0) / 2
                m = (self.gx - p["x"]) ** 2 + (self.gy - p["y"]) ** 2 <= r * r
            else:
                m = (self.gx >= x0) & (self.gx <= x1) & (self.gy >= y0) & (self.gy <= y1)
            self.pad_masks.append(m)
            anypad |= m
            self.occ[m] = self.nid[p["net"]] if p["net"] else -2
        # the component side: a wire link keeps clearance + half its width from every pad, and stays off part bodies
        self.anypad = anypad
        self.bodies = np.zeros((self.H, self.W), dtype=bool)
        for x0, y0, x1, y1 in d.get("courtyards", []):
            self.bodies |= (self.gx >= x0) & (self.gx <= x1) & (self.gy >= y0) & (self.gy <= y1)
        self.top_wires = np.zeros((self.H, self.W), dtype=bool)        # wire links already placed (+ clearance)
        self.top_lines = np.zeros((self.H, self.W), dtype=bool)        # the wires' centre lines
        self.update_top()
        for x1, y1, x2, y2, w, net in d.get("segments", []):    # tracks already on the board (repair pass)
            n = max(1, int(math.hypot(x2 - x1, y2 - y1) / (RES / 2)))
            cells = sorted({int(round((y1 + (y2 - y1) * s / n) / RES)) * self.W + int(round((x1 + (x2 - x1) * s / n) / RES))
                            for s in range(n + 1)})
            if net in self.nid:
                self.stamp(net, cells, w / 2)
        edge = np.ones((self.H, self.W), dtype=bool)
        edge[1:-1, 1:-1] = False
        if d.get("outline"):                                  # an odd-shaped board: every cell outside its outline is edge
            edge |= ~inside_polygon(d["outline"], self.W, self.H)
        for x0, y0, x1, y1 in d.get("keepouts", []):        # copper keep-outs count as edge too
            edge[int(y0 / RES):int(y1 / RES) + 1, int(x0 / RES):int(x1 / RES) + 1] = True
        self.edge_dist = ndimage.distance_transform_edt(~edge) * RES
        self.segments, self.hops, self.airwires = [], [], []

    def update_top(self):
        keep = self.d["clearance"] + HOP_WIRE_W / 2 + MARGIN
        self.no_hop_over = (ndimage.distance_transform_edt(~self.anypad) * RES < keep) | self.bodies | self.top_wires
        # a wire-link pad: its whole pad off part bodies, and clear of the wires already on top
        r = HOP_PAD / 2
        self.no_hop_pad = (ndimage.distance_transform_edt(~self.bodies) * RES < r + 0.1) | \
            (ndimage.distance_transform_edt(~self.top_lines) * RES < self.d["clearance"] + r + HOP_WIRE_W / 2 + MARGIN)

    def width(self, net):
        return self.d["net_w"].get(net, self.d["signal_w"])

    def masks(self, net):
        """(track centre blocked, wire-link pad blocked) for this net."""
        n = self.nid[net]
        other = (self.occ != -1) & (self.occ != n)
        dist = ndimage.distance_transform_edt(~other) * RES
        w = self.width(net)
        c, e = self.d["clearance"], self.d["edge"]
        track = (dist < c + w / 2 + MARGIN) | (self.edge_dist < e + w / 2)
        hop_pad = (dist < c + HOP_PAD / 2 + MARGIN) | (self.edge_dist < e + HOP_PAD / 2) | self.no_hop_over | self.no_hop_pad
        return track, hop_pad

    def astar(self, track, hop_pad, sources, target, tx, ty, allow_hops=True, hop_max=HOP_MAX, hop_dirs=(0, 2, 4, 6)):
        """A* over cells; besides the 8 moves, a hop jumps straight over blocked cells (4 directions) to the first cell
        where a wire-link pad fits, at HOP_COST. Returns the list of cells and the set of hop landings in it."""
        W, H = self.W, self.H
        blk, tgt, hp, nho = track.ravel(), target.ravel(), hop_pad.ravel(), self.no_hop_over.ravel()
        g, came, dirs, hopped = {}, {}, {}, set()
        h = []
        for s in sources:
            g[s] = 0.0
            dirs[s] = -1
            y, x = divmod(s, W)
            heapq.heappush(h, (math.hypot(x - tx, y - ty), s))
        hmax = int(hop_max / RES)
        closed = set()
        while h:
            f, c = heapq.heappop(h)
            if c in closed:
                continue
            closed.add(c)
            if tgt[c]:
                path = [c]
                while c in came:
                    c = came[c]
                    path.append(c)
                path.reverse()
                return path, {p for p in path if p in hopped}
            gc = g[c]
            y, x = divmod(c, W)
            d0 = dirs[c]
            for k, (dx, dy) in enumerate(DIRS):
                nx, ny = x + dx, y + dy
                if nx < 0 or ny < 0 or nx >= W or ny >= H:
                    continue
                nc = ny * W + nx
                if nc in closed or (blk[nc] and not tgt[nc]):
                    continue
                ng = gc + (1.41421356 if dx and dy else 1.0) + (TURN if d0 >= 0 and d0 != k else 0.0)
                if ng < g.get(nc, 1e18):
                    g[nc], came[nc], dirs[nc] = ng, c, k
                    hopped.discard(nc)
                    heapq.heappush(h, (ng + math.hypot(nx - tx, ny - ty), nc))
            if allow_hops and not hp[c]:                       # a wire-link pad fits here: try hopping
                for k in hop_dirs:
                    dx, dy = DIRS[k]
                    near = False                               # hop only where a blocking track is within 2 mm ahead
                    for L in range(1, int(2.0 / RES) + 1):
                        nx, ny = x + dx * L, y + dy * L
                        if not (0 <= nx < W and 0 <= ny < H):
                            break
                        if blk[ny * W + nx]:
                            near = True
                            break
                    if not near:
                        continue
                    crossed = False
                    for L in range(2, hmax + 1):
                        nx, ny = x + dx * L, y + dy * L
                        if nx < 0 or ny < 0 or nx >= W or ny >= H:
                            break
                        nc = ny * W + nx
                        if nho[nc]:
                            break                              # never over a pad
                        if blk[nc]:
                            crossed = True
                            continue
                        if not crossed:
                            continue                           # nothing to hop over yet: ordinary moves do this
                        if hp[nc] or nc in closed:
                            continue
                        ng = gc + HOP_COST + L * (1.41421356 if dx and dy else 1.0)
                        if ng < g.get(nc, 1e18):
                            g[nc], came[nc], dirs[nc] = ng, c, -1
                            hopped.add(nc)
                            heapq.heappush(h, (ng + math.hypot(nx - tx, ny - ty), nc))
                        break                                  # first free landing in this direction only
        return None, set()

    def stamp(self, net, cells, r_mm):
        n = self.nid[net]
        r = int(math.ceil(r_mm / RES))
        yy, xx = np.mgrid[-r:r + 1, -r:r + 1]
        disk = (xx * xx + yy * yy) * RES * RES <= r_mm * r_mm
        for c in cells:
            y, x = divmod(c, self.W)
            y0, y1, x0, x1 = max(0, y - r), min(self.H, y + r + 1), max(0, x - r), min(self.W, x + r + 1)
            sub = disk[(y0 - y + r):(y1 - y + r), (x0 - x + r):(x1 - x + r)]
            region = self.occ[y0:y1, x0:x1]
            region[sub & (region == -1)] = n

    def lay(self, net, path, hops, w):
        """copper + segments for the ordinary runs, a wire link (two pads) for each hop."""
        runs, cur = [], [path[0]]
        for c in path[1:]:
            if c in hops:
                runs.append(cur)
                a, b = divmod(cur[-1], self.W), divmod(c, self.W)
                self.hops.append({"net": net, "x1": a[1] * RES, "y1": a[0] * RES, "x2": b[1] * RES, "y2": b[0] * RES})
                self.stamp(net, [cur[-1], c], HOP_PAD / 2)
                line = np.zeros((self.H, self.W), dtype=bool)          # the wire on top: later wires keep clear of it
                n = max(abs(b[0] - a[0]), abs(b[1] - a[1]))
                for s in range(n + 1):
                    line[a[0] + (b[0] - a[0]) * s // max(n, 1), a[1] + (b[1] - a[1]) * s // max(n, 1)] = True
                self.top_wires |= ndimage.distance_transform_edt(~line) * RES < self.d["clearance"] + HOP_WIRE_W + MARGIN
                self.top_lines |= line
                for cell in (cur[-1], c):                       # its two pads: later wires keep clear of them too
                    yy, xx = divmod(cell, self.W)
                    self.anypad |= (self.gx - xx * RES) ** 2 + (self.gy - yy * RES) ** 2 <= (HOP_PAD / 2) ** 2
                self.update_top()
                cur = [c]
            else:
                cur.append(c)
        runs.append(cur)
        for run in runs:
            self.stamp(net, run, w / 2)
            pts = [divmod(c, self.W) for c in run]
            simp = [pts[0]]
            for i in range(1, len(pts) - 1):
                a, b, c = simp[-1], pts[i], pts[i + 1]
                if (b[0] - a[0]) * (c[1] - b[1]) != (b[1] - a[1]) * (c[0] - b[0]):
                    simp.append(b)
            if len(pts) > 1:
                simp.append(pts[-1])
            for (ya, xa), (yb, xb) in zip(simp, simp[1:]):
                self.segments.append([round(xa * RES, 3), round(ya * RES, 3), round(xb * RES, 3), round(yb * RES, 3), w, net])

    def snap(self, net, cell, pads_idx, w):
        """short segment from a path end that sits inside a pad to the pad centre."""
        y, x = divmod(cell, self.W)
        P = self.d["pads"]
        for i in pads_idx:
            if self.pad_masks[i][y, x] and (abs(x * RES - P[i]["x"]) > 1e-6 or abs(y * RES - P[i]["y"]) > 1e-6):
                self.segments.append([round(x * RES, 3), round(y * RES, 3), P[i]["x"], P[i]["y"], min(w, 1.0), net])
                return

    def airwire(self, net, a, b):
        P = self.d["pads"]
        self.airwires.append({"net": net, "from": f'{P[a]["ref"]}.{P[a]["pad"]}', "to": f'{P[b]["ref"]}.{P[b]["pad"]}',
                              "x1": P[a]["x"], "y1": P[a]["y"], "x2": P[b]["x"], "y2": P[b]["y"]})

    def route_net(self, net):
        P = self.d["pads"]
        pads = [i for i, p in enumerate(P) if p["net"] == net]
        if len(pads) < 2:
            return
        w = self.width(net)
        done, todo = [pads[0]], pads[1:]
        tree = self.pad_masks[pads[0]].copy()
        while todo:
            _, a, b = min(((math.hypot(P[a]["x"] - P[b]["x"], P[a]["y"] - P[b]["y"]), a, b) for a in done for b in todo))
            track, hop_pad = self.masks(net)
            src = np.flatnonzero((tree & ~track).ravel() | (tree & self.pad_masks[a]).ravel()).tolist()
            tx, ty = P[b]["x"] / RES, P[b]["y"] / RES
            path, hops = self.astar(track, hop_pad, src, self.pad_masks[b], tx, ty, allow_hops=False)
            if not path:                                       # no way round: allow wire links
                path, hops = self.astar(track, hop_pad, src, self.pad_masks[b], tx, ty, allow_hops=True)
            if path:
                self.lay(net, path, hops, w)
                for c in path:
                    tree.flat[c] = True
            else:
                self.airwire(net, a, b)
            tree |= self.pad_masks[b]
            done.append(b)
            todo.remove(b)

    def real_fill(self):
        """KiCad's own GND fill (state.json "fill" outlines) as a mask (even-odd point-in-polygon), or None."""
        if not self.d.get("fill"):
            return None
        gx, gy = self.gx, self.gy
        m = np.zeros(gx.shape, dtype=bool)
        for poly in self.d["fill"]:
            p = np.asarray(poly)
            inside = np.zeros(gx.shape, dtype=bool)
            x0, y0 = p[:, 0], p[:, 1]
            x1, y1 = np.roll(x0, -1), np.roll(y0, -1)
            for xa, ya, xb, yb in zip(x0, y0, x1, y1):
                if ya == yb:
                    continue
                cross = (ya > gy) != (yb > gy)
                xi = xa + (gy - ya) * (xb - xa) / (yb - ya)
                inside ^= cross & (gx < xi)
            m |= inside
        return m

    def fill_islands(self):
        """label the GND fill (KiCad's real one in the repair pass, else a model of it) + GND copper;
        returns (labels, island id per GND pad index)."""
        g = self.nid["GND"]
        if getattr(self, "_real", None) is not None:
            fill = self._real & ~((self.occ != -1) & (self.occ != g))
        else:
            other = (self.occ != -1) & (self.occ != g)
            dist = ndimage.distance_transform_edt(~other) * RES
            fill = (dist >= self.d["clearance"] + FILL_CLEAR_EXTRA) & (self.edge_dist >= self.d["edge"])
            fill = ndimage.binary_opening(fill, iterations=max(1, int(round(FILL_MIN_W / 2 / RES))))
        copper = fill | (self.occ == g)
        lab, _ = ndimage.label(copper, structure=np.ones((3, 3)))
        reach = int(round((self.d["clearance"] + FILL_CLEAR_EXTRA + 0.3) / RES))   # a thermal spoke bridges the gap
        island = {}
        for i, p in enumerate(self.d["pads"]):
            if p["net"] == "GND":
                near = ndimage.binary_dilation(self.pad_masks[i], iterations=reach)
                ids = set(np.unique(lab[near & copper])) - {0}
                island[i] = min(ids) if ids else -(i + 1)
        return lab, island

    def route_gnd(self):
        """join the GND fill islands to the main one, nearest first, with a track and / or a hop."""
        if "GND" not in self.nid:
            return
        P = self.d["pads"]
        links = []                                            # GND pad pairs joined by an air wire
        for _ in range(60):
            lab, island = self.fill_islands()
            parent = {}                                       # union-find: islands joined by wire links / air wires are one
            def find(k):
                parent.setdefault(k, k)
                while parent[k] != k:
                    parent[k] = parent[parent[k]]
                    k = parent[k]
                return k
            for a, b in links:
                parent[find(island[a])] = find(island[b])
            for h in self.hops:
                if h["net"] == "GND":
                    la = int(lab[int(round(h["y1"] / RES)), int(round(h["x1"] / RES))])
                    lb = int(lab[int(round(h["y2"] / RES)), int(round(h["x2"] / RES))])
                    if la and lb:
                        parent[find(la)] = find(lb)
            groups = {}
            for i, k in island.items():
                groups.setdefault(find(k), []).append(i)
            if len(groups) <= 1:
                break
            main = max(groups, key=lambda k: len(groups[k]))
            dist_to_main = lambda k: min(math.hypot(P[a]["x"] - P[b]["x"], P[a]["y"] - P[b]["y"]) for a in groups[k] for b in groups[main])
            k = min((k for k in groups if k != main), key=dist_to_main)
            def cells(kk):
                m = np.any([self.pad_masks[i] for i in groups[kk]], axis=0)
                for i in groups[kk]:
                    if island[i] > 0:
                        m |= lab == island[i]
                return m
            main_cells, tcells = cells(main), cells(k)
            track, hop_pad = self.masks("GND")
            src = np.flatnonzero((main_cells & ~track).ravel()).tolist()
            ty, tx = np.argwhere(tcells).mean(axis=0)
            path, hops = self.astar(track, hop_pad, src, tcells, tx, ty, allow_hops=False)
            if not path:
                path, hops = self.astar(track, hop_pad, src, tcells, tx, ty, allow_hops=True)
            if path:
                self.lay("GND", path, hops, self.width("GND"))
            else:
                a = min(groups[main], key=lambda a: min(math.hypot(P[a]["x"] - P[b]["x"], P[a]["y"] - P[b]["y"]) for b in groups[k]))
                b = min(groups[k], key=lambda b: math.hypot(P[a]["x"] - P[b]["x"], P[a]["y"] - P[b]["y"]))
                self.airwire("GND", a, b)
                links.append((a, b))

    def run(self, order, gnd_first=False):
        if gnd_first and "GND" in self.nid:
            self.route_net("GND")                              # a real GND track tree first, signals route round it
        for net in order:
            if net != "GND":
                self.route_net(net)
        self.route_gnd()
        return {"segments": self.segments, "hops": self.hops, "airwires": self.airwires}


def repair(d, unconnected):
    """join each pair KiCad's DRC reports unconnected (a track if possible, else a wire link), then place the copper
    labels in free space next to their parts."""
    import re
    rt = Router(d)
    done = set()
    for u in unconnected:
        a, b = u["items"][0], u["items"][1]
        m = re.search(r"\[([^\]]+)\]", a["description"])
        if not m or m.group(1) not in rt.nid:
            continue
        net = m.group(1)
        key = (net, round(a["pos"]["x"], 1), round(a["pos"]["y"], 1), round(b["pos"]["x"], 1), round(b["pos"]["y"], 1))
        if key in done:
            continue
        done.add(key)
        n = rt.nid[net]
        lab, _ = ndimage.label(rt.occ == n, structure=np.ones((3, 3)))

        def comp(item):
            y, x = int(round(item["pos"]["y"] / RES)), int(round(item["pos"]["x"] / RES))
            win = lab[max(0, y - 8):y + 9, max(0, x - 8):x + 9]
            ids = set(np.unique(win)) - {0}
            return (np.isin(lab, list(ids)) if ids else None), (x, y)
        src_m, _ = comp(a)
        tgt_m, (tx, ty) = comp(b)
        if src_m is None or tgt_m is None or (src_m & tgt_m).any():
            continue                                           # already joined by an earlier repair
        track, hop_pad = rt.masks(net)
        src = np.flatnonzero((src_m & ~track).ravel()).tolist() or np.flatnonzero(src_m.ravel()).tolist()
        path, hops = rt.astar(track, hop_pad, src, tgt_m, tx, ty, allow_hops=False)
        if not path:
            path, hops = rt.astar(track, hop_pad, src, tgt_m, tx, ty, allow_hops=True)
        if not path:                                          # longer links, diagonal too: a chain of jumper wires
            path, hops = rt.astar(track, hop_pad, src, tgt_m, tx, ty, allow_hops=True, hop_max=40.0, hop_dirs=tuple(range(8)))
        if path:
            rt.lay(net, path, hops, rt.width(net))
        else:                                                 # left open: listed on the PCB page, wired by hand
            rt.airwires.append({"net": net, "from": a["description"][:60], "to": b["description"][:60],
                                "x1": a["pos"]["x"], "y1": a["pos"]["y"], "x2": b["pos"]["x"], "y2": b["pos"]["y"], "open": True})
    rt._real = rt.real_fill()                                  # then join GND islands of the real fill
    if rt._real is not None:
        rt.route_gnd()
    labels = place_labels(rt, d)
    return {"segments": rt.segments, "hops": rt.hops, "airwires": rt.airwires, "labels": labels}


def place_labels(rt, d):
    """each copper label in the nearest free spot around its part: clear of all copper by clearance + 0.2 mm."""
    size = d.get("label_size", 1.2)
    out = []
    free = (rt.occ == -1)
    dist = ndimage.distance_transform_edt(free) * RES          # distance to the nearest copper
    keep = d["clearance"] + 0.2
    for lb in d.get("labels", []):
        x0, y0, x1, y1 = lb["near"]
        cx0, cy0 = (x0 + x1) / 2, (y0 + y1) / 2
        best = None
        # try: full size flat, full size upright, then smaller (1.0 mm) flat / upright; nearest free spot round the part
        for sz, angle in ((size, 0), (size, 90), (min(size, 1.0), 0), (min(size, 1.0), 90)):
            tw, th = len(lb["text"]) * sz * 0.95, sz * 1.5
            w, h = (tw, th) if angle == 0 else (th, tw)
            for r in np.arange(0, 12, 0.5):
                for ang in np.arange(0, 360, 15 if r else 360):
                    px = cx0 + (((x1 - x0) / 2 + r + w / 2) * math.cos(math.radians(ang)))
                    py = cy0 + (((y1 - y0) / 2 + r + h / 2) * math.sin(math.radians(ang)))
                    if px - w / 2 < d["edge"] or py - h / 2 < d["edge"] or px + w / 2 > d["w"] - d["edge"] or py + h / 2 > d["h"] - d["edge"]:
                        continue
                    ix0, ix1 = int((px - w / 2) / RES), int((px + w / 2) / RES) + 1
                    iy0, iy1 = int((py - h / 2) / RES), int((py + h / 2) / RES) + 1
                    if dist[iy0:iy1, ix0:ix1].min() >= keep:
                        best = (px, py, ix0, ix1, iy0, iy1, sz, angle)
                        break
                if best:
                    break
            if best:
                break
        if not best:
            continue
        px, py, ix0, ix1, iy0, iy1, sz, angle = best
        out.append({"text": lb["text"], "x": round(px, 2), "y": round(py, 2), "size": sz, "angle": angle})
        rt.occ[iy0:iy1, ix0:ix1] = -2                           # later labels keep clear of this one
        dist = ndimage.distance_transform_edt(rt.occ == -1) * RES
    return out


def net_order(d, rng=None):
    P = d["pads"]
    nets = sorted({p["net"] for p in P if p["net"]})

    def span(n):
        xs = [p["x"] for p in P if p["net"] == n]
        ys = [p["y"] for p in P if p["net"] == n]
        return (max(xs) - min(xs)) + (max(ys) - min(ys))
    sig = sorted((n for n in nets if n != "GND"), key=span)
    if rng:
        for i in range(len(sig) - 1):
            if rng.random() < 0.35:
                sig[i], sig[i + 1] = sig[i + 1], sig[i]
    return sig + (["GND"] if "GND" in nets else [])


def score(res):
    """fewest air wires, then fewest hops, then the shortest copper."""
    tl = sum(math.hypot(s[2] - s[0], s[3] - s[1]) for s in res["segments"])
    return (len(res["airwires"]), len(res["hops"]), tl)


if __name__ == "__main__" and "--repair" in sys.argv:
    out = sys.argv[1]
    d = json.load(open(f"{out}/state.json"))
    drc = json.load(open(f"{out}/drc_pre.json"))
    res = repair(d, drc.get("unconnected_items", []))
    json.dump(res, open(f"{out}/repair.json", "w"), indent=1)
    print(f"repair: {len(drc.get('unconnected_items', []))} unconnected -> {len(res['hops'])} wire links, "
          f"{len(res['airwires'])} air wires, {len(res['segments'])} new segments; {len(res['labels'])}/{len(d.get('labels', []))} labels placed")
    sys.exit(0)

if __name__ == "__main__":
    out = sys.argv[1]
    tries = int(sys.argv[sys.argv.index("--tries") + 1]) if "--tries" in sys.argv else 1
    d = json.load(open(f"{out}/pads.json"))
    best, order, rng = None, net_order(d), random.Random(1)
    gnd_first = "--gnd-first" in sys.argv
    for t in range(tries):
        res = Router(d).run(order, gnd_first)
        print(f"try {t}: {len(res['segments'])} segments, {len(res['hops'])} hops "
              f"({sum(1 for h in res['hops'] if h['net'] == 'GND')} GND), {len(res['airwires'])} air wires", flush=True)
        if best is None or score(res) < score(best):
            best = res | {"order": order}
        need = [n for n in dict.fromkeys(h["net"] for h in res["hops"] + res["airwires"]) if n != "GND"]
        rest = [n for n in net_order(d, rng) if n not in need and n != "GND"]
        if t % 3 == 2:
            rng.shuffle(need)
        order = need + rest + ["GND"]
    json.dump(best, open(f"{out}/routes.json", "w"), indent=1)
    print(f"best: {len(best['hops'])} hops, {len(best['airwires'])} air wires")
    for h in best["hops"]:
        print(f'  hop {h["net"]}: ({h["x1"]:.1f}, {h["y1"]:.1f}) -> ({h["x2"]:.1f}, {h["y2"]:.1f}) '
              f'{math.hypot(h["x2"] - h["x1"], h["y2"] - h["y1"]):.1f} mm')
    for a in best["airwires"]:
        print(f'  air wire {a["net"]}: {a["from"]} - {a["to"]}')
