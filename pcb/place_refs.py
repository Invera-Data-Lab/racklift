"""Place every part's silkscreen label beside its own part, or hide it (never a label that points at the wrong part).

What it is: run with KiCad's own Python on a hand-edited board (KiCad must not have the board open):
    python3 pcb/place_refs.py <board.kicad_pcb> [<board.py>] [--size 0.8] [--dry <out.kicad_pcb>]
Labels it places:
  - board texts that name a part: the board module's LABELS (("TMC2209", "U_TMC"), ...) and any text whose first
    word is a reference ("C1 220uF 35V", "R5 10k"). They keep their text and size; if one finds no spot it is removed
    and the part's reference is used instead. A part named by a board text gets no reference (it would print twice).
  - every other part's reference, at --size mm (default 0.8, 0.15 mm stroke).
How a spot is chosen: round the part's courtyard (above, below, left, right; level and turned 90 deg; stepping out to
2.5 mm, and for long parts also along their length), the nearest spot where the text is clear of every pad by 0.15 mm,
of all other silkscreen (logos, outlines, labels already placed) by 0.2 mm and of the board edge by 0.5 mm, AND its
centre is closer to its own part than to any other part by 0.3 mm. No such spot: the reference is hidden.
Biggest parts go first. Only silkscreen texts change: copper, mask, paste, drill and part positions stay the same.
Board texts that name no part (title, "GND" / "+BAT" polarity marks) are kept where they are.
"""
import importlib.util
import math
import sys

import pcbnew

mm, F = pcbnew.ToMM, pcbnew.FromMM
SILK = (pcbnew.F_SilkS, pcbnew.B_SilkS)


def rect(bb, g=0.0):
    return (mm(bb.GetLeft()) - g, mm(bb.GetTop()) - g, mm(bb.GetRight()) + g, mm(bb.GetBottom()) + g)


def overlap(a, b):
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def rdist(x, y, r):
    return math.hypot(max(r[0] - x, 0, x - r[2]), max(r[1] - y, 0, y - r[3]))


