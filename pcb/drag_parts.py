"""Move parts on a hand-routed board and keep its wiring: KiCad's "drag" (D) for several parts at once, from a script.

What it is: run with KiCad's own Python (it needs `pcbnew`):
    python drag_parts.py <board.kicad_pcb> REF=dx,dy [REF=dx,dy ...] [--dry <out.kicad_pcb>]
    e.g. python drag_parts.py leg_board.kicad_pcb U2=1.3,0 J1=1.3,-2.5 J2=1.3,-2.5
What it does: moves each part by its own (dx, dy) mm. A track between two moved parts follows both pads (a straight run
between parts moved alike stays straight). A track from a moved pad to a corner shifts parallel and its corner slides
along the next track, like KiCad's drag: angles and the spacing to neighbouring tracks stay as they were (a piece that
shrinks to nothing is dropped). Where there is no simple corner (a T-joint), it keeps the direction from the fixed end
and adds one 45 degree bend. It refills the zones and saves; run DRC afterwards (make_pcb does).
It expects KiCad to have the board closed.
"""
import math
import sys

import pcbnew

MM = pcbnew.FromMM
mm = pcbnew.ToMM
DIRS = [(1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1), (0, -1), (1, -1)]


def unit(d):
    n = math.hypot(*d)
    return (d[0] / n, d[1] / n)


def dir8(v):
    """index of the 0/45/90 direction closest to v"""
    a = math.degrees(math.atan2(v[1], v[0])) % 360
    return int(round(a / 45.0)) % 8


def is8(v, tol=0.02):
    if math.hypot(*v) < 1e-6:
        return True
    i = dir8(v)
    u = unit(DIRS[i])
    return abs(v[0] * u[1] - v[1] * u[0]) < tol


def bend(f, m, first):
    """from fixed point f to point m: first leg along direction `first` (index), second at 45 degrees to it.
    Returns the bend point, or None if no such path."""
    vx, vy = m[0] - f[0], m[1] - f[1]
    for k in (first, ) + tuple((first + s) % 8 for s in (1, -1, 2, -2, 3, -3, 4)):
        d = unit(DIRS[k])
        for e8 in ((k + 1) % 8, (k - 1) % 8):
            e = unit(DIRS[e8])
            det = d[0] * e[1] - d[1] * e[0]
            if abs(det) < 1e-9:
                continue
            t = (vx * e[1] - vy * e[0]) / det
            s = (d[0] * vy - d[1] * vx) / det
            if t >= -1e-6 and s >= -1e-6:
                return (f[0] + t * d[0], f[1] + t * d[1])
    return None


