"""Add 2-pin parts (pull-downs, filters) to a hand-routed board without rerouting: pad 1 on a track of its signal net
(or at the end of a short new stub from it, up to 5 mm, 0 / 45 / 90 degrees), pad 2 inside the GND fill, all clear of
every other copper. Your existing tracks are not touched.

What it is: run with KiCad's own Python (it needs `pcbnew`):
    python place_on_track.py <board.py> <board.kicad_pcb> REF:NET:VALUE [REF:NET:VALUE ...] [--near REF] [--dry out.kicad_pcb]
    e.g. ... R8:PWM:10k R9:IN1:10k R10:IN2:10k --near J5     (L298N input pull-downs, as close to J5 as possible)
What it does: for each part, tries every point along its net's B.Cu tracks (0.25 mm steps), a 7.62 mm lying resistor
and a 2.54 mm standing one, 4 turns each, with pad 1 on the track and pad 2 on the other end. A spot counts when pad 1
clears every other net's copper by CLEARANCE, pad 2 clears every non-GND copper by CLEARANCE and sits inside the GND fill
(so the refilled zone joins it), both pads keep EDGE_CLEARANCE from the edge and the body's courtyard overlaps no other
part. Of all such spots it takes the one nearest the --near part (else the shortest). Pads get the board's oval shape.
It refills the GND zone and saves; run DRC afterwards (pixi run pcb-leg does). Parts it cannot place are reported.
It expects the board module's CLEARANCE / EDGE_CLEARANCE / PAD_D / PAD_LONG, and KiCad to have the board closed.
"""
import importlib.util
import math
import os
import sys

import pcbnew

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_pcb import FP_ROOT, oval_pads                       # noqa: E402
from place_labels import pt_seg, rect, rr_gap, rs_gap          # noqa: E402

MM = pcbnew.FromMM
mm = pcbnew.ToMM
DIRS = [(1, 0), (0.7071, 0.7071), (0, 1), (-0.7071, 0.7071), (-1, 0), (-0.7071, -0.7071), (0, -1), (0.7071, -0.7071)]
STUBS = [0.0, 1.0, 1.5, 2.0, 2.5, 3.0, 3.5, 4.0, 5.0]      # mm of new track from the existing one to pad 1 (0 = pad on it)
FOOTPRINTS = ["Resistor_THT:R_Axial_DIN0207_L6.3mm_D2.5mm_P7.62mm_Horizontal",
              "Resistor_THT:R_Axial_DIN0207_L6.3mm_D2.5mm_P2.54mm_Vertical"]


