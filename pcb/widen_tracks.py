"""Widen a hand-routed board's tracks up to their net's width rule wherever there is room, without moving anything.

What it is: run with KiCad's own Python (it needs `pcbnew`):
    python widen_tracks.py <board.py> <board.kicad_pcb> [--dry out.kicad_pcb]
What it does: every B.Cu track thinner than its net's rule (the board module's NET_W, else SIGNAL_W) gets the widest
width from the rule down (0.1 mm steps) that still keeps CLEARANCE from every pad and track of another net and
EDGE_CLEARANCE from the board edge (copper labels are ignored: run place_labels.py afterwards, it moves them clear).
Then KiCad's DRC runs; any widened track it flags goes back to its old width, until DRC is clean of new errors.
It prints what it widened and what it could not. It expects KiCad to have the board closed.
"""
import collections
import importlib.util
import json
import os
import subprocess
import sys
import tempfile

import pcbnew

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from place_labels import rect, rr_gap, rs_gap                  # noqa: E402

MM = pcbnew.FromMM
mm = pcbnew.ToMM
CLI = "/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli"


def load(path):
    spec = importlib.util.spec_from_file_location("board", path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def seg_seg(a, c):
    def orient(p, q, r):
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])

    def pt_seg(px, py, x1, y1, x2, y2):
        vx, vy = x2 - x1, y2 - y1
        L = vx * vx + vy * vy
        t = 0.0 if L == 0 else max(0.0, min(1.0, ((px - x1) * vx + (py - y1) * vy) / L))
        return ((px - x1 - t * vx) ** 2 + (py - y1 - t * vy) ** 2) ** 0.5
    p1, p2, p3, p4 = a[:2], a[2:], c[:2], c[2:]
    d1, d2, d3, d4 = orient(p3, p4, p1), orient(p3, p4, p2), orient(p1, p2, p3), orient(p1, p2, p4)
    if d1 * d2 < 0 and d3 * d4 < 0:
        return 0.0
    return min(pt_seg(*p1, *c), pt_seg(*p2, *c), pt_seg(*p3, *a), pt_seg(*p4, *a))


def drc_errors(path):
    out = tempfile.mktemp(suffix=".json")
    subprocess.run([CLI, "pcb", "drc", "--format", "json", "--severity-error", "-o", out, path], capture_output=True)
    d = json.load(open(out))
    return d["violations"], d["unconnected_items"]


def main():
    args = sys.argv[1:]
    mod, path = load(args[0]), args[1]
    out = args[args.index("--dry") + 1] if "--dry" in args else path
    b = pcbnew.LoadBoard(path)
    C, E = mod.CLEARANCE, mod.EDGE_CLEARANCE
    rule = lambda n: mod.NET_W.get(n, mod.SIGNAL_W)
    tracks = [t for t in b.GetTracks() if t.GetClass() == "PCB_TRACK" and t.GetLayer() == pcbnew.B_Cu]
    seg = {id(t): (t.GetNetname(), mm(t.GetStart().x), mm(t.GetStart().y), mm(t.GetEnd().x), mm(t.GetEnd().y)) for t in tracks}
    width = {id(t): mm(t.GetWidth()) for t in tracks}
    pads = [(p.GetNetname(), rect(p.GetBoundingBox())) for f in b.GetFootprints() for p in f.Pads()]
    pts = [q for d in b.GetDrawings() if d.GetLayer() == pcbnew.Edge_Cuts for q in (d.GetStart(), d.GetEnd())]
    ex0, ey0 = min(mm(q.x) for q in pts) + E, min(mm(q.y) for q in pts) + E
    ex1, ey1 = max(mm(q.x) for q in pts) - E, max(mm(q.y) for q in pts) - E

    def fits(t, w):
        n, x1, y1, x2, y2 = seg[id(t)]
        h = w / 2
        if min(x1, x2) - h < ex0 or min(y1, y2) - h < ey0 or max(x1, x2) + h > ex1 or max(y1, y2) + h > ey1:
            return False
        s = (x1, y1, x2, y2)
        if any(pn and pn != n and rs_gap(r, s) < h + C for pn, r in pads):
            return False
        for o in tracks:
            if o is t or seg[id(o)][0] == n:
                continue
            if seg_seg(s, seg[id(o)][1:]) < h + width[id(o)] / 2 + C:
                return False
        return True

    old, done, short = {}, collections.defaultdict(float), collections.defaultdict(float)
    for t in sorted(tracks, key=lambda t: -rule(seg[id(t)][0])):          # power first
        n = seg[id(t)][0]
        w0, want = width[id(t)], rule(n)
        if w0 + 1e-6 >= want:
            continue
        L = mm(t.GetLength())
        w = want
        while w > w0 + 1e-6 and not fits(t, w):
            w = round(w - 0.1, 2)
        if w > w0 + 1e-6:
            old[id(t)] = w0
            width[id(t)] = w
            t.SetWidth(MM(w))
            done[(n, w)] += L
        if w + 1e-6 < want:
            short[(n, want)] += L
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    b.Save(out)
    # KiCad's own check: any widened track in a new error goes back to its old width
    base_v, _ = drc_errors(path) if out != path else (None, None)
    for _ in range(5):
        viol, unc = drc_errors(out)
        bad = set()
        for v in viol:
            for it in v["items"]:
                if it["description"].startswith("Track"):
                    x, y = it["pos"]["x"], it["pos"]["y"]
                    for t in tracks:
                        if id(t) in old:
                            n, x1, y1, x2, y2 = seg[id(t)]
                            if rs_gap((x, y, x, y), (x1, y1, x2, y2)) < width[id(t)] / 2 + 0.05:
                                bad.add(id(t))
        if not bad:
            break
        b = pcbnew.LoadBoard(out)
        for t in [t for t in b.GetTracks() if t.GetClass() == "PCB_TRACK" and t.GetLayer() == pcbnew.B_Cu]:
            key = (t.GetNetname(), mm(t.GetStart().x), mm(t.GetStart().y), mm(t.GetEnd().x), mm(t.GetEnd().y))
            for tid in list(bad):
                if seg[tid] == key:
                    t.SetWidth(MM(old[tid])); bad.discard(tid); old.pop(tid)
        pcbnew.ZONE_FILLER(b).Fill(b.Zones())
        b.Save(out)
    print("widened:", ", ".join(f"{n} -> {w} mm ({L:.0f} mm)" for (n, w), L in sorted(done.items())) or "nothing")
    print("still under the rule (no room):", ", ".join(f"{n} < {w} mm ({L:.0f} mm)" for (n, w), L in sorted(short.items())) or "none")
    viol, unc = drc_errors(out)
    print(f"DRC: {len(viol)} errors, {len(unc)} unconnected -> {out}")


if __name__ == "__main__":
    main()