def main():
    args = sys.argv[1:]
    path = args[0]
    out = args[args.index("--dry") + 1] if "--dry" in args else path
    moves = {}
    for a in args[1:]:
        if "=" in a:
            r, v = a.split("=")
            dx, dy = (float(x) for x in v.split(","))
            moves[r] = (dx, dy)
    b = pcbnew.LoadBoard(path)
    tracks = [t for t in b.GetTracks() if t.GetClass() == "PCB_TRACK"]
    fps = [f for f in b.GetFootprints() if f.GetReference() in moves]
    # which moved pad each track end sits on (before anything moves)
    pads = [(p, moves[f.GetReference()]) for f in fps for p in f.Pads()]

    def disp(pt):
        for p, d in pads:
            if p.HitTest(pt, 0):
                return d
        return None

    P = lambda v: (mm(v.x), mm(v.y))
    seg = {id(t): [P(t.GetStart()), P(t.GetEnd())] for t in tracks}       # working copy, mm
    ends = [(t, disp(t.GetStart()), disp(t.GetEnd())) for t in tracks]
    anchored = {id(t): (ds, de) for t, ds, de in ends}
    pad_at = lambda q: any(p.HitTest(pcbnew.VECTOR2I(MM(q[0]), MM(q[1])), 0) for f in b.GetFootprints() for p in f.Pads())
    for f in fps:
        dx, dy = moves[f.GetReference()]
        f.Move(pcbnew.VECTOR2I(MM(dx), MM(dy)))
    same = lambda a, c: abs(a[0] - c[0]) < 0.005 and abs(a[1] - c[1]) < 0.005
    dead, moved, slid, bent, extra = set(), 0, 0, 0, []

    def others_at(q, me):
        return [t for t in tracks if id(t) not in dead and t is not me and t.GetLayer() == me.GetLayer()
                and (same(seg[id(t)][0], q) or same(seg[id(t)][1], q))]

    def far(t, q):
        a, c = seg[id(t)]
        return c if same(a, q) else a

    def setseg(t, a, c):
        seg[id(t)] = [a, c]

    # 1. both ends on moved pads: follow the pads (a run between two parts moved alike keeps its shape)
    for t, ds, de in ends:
        if ds and de:
            a, c = seg[id(t)]
            setseg(t, (a[0] + ds[0], a[1] + ds[1]), (c[0] + de[0], c[1] + de[1]))
            moved += 1
    # 2. one end on a moved pad: shift the track parallel, its far corner slides along the next track (KiCad's drag),
    #    so every angle and the spacing to the tracks beside it stay as they were
    for t, ds, de in ends:
        if bool(ds) == bool(de) or id(t) in dead:
            continue
        moved += 1
        d = ds or de
        pe, je = (seg[id(t)][0], seg[id(t)][1]) if ds else (seg[id(t)][1], seg[id(t)][0])
        pn = (pe[0] + d[0], pe[1] + d[1])
        u = (je[0] - pe[0], je[1] - pe[1])
        ok = False
        if math.hypot(*u) > 1e-6:
            joint, cur, chain = je, t, []
            for _ in range(6):
                nxt = others_at(joint, cur)
                if len(nxt) != 1 or pad_at(joint):
                    break
                nx = nxt[0]
                k = far(nx, joint)
                w = (joint[0] - k[0], joint[1] - k[1])
                det = u[0] * w[1] - u[1] * w[0]
                if abs(det) < 1e-9:                          # straight on: the same line continues, look further
                    chain.append(nx)
                    joint, cur = k, nx
                    continue
                # X = pn + a*u = k + b*w
                bb = ((pn[0] - k[0]) * u[1] - (pn[1] - k[1]) * u[0]) / (w[0] * u[1] - w[1] * u[0])
                if bb > 0.02:                                 # X lies on the joint side of k: the next track just changes length
                    X = (k[0] + bb * w[0], k[1] + bb * w[1])
                    for c in chain:
                        dead.add(id(c))
                    setseg(t, pn, X)
                    setseg(nx, X, k)
                    ok = True
                    slid += 1
                    break
                chain.append(nx)                              # the next track shrinks to nothing: drop it, try the one after
                joint, cur = k, nx
        if not ok:
            # no simple corner to slide (a T-joint or a pad): keep the direction from the fixed end, bend once
            k8 = dir8((pe[0] - je[0], pe[1] - je[1])) if math.hypot(*u) > 1e-6 else dir8((pn[0] - je[0], pn[1] - je[1]))
            if is8((pn[0] - je[0], pn[1] - je[1])):
                setseg(t, pn, je)
            else:
                bp = bend(je, pn, k8)
                if bp is None:
                    setseg(t, pn, je)
                else:
                    setseg(t, je, bp)
                    extra.append((t, bp, pn))
                    bent += 1
    for t in tracks:
        if id(t) in dead:
            b.Delete(t)
            continue
        a, c = seg[id(t)]
        t.SetStart(pcbnew.VECTOR2I(MM(a[0]), MM(a[1])))
        t.SetEnd(pcbnew.VECTOR2I(MM(c[0]), MM(c[1])))
    for t, a, c in extra:
        n = pcbnew.PCB_TRACK(b)
        n.SetLayer(t.GetLayer())
        n.SetWidth(t.GetWidth())
        n.SetNet(t.GetNet())
        n.SetStart(pcbnew.VECTOR2I(MM(a[0]), MM(a[1])))
        n.SetEnd(pcbnew.VECTOR2I(MM(c[0]), MM(c[1])))
        b.Add(n)
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    b.Save(out)
    print(f"moved {', '.join(f'{r} by {v[0]:+g},{v[1]:+g} mm' for r, v in moves.items())}: {moved} track ends followed, "
          f"{slid} corners slid along the next track, {len(dead)} short pieces dropped, {bent} tracks got a 45 degree bend -> {out}")


if __name__ == "__main__":
    main()
