"""Make a single-sided (home toner-transfer) board easier to etch: open up tight gaps, widen the power tracks where there is room.

What it is: run with KiCad's own Python on a 1-layer board (copper on B.Cu), KiCad must not have the board open:
    python3 pcb/etch_tune.py <board.kicad_pcb> [--gap 0.45] [--power +6V:1.6,MOT_A:1.5,...] [--floor GND:0.5,*:0.4] [--dry out]
1. Every B.Cu track segment closer than --gap to copper of another net (tracks and pads) is narrowed in 0.05 mm steps until
   the gap is met or the segment reaches its floor width (--floor, per net, '*' = every other net). The pour keeps its own
   clearance (it is refilled afterwards).
2. Every segment of a --power net is widened (largest width first, down to its present width) where every gap to another
   net's copper stays at least --gap + 0.05 mm.
It changes widths only (never moves a track), checks each change against the real copper shapes, refills the zones and saves.
Run DRC and re-export the board afterwards (pixi run pcb-leg-hub etc.).
"""
import math, sys
import pcbnew

mm, F = pcbnew.ToMM, pcbnew.FromMM


def opt(name, default):
    a = sys.argv
    return a[a.index(name) + 1] if name in a else default


def main():
    path = sys.argv[1]; gap = float(opt("--gap", "0.45")); out = opt("--dry", path)
    power = {k: float(v) for k, v in (p.split(":") for p in opt("--power", "+6V:1.6,MOT_A:1.5,MOT_B:1.5,+5V:1.0").split(","))}
    floor = {k: float(v) for k, v in (p.split(":") for p in opt("--floor", "GND:0.5,*:0.4").split(","))}
    b = pcbnew.LoadBoard(path)
    tracks = [t for t in b.GetTracks() if t.GetClass() == "PCB_TRACK" and t.GetLayer() == pcbnew.B_Cu]
    pads = []
    for fp in b.GetFootprints():
        for p in fp.Pads():
            if p.IsOnLayer(pcbnew.B_Cu) and p.GetNetname():
                sh = pcbnew.SHAPE_POLY_SET(); p.TransformShapeToPolygon(sh, pcbnew.B_Cu, 0, F(0.005), pcbnew.ERROR_INSIDE)
                pads.append((p.GetNetname(), sh))

    def poly(t):
        sh = pcbnew.SHAPE_POLY_SET(); t.TransformShapeToPolygon(sh, pcbnew.B_Cu, 0, F(0.005), pcbnew.ERROR_INSIDE); return sh

    def dist(a, b2):
        d = 1e18
        for k in range(a.OutlineCount()):
            o = a.Outline(k)
            for v in range(o.PointCount()):
                d = min(d, b2.SquaredDistance(o.CPoint(v)))
        for k in range(b2.OutlineCount()):
            o = b2.Outline(k)
            for v in range(o.PointCount()):
                d = min(d, a.SquaredDistance(o.CPoint(v)))
        return mm(math.sqrt(d))

    def min_gap(t):
        me, net = poly(t), t.GetNetname(); bb = me.BBox(); g = 1e9
        others = [(o.GetNetname(), poly(o)) for o in tracks if o is not t and o.GetNetname() != net] + [(n, s) for n, s in pads if n != net]
        for n, s in others:
            ob = s.BBox()
            if ob.GetRight() + F(2) < bb.GetLeft() or bb.GetRight() + F(2) < ob.GetLeft() or ob.GetBottom() + F(2) < bb.GetTop() or bb.GetBottom() + F(2) < ob.GetTop():
                continue
            g = min(g, dist(me, s))
        return g

    narrowed, widened = [], []
    for t in tracks:                                     # 1. open up tight gaps
        g = min_gap(t)
        if g >= gap - 1e-6: continue
        fl = floor.get(t.GetNetname(), floor.get("*", 0.4)); w0 = mm(t.GetWidth())
        while g < gap - 1e-6 and mm(t.GetWidth()) - 0.05 >= fl - 1e-6:
            t.SetWidth(F(round(mm(t.GetWidth()) - 0.05, 3))); g = min_gap(t)
        narrowed.append((t.GetNetname(), round(w0, 2), round(mm(t.GetWidth()), 2), round(g, 2)))
    for t in tracks:                                     # 2. widen the power tracks where there is room
        target = power.get(t.GetNetname())
        if not target: continue
        w0 = mm(t.GetWidth()); best = w0; w = target
        while w > w0 + 1e-6:
            t.SetWidth(F(w))
            if min_gap(t) >= gap + 0.05: best = w; break
            w = round(w - 0.1, 3)
        t.SetWidth(F(best))
        if best > w0 + 1e-6: widened.append((t.GetNetname(), round(w0, 2), round(best, 2)))
    pcbnew.ZONE_FILLER(b).Fill(b.Zones()); b.Save(out)
    worst = min(min_gap(t) for t in tracks)
    print(f"narrowed {len(narrowed)}: {narrowed}")
    print(f"widened {len(widened)} segments: " + ", ".join(f"{n} {a}->{c}" for n, a, c in widened))
    print(f"smallest track gap now {worst:.2f} mm -> {out}")


if __name__ == "__main__":
    main()