def load(path):
    spec = importlib.util.spec_from_file_location("board", path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def main():
    args = sys.argv[1:]
    mod, path = load(args[0]), args[1]
    out = args[args.index("--dry") + 1] if "--dry" in args else path
    near_ref = args[args.index("--near") + 1] if "--near" in args else None
    jobs = [a.split(":") for a in args[2:] if a.count(":") == 2]
    b = pcbnew.LoadBoard(path)
    nets = {n: b.FindNet(n) for n in set([j[1] for j in jobs] + ["GND"])}
    tracks = [t for t in b.GetTracks() if t.GetClass() == "PCB_TRACK" and t.GetLayer() == pcbnew.B_Cu]
    segs = [(t.GetNetname(), mm(t.GetStart().x), mm(t.GetStart().y), mm(t.GetEnd().x), mm(t.GetEnd().y), mm(t.GetWidth()) / 2)
            for t in tracks]
    footprints = list(b.GetFootprints())
    pads = [(p.GetNetname(), rect(p.GetBoundingBox())) for f in footprints for p in f.Pads()]
    texts = [rect(d.GetBoundingBox()) for d in b.GetDrawings() if isinstance(d, pcbnew.PCB_TEXT) and d.GetLayer() == pcbnew.B_Cu]
    yards = []
    for f in footprints:
        f.BuildCourtyardCaches()
        c = f.GetCourtyard(pcbnew.F_CrtYd)
        if c.OutlineCount():
            yards.append(rect(c.BBox()))
    zone = next((z for z in b.Zones() if z.GetNetname() == "GND"), None)
    edge = rect(b.GetBoardEdgesBoundingBox())
    E, C = mod.EDGE_CLEARANCE, mod.CLEARANCE
    nr = rect(b.FindFootprintByReference(near_ref).GetBoundingBox()) if near_ref else None
    near_pt = ((nr[0] + nr[2]) / 2, (nr[1] + nr[3]) / 2) if nr else None

    def clear(r, own):
        """pad rect r clears every copper item not on net `own` (and every copper label) by C"""
        if r[0] < edge[0] + E or r[1] < edge[1] + E or r[2] > edge[2] - E or r[3] > edge[3] - E:
            return False
        if any(n != own and rr_gap(r, q) < C for n, q in pads):
            return False
        if any(s[0] != own and rs_gap(r, s[1:5]) < s[5] + C for s in segs):
            return False
        return all(rr_gap(r, t) >= C for t in texts)

    def in_fill(r):
        if not zone:
            return False
        pts = [((r[0] + r[2]) / 2, (r[1] + r[3]) / 2), (r[0], r[1]), (r[2], r[1]), (r[0], r[3]), (r[2], r[3])]
        return all(zone.HitTestFilledArea(pcbnew.B_Cu, pcbnew.VECTOR2I(MM(x), MM(y)), 0) for x, y in pts)

    W = mod.SIGNAL_W

    def seg_seg(a, c):
        """distance between segments a and c ((x1, y1, x2, y2) each)"""
        def orient(p, q, r):
            return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
        p1, p2, p3, p4 = a[:2], a[2:], c[:2], c[2:]
        d1, d2, d3, d4 = orient(p3, p4, p1), orient(p3, p4, p2), orient(p1, p2, p3), orient(p1, p2, p4)
        if d1 * d2 < 0 and d3 * d4 < 0:
            return 0.0
        return min(pt_seg(*p1, *c), pt_seg(*p2, *c), pt_seg(*p3, *a), pt_seg(*p4, *a))

    def stub_clear(st, own, gnd_pad):
        if any(n != own and rs_gap(q, st) < W / 2 + C for n, q in pads) or rs_gap(gnd_pad, st) < W / 2 + C:
            return False
        if any(s[0] != own and seg_seg(st, s[1:5]) < W / 2 + s[5] + C for s in segs):
            return False
        return all(rs_gap(t, st) >= W / 2 + C for t in texts)

    protos = {}
    for name in FOOTPRINTS:
        lib, fp_name = name.split(":")
        protos[name] = (lib, fp_name)
    placed, failed = [], []
    for ref, net, value in jobs:
        best, why = None, {}
        for fpname in FOOTPRINTS:
            lib, fp_name = protos[fpname]
            fp = pcbnew.FootprintLoad(os.path.join(FP_ROOT, lib + ".pretty"), fp_name)
            oval_pads(fp, mod)
            for rot in (0, 90, 180, 270):
                fp.SetOrientationDegrees(rot)
                fp.SetPosition(pcbnew.VECTOR2I(0, 0))
                p1, p2 = sorted(fp.Pads(), key=lambda p: p.GetNumber())[:2]
                off1 = (mm(p1.GetPosition().x), mm(p1.GetPosition().y))
                r1 = rect(p1.GetBoundingBox()); r2 = rect(p2.GetBoundingBox())
                fp.BuildCourtyardCaches()
                cy = fp.GetCourtyard(pcbnew.F_CrtYd)
                ry = rect(cy.BBox()) if cy.OutlineCount() else rect(fp.GetBoundingBox(False))
                for s in segs:
                    if s[0] != net:
                        continue
                    L = math.hypot(s[3] - s[1], s[4] - s[2])
                    for k, (ux, uy), stub in ((k, u, st) for k in range(int(L / 0.25) + 1) for u in DIRS for st in STUBS):
                        if stub == 0 and (ux, uy) != DIRS[0]:
                            continue
                        t = k * 0.25 / L if L else 0
                        tx, ty = s[1] + t * (s[3] - s[1]), s[2] + t * (s[4] - s[2])        # the point on the track
                        x, y = tx + ux * stub, ty + uy * stub                               # pad 1, at the stub's end
                        dx, dy = x - off1[0], y - off1[1]
                        q1 = (r1[0] + dx, r1[1] + dy, r1[2] + dx, r1[3] + dy)
                        q2 = (r2[0] + dx, r2[1] + dy, r2[2] + dx, r2[3] + dy)
                        qy = (ry[0] + dx, ry[1] + dy, ry[2] + dx, ry[3] + dy)
                        score = math.hypot(x - near_pt[0], y - near_pt[1]) if near_pt else 0
                        score += 0.0 if "Horizontal" in fpname else 0.5      # either is fine; lying flat is lower
                        score += 2.0 * stub                                  # a pad right on the track beats a stub
                        if best and score >= best[0]:
                            continue
                        if any(rr_gap(qy, o) == 0 for o in yards):
                            why["body over a part"] = why.get("body over a part", 0) + 1
                            continue
                        if not clear(q1, net):
                            why["pad 1 too close"] = why.get("pad 1 too close", 0) + 1
                            continue
                        if not clear(q2, "GND"):
                            why["pad 2 too close"] = why.get("pad 2 too close", 0) + 1
                            continue
                        if not in_fill(q2):
                            why["pad 2 not in GND fill"] = why.get("pad 2 not in GND fill", 0) + 1
                            continue
                        st = (tx, ty, x, y)
                        if stub and not stub_clear(st, net, q2):
                            why["stub too close"] = why.get("stub too close", 0) + 1
                            continue
                        best = (score, fpname, rot, dx, dy, q1, q2, qy, st if stub else None)
        if not best:
            failed.append(f"{ref} (rejected: {why})")
            continue
        score, fpname, rot, dx, dy, q1, q2, qy, st = best
        if st:                                               # the short stub from the track to pad 1
            tr = pcbnew.PCB_TRACK(b)
            tr.SetLayer(pcbnew.B_Cu)
            tr.SetWidth(MM(W))
            tr.SetNet(nets[net])
            tr.SetStart(pcbnew.VECTOR2I(MM(st[0]), MM(st[1])))
            tr.SetEnd(pcbnew.VECTOR2I(MM(st[2]), MM(st[3])))
            b.Add(tr)
            segs.append((net, *st, W / 2))
        lib, fp_name = protos[fpname]
        fp = pcbnew.FootprintLoad(os.path.join(FP_ROOT, lib + ".pretty"), fp_name)
        oval_pads(fp, mod)
        fp.SetReference(ref)
        fp.SetValue(value)
        fp.SetOrientationDegrees(rot)
        fp.SetPosition(pcbnew.VECTOR2I(MM(dx), MM(dy)))
        for p in fp.Pads():
            p.SetNet(nets[net] if p.GetNumber() == "1" else nets["GND"])
        b.Add(fp)
        yards.append(qy)                                     # the next part keeps clear of this one
        pads.append((net, q1)); pads.append(("GND", q2))
        placed.append(f"{ref} {value} ({net} -> GND){' + %.1f mm stub' % math.hypot(st[2]-st[0], st[3]-st[1]) if st else ''} at {mm(fp.GetPosition().x):.2f}, {mm(fp.GetPosition().y):.2f}"
                      f" {'lying 7.62 mm' if 'Horizontal' in fpname else 'standing 2.54 mm'}, {rot} deg")
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    b.Save(out)
    for p in placed:
        print("placed", p)
    if failed:
        print("no spot found for:", ", ".join(failed))


if __name__ == "__main__":
    main()
