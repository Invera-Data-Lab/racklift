"""Current-path check for a routed board: how wide is the copper that really feeds each power pin?

What it is: run with KiCad's Python after routing (DRC says nothing about current capacity):
    KPY power_check.py <board.py> <board.kicad_pcb>
It reads from the board data module:
  * POWER_PATHS = [(net, [source pads], [target pads]), ...]: for each target, the widest path from any source through
    tracks, vias (counted wide) and poured islands of that net (counted wide); a track shorter than 2.5 mm counts as
    wide (a pin-width escape neck carries amps for that length). Prints the narrowest point on that best path.
  * POWER_LOOPS = [(label, pad_a, pad_b, max_mm), ...]: pad-centre distances that must stay short (buck loops,
    decoupling caps) and flags the ones over max_mm.
Pads are named "REF.PIN" (e.g. "U_M1.5"). Exits 1 when a path is under MIN_PATH_MM (default 0.8) or a loop is too long.
"""
import collections
import heapq
import importlib.util
import math
import sys

import pcbnew

mm, MM = pcbnew.ToMM, pcbnew.FromMM


def load_mod(path):
    spec = importlib.util.spec_from_file_location("board_data", path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def widest(b, net, sources, targets):
    key = lambda p, layer: (round(mm(p.x), 2), round(mm(p.y), 2), layer)
    adj = collections.defaultdict(list)

    def link(a, c, w):
        adj[a].append((c, w))
        adj[c].append((a, w))
    segs = []
    for t in b.GetTracks():
        if t.GetNetname() != net:
            continue
        if t.Type() == pcbnew.PCB_VIA_T:
            link(key(t.GetPosition(), "F.Cu"), key(t.GetPosition(), "B.Cu"), 99)
            continue
        w = mm(t.GetWidth()) if mm(t.GetLength()) >= 2.5 else 99
        link(key(t.GetStart(), t.GetLayerName()), key(t.GetEnd(), t.GetLayerName()), w)
        segs.append((t.GetLayerName(), mm(t.GetStart().x), mm(t.GetStart().y), mm(t.GetEnd().x), mm(t.GetEnd().y), w, mm(t.GetWidth())))
    nodes = [k for k in list(adj)]
    for n in nodes:                                               # T-junctions: an end lying on another segment
        for L, x1, y1, x2, y2, w, real in segs:
            if L != n[2]:
                continue
            dx, dy = x2 - x1, y2 - y1
            l2 = dx * dx + dy * dy
            if l2 == 0:
                continue
            u = max(0, min(1, ((n[0] - x1) * dx + (n[1] - y1) * dy) / l2))
            if math.hypot(x1 + u * dx - n[0], y1 + u * dy - n[1]) <= real / 2 + 0.01:
                link(n, (round(x1, 2), round(y1, 2), L), w)
                link(n, (round(x2, 2), round(y2, 2), L), w)
    pads = [(f.GetReference() + "." + p.GetNumber(), p) for f in b.GetFootprints() for p in f.Pads() if p.GetNetname() == net]
    for name, p in pads:                                          # track ends on a pad
        bb = p.GetBoundingBox()
        for n in nodes:
            if mm(bb.GetX()) - 0.05 <= n[0] <= mm(bb.GetRight()) + 0.05 and mm(bb.GetY()) - 0.05 <= n[1] <= mm(bb.GetBottom()) + 0.05:
                link(name, n, 99)
    for z in b.Zones():                                           # a poured island joins everything it touches
        if z.GetIsRuleArea() or z.GetNetname() != net:
            continue
        for L in z.GetLayerSet().Seq():
            fp = z.GetFilledPolysList(L)
            for i in range(fp.OutlineCount()):
                o = fp.Outline(i)
                zn = ("Z", pcbnew.LayerName(L), i, id(z))
                for n in nodes:
                    if n[2] == pcbnew.LayerName(L) and o.PointInside(pcbnew.VECTOR2I(MM(n[0]), MM(n[1]))):
                        link(zn, n, 99)
                for name, p in pads:
                    if not p.IsOnLayer(L):
                        continue
                    bb = p.GetBoundingBox()
                    ring = [(bb.GetX() + fx * bb.GetWidth(), bb.GetY() + fy * bb.GetHeight()) for fx in (-0.1, 0.5, 1.1) for fy in (-0.1, 0.5, 1.1)]
                    if any(o.PointInside(pcbnew.VECTOR2I(int(x), int(y))) for x, y in ring):
                        link(zn, name, 99)
    best = {s: 999 for s in sources}
    order = {}
    pq = []
    for s in sources:
        order[str(s)] = s
        heapq.heappush(pq, (-999, str(s)))
    while pq:
        w, ns = heapq.heappop(pq)
        w, n = -w, order[ns]
        if w < best.get(n, 0):
            continue
        for m, ew in adj[n]:
            nw = min(w, ew)
            if nw > best.get(m, 0):
                best[m] = nw
                order[str(m)] = m
                heapq.heappush(pq, (-nw, str(m)))
    return {t: best.get(t, 0) for t in targets}


def main():
    mod, path = load_mod(sys.argv[1]), sys.argv[2]
    b = pcbnew.LoadBoard(path)
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    lim = getattr(mod, "MIN_PATH_MM", 0.8)
    bad = 0
    for net, sources, targets in getattr(mod, "POWER_PATHS", []):
        for t, w in widest(b, net, sources, targets).items():
            flag = "OK " if w >= lim else "LOW"
            bad += w < lim
            shown = "pour" if w >= 99 else f"{w:.2f} mm"
            print(f"  {flag} {net:9s} {sources[0]:>8s} -> {t:10s} narrowest {shown}")
    pads = {f.GetReference() + "." + p.GetNumber(): p for f in b.GetFootprints() for p in f.Pads()}
    for label, a, c, mx in getattr(mod, "POWER_LOOPS", []):
        pa, pc = pads[a].GetPosition(), pads[c].GetPosition()
        d = math.hypot(mm(pa.x - pc.x), mm(pa.y - pc.y))
        bad += d > mx
        print(f"  {'OK ' if d <= mx else 'FAR'} {label:34s} {a:>9s} - {c:9s} {d:5.1f} mm (max {mx})")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