def main():
    a = sys.argv[1:]
    path = a[0]
    mod = None
    if len(a) > 1 and a[1].endswith(".py"):
        spec = importlib.util.spec_from_file_location("board", a[1]); mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
    size = float(a[a.index("--size") + 1]) if "--size" in a else 0.8
    out = a[a.index("--dry") + 1] if "--dry" in a else path
    b = pcbnew.LoadBoard(path)
    edge = rect(b.GetBoardEdgesBoundingBox(), -0.5)
    fps = list(b.GetFootprints())
    FP = {f.GetReference(): f for f in fps}

    def court(f):
        bb = f.GetCourtyard(pcbnew.B_CrtYd if f.IsFlipped() else pcbnew.F_CrtYd).BBox()
        return rect(bb) if bb.GetWidth() > 0 else rect(f.GetBoundingBox(False, False))

    C = {r: court(f) for r, f in FP.items()}
    parts = [r for r in FP if not r.startswith("FID")]
    pads = {l: [] for l in SILK}
    obst = {l: [] for l in SILK}          # (owner ref or "", rect)
    for f in fps:
        for p in f.Pads():
            r = rect(p.GetBoundingBox(), 0.15)
            if p.IsOnLayer(pcbnew.F_Cu): pads[pcbnew.F_SilkS].append(r)
            if p.IsOnLayer(pcbnew.B_Cu): pads[pcbnew.B_SilkS].append(r)
        for g in f.GraphicalItems():
            if g.GetLayer() in SILK and not isinstance(g, pcbnew.PCB_FIELD):
                obst[g.GetLayer()].append((f.GetReference(), rect(g.GetBoundingBox(), 0.2)))
        if f.Value().IsVisible() and f.Value().GetLayer() in SILK:
            obst[f.Value().GetLayer()].append((f.GetReference(), rect(f.Value().GetBoundingBox(), 0.2)))

    owner_of = dict((t, r) for t, r in (getattr(mod, "LABELS", []) if mod else []))
    movable = []                           # (text item, owner ref)
    for d in list(b.GetDrawings()):
        if d.GetLayer() not in SILK:
            continue
        if isinstance(d, pcbnew.PCB_TEXT):
            t = d.GetText().replace("\n", " ")
            own = owner_of.get(t) or (t.split()[0] if t.split() and t.split()[0] in FP else None)
            if own in FP:
                movable.append((d, own)); continue
        obst[d.GetLayer()].append(("", rect(d.GetBoundingBox(), 0.2)))

    def place(item, ref, lay):
        c = C[ref]; cx, cy = (c[0] + c[2]) / 2, (c[1] + c[3]) / 2
        long_ = max(c[2] - c[0], c[3] - c[1]) > 6
        for step in [0.0, 0.25, 0.5, 0.8, 1.2, 1.7, 2.5]:
            for ang in (0, 90):
                item.SetTextAngleDegrees(ang)
                item.SetPosition(pcbnew.VECTOR2I(F(cx), F(cy)))
                r0 = rect(item.GetBoundingBox()); w, h = r0[2] - r0[0], r0[3] - r0[1]
                cands = [(cx, c[1] - step - h / 2), (cx, c[3] + step + h / 2),
                         (c[0] - step - w / 2, cy), (c[2] + step + w / 2, cy)]
                if long_:                  # long connectors / chips: also near their ends
                    for fr in (0.2, 0.8):
                        cands += [(c[0] - step - w / 2, c[1] + fr * (c[3] - c[1])), (c[2] + step + w / 2, c[1] + fr * (c[3] - c[1])),
                                  (c[0] + fr * (c[2] - c[0]), c[1] - step - h / 2), (c[0] + fr * (c[2] - c[0]), c[3] + step + h / 2)]
                for x, y in cands:
                    item.SetPosition(pcbnew.VECTOR2I(F(x), F(y)))
                    r = rect(item.GetBoundingBox())
                    if not (edge[0] <= r[0] and r[2] <= edge[2] and edge[1] <= r[1] and r[3] <= edge[3]):
                        continue
                    if any(overlap(r, p) for p in pads[lay]) or any(overlap(r, o) for own, o in obst[lay] if own != ref):
                        continue
                    lx, ly = (r[0] + r[2]) / 2, (r[1] + r[3]) / 2
                    if min(rdist(lx, ly, C[g]) for g in parts if g != ref) < rdist(lx, ly, c) + 0.3:
                        continue
                    obst[lay].append((ref, rect(item.GetBoundingBox(), 0.2)))
                    return True
        return False

    big = lambda r: -(C[r][2] - C[r][0]) * (C[r][3] - C[r][1])
    named, dropped = set(), []
    for d, own in sorted(movable, key=lambda m: big(m[1])):
        if place(d, own, d.GetLayer()):
            named.add(own)
        else:
            dropped.append(d.GetText()); b.Remove(d)
    placed, hid = 0, []
    for ref in sorted(FP, key=big):
        f = FP[ref]; fld = f.Reference()
        if ref.startswith("FID") or (ref.startswith("H") and ref[1:].isdigit()) or ref in named:
            fld.SetVisible(False); continue
        lay = pcbnew.B_SilkS if f.IsFlipped() else pcbnew.F_SilkS
        fld.SetLayer(lay); fld.SetVisible(True); fld.SetKeepUpright(True)
        fld.SetTextSize(pcbnew.VECTOR2I(F(size), F(size))); fld.SetTextThickness(F(0.15))
        if place(fld, ref, lay):
            placed += 1
        else:
            fld.SetVisible(False); hid.append(ref)
    b.Save(out)
    print(f"board labels placed {len(named)}, removed {dropped}; refs placed {placed}, hidden {len(hid)}: {sorted(hid)} -> {out}")


if __name__ == "__main__":
    main()
