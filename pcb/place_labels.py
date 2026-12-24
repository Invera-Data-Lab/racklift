"""Re-place a board's labels after it was edited by hand in KiCad: copper labels next to their own part, small silkscreen refs.

What it is: run with KiCad's own Python (it needs `pcbnew`); `python3 pcb/place_labels.py <board>.py <board>.kicad_pcb`.
    python place_labels.py <board.py> <board.kicad_pcb> [--silk 0.8] [--dry <out.kicad_pcb>]
  (make_pcb.py --regenerate runs it on the new board; run it yourself after moving parts in KiCad)
What it does:
  - copper labels (B.Cu, mirrored so they read from the copper side): every entry of the board module's LABELS
    ("text", ref) goes in the nearest free spot round that part's body, clear of all copper by CLEARANCE + 0.2 mm and of
    the board edge by EDGE_CLEARANCE; LABEL_SIZE first, then 1.0 mm, flat then upright. Old copies of those texts are
    removed first (other copper text you added stays and is kept clear of). A ("text", [x0, y0, x1, y1]) entry goes in that
    box, measured from the board outline's top-left corner.
  - silkscreen (F.SilkS, for boards whose silkscreen is printed), at the module's SILK_SIZE (or --silk) mm: a part with a
    LABELS entry gets that whole label (pin order) instead of its reference, a resistor / capacitor its reference + value
    ("R1 10k", "C1 100nF", right beside the part so it stays readable once fitted), every other part its reference; each in the
    nearest spot beside its part that is off all pads, wire links, pin-1 marks, other text (0.8 mm gap) and the edge.
    Footprint silkscreen lines that run over a pad are removed (a printed silkscreen is not clipped like a PCB shop's).
    Mounting-hole refs are hidden; a copied part's duplicate reference gets the next free number.
  - values (F.Fab, not manufactured): in the middle of each part's body, so none sits off the board; mounting holes' hidden.
It expects the board module's LABELS / LABEL_SIZE / CLEARANCE / EDGE_CLEARANCE. KiCad must not have the board open
(save and close it first), or KiCad's next save puts the old labels back.
"""
import importlib.util
import math
import sys

import pcbnew

MM = pcbnew.FromMM
mm = pcbnew.ToMM


def load(path):
    spec = importlib.util.spec_from_file_location("board", path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def rect(bb, grow=0.0):
    return (mm(bb.GetX()) - grow, mm(bb.GetY()) - grow, mm(bb.GetRight()) + grow, mm(bb.GetBottom()) + grow)


def rr_gap(a, b):
    dx = max(0.0, a[0] - b[2], b[0] - a[2])
    dy = max(0.0, a[1] - b[3], b[1] - a[3])
    return math.hypot(dx, dy)


def pt_seg(px, py, x1, y1, x2, y2):
    vx, vy = x2 - x1, y2 - y1
    L = vx * vx + vy * vy
    t = 0.0 if L == 0 else max(0.0, min(1.0, ((px - x1) * vx + (py - y1) * vy) / L))
    return math.hypot(px - x1 - t * vx, py - y1 - t * vy)


def seg_hits_rect(x1, y1, x2, y2, r):
    """Liang-Barsky: does the segment cross the rectangle?"""
    t0, t1, dx, dy = 0.0, 1.0, x2 - x1, y2 - y1
    for p, q in ((-dx, x1 - r[0]), (dx, r[2] - x1), (-dy, y1 - r[1]), (dy, r[3] - y1)):
        if p == 0:
            if q < 0:
                return False
        else:
            t = q / p
            if p < 0:
                t0 = max(t0, t)
            else:
                t1 = min(t1, t)
            if t0 > t1:
                return False
    return True


def rs_gap(r, s):
    x1, y1, x2, y2 = s
    if seg_hits_rect(x1, y1, x2, y2, r):
        return 0.0
    d = min(pt_seg(cx, cy, x1, y1, x2, y2) for cx, cy in ((r[0], r[1]), (r[2], r[1]), (r[0], r[3]), (r[2], r[3])))
    return min(d, rr_gap((x1, y1, x1, y1), r), rr_gap((x2, y2, x2, y2), r))


def ring(body, w, h, rmax=10.0):
    """candidate centres round a body: just outside each side first, then further out, 15 degree steps."""
    x0, y0, x1, y1 = body
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    r = 0.0
    while r <= rmax:
        for a in range(0, 360, 15):
            c, s = math.cos(math.radians(a)), math.sin(math.radians(a))
            # scale to the body's box: the label touches the body side it faces, plus r
            k = min(((x1 - x0) / 2 + w / 2 + r) / abs(c) if abs(c) > 1e-6 else 1e9,
                    ((y1 - y0) / 2 + h / 2 + r) / abs(s) if abs(s) > 1e-6 else 1e9)
            yield cx + c * k, cy + s * k
        r += 0.4


def aligned(r, near):
    """the label shares the part's x span or y span: it sits beside the part, not off one of its corners"""
    return min(r[2], near[2]) - max(r[0], near[0]) > 0.5 or min(r[3], near[3]) - max(r[1], near[1]) > 0.5 \
        or near[0] == near[2]                                     # a point anchor (a pad / box centre): any side


def nearest(near, w, h, rmax, ok):
    """of all free candidate centres round `near`, the one closest to its centre (so a label sits beside the middle of
    its part, not at a far corner); None if nothing is free."""
    cx, cy = (near[0] + near[2]) / 2, (near[1] + near[3]) / 2
    best = None
    for x, y in ring(near, w, h, rmax):
        d = math.hypot(x - cx, y - cy)
        if best and d >= best[0]:
            continue
        r = (x - w / 2, y - h / 2, x + w / 2, y + h / 2)
        if aligned(r, near) and ok(r):
            best = (d, x, y, r)
    return best[1:] if best else None


def main():
    args = sys.argv[1:]
    mod, path = load(args[0]), args[1]
    silk = float(args[args.index("--silk") + 1]) if "--silk" in args else getattr(mod, "SILK_SIZE", 0.8)
    out = args[args.index("--dry") + 1] if "--dry" in args else path
    b = pcbnew.LoadBoard(path)
    edge = rect(b.GetBoardEdgesBoundingBox())
    ex = mod.EDGE_CLEARANCE + 0.1
    inner = (edge[0] + ex, edge[1] + ex, edge[2] - ex, edge[3] - ex)
    inside = lambda r: r[0] >= inner[0] and r[1] >= inner[1] and r[2] <= inner[2] and r[3] <= inner[3]
    if getattr(mod, "OUTLINE", None):                       # an odd-shaped board: all four corners inside its outline
        sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
        from build_pcb import inset
        poly = [(edge[0] + x, edge[1] + y) for x, y in inset([tuple(q) for q in mod.OUTLINE], ex)]

        def in_poly(x, y):
            c = False
            for i in range(len(poly)):
                (x1, y1), (x2, y2) = poly[i], poly[i - 1]
                if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
                    c = not c
            return c
        box_in = inside
        inside = lambda r: box_in(r) and all(in_poly(x, y) for x, y in ((r[0], r[1]), (r[2], r[1]), (r[0], r[3]), (r[2], r[3])))
    renamed = []
    seen = set(f.GetReference() for f in b.GetFootprints())
    used = set()
    for f in b.GetFootprints():                              # a copied part keeps its reference: give it the next free one
        r = f.GetReference()
        if r and r in used:
            pre = r.rstrip("0123456789")
            n = 1
            while f"{pre}{n}" in seen:
                n += 1
            f.SetReference(f"{pre}{n}")
            seen.add(f"{pre}{n}")
            renamed.append(f"{r} -> {pre}{n}")
            r = f"{pre}{n}"
        used.add(r)
    fps = {f.GetReference(): f for f in b.GetFootprints()}
    # read everything before changing anything: KiCad's Python iterators break once an item is deleted
    drawings = list(b.GetDrawings())
    tracks = list(b.GetTracks())
    footprints = list(b.GetFootprints())                     # wire-link pads have no reference: not all are in fps
    fp_graphics = [(f, list(f.GraphicalItems())) for f in footprints]
    all_pads = [p for f in footprints for p in f.Pads()]
    body = {}
    for r, f in fps.items():
        f.BuildCourtyardCaches()
        cy = f.GetCourtyard(pcbnew.F_CrtYd)
        body[r] = rect(cy.BBox()) if cy.OutlineCount() else rect(f.GetBoundingBox(False))

    def anchor(where):
        """a part's body, or "REF.PAD": that one pad"""
        if "." in where:
            ref, num = where.split(".", 1)
            q = [p for p in (fps[ref].Pads() if ref in fps else []) if p.GetNumber() == num]
            return rect(q[0].GetBoundingBox()) if q else None
        return body.get(where)

    # ---- copper labels -------------------------------------------------------------------------------------------
    keep = mod.CLEARANCE + 0.2
    texts = {t for t, _ in mod.LABELS}
    # labels an older run wrote under a net's former name (+12V -> VBAT): this script's labels all start with a ref
    old_names = getattr(mod, "OLD_LABEL_WORDS", {"12V": "VBAT"})
    texts |= {t.replace(new, old) for t in list(texts) for old, new in old_names.items() if new in t}
    # a label may have gone down as just its part's reference ("J8") on an earlier run: those are ours too
    texts |= {t.split()[0] for t, w in mod.LABELS if isinstance(w, str) and t.split()[0] == w.split(".")[0]}
    for d in [d for d in drawings if isinstance(d, pcbnew.PCB_TEXT) and d.GetLayer() == pcbnew.B_Cu and d.GetText().replace("\n", " ") in texts]:
        drawings.remove(d)
        b.Delete(d)
    segs = [(mm(t.GetStart().x), mm(t.GetStart().y), mm(t.GetEnd().x), mm(t.GetEnd().y), mm(t.GetWidth()) / 2)
            for t in tracks if t.GetClass() == "PCB_TRACK" and t.GetLayer() == pcbnew.B_Cu]
    pads = [rect(p.GetBoundingBox()) for p in all_pads
            if p.IsOnLayer(pcbnew.B_Cu) or p.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH]
    taken = [rect(d.GetBoundingBox()) for d in drawings if isinstance(d, pcbnew.PCB_TEXT) and d.GetLayer() == pcbnew.B_Cu]

    def copper_free(r):
        return (inside(r) and all(rr_gap(r, p) >= keep for p in pads) and all(rr_gap(r, t) >= keep for t in taken)
                and all(rs_gap(r, s[:4]) >= s[4] + keep for s in segs))

    size = getattr(mod, "LABEL_SIZE", 1.2)
    placed, failed = [], []
    for s, where in (mod.LABELS if getattr(mod, "COPPER_LABELS", True) else []):   # COPPER_LABELS = False: silkscreen only
        if isinstance(where, str):
            near = anchor(where)
            if not near:
                failed.append(s + " (no part " + where + ")")
                continue
        else:
            near = (edge[0] + where[0], edge[1] + where[1], edge[0] + where[2], edge[1] + where[3])
            cx, cy = (near[0] + near[2]) / 2, (near[1] + near[3]) / 2
            near = (cx, cy, cx, cy)
        t = pcbnew.PCB_TEXT(b)
        t.SetLayer(pcbnew.B_Cu)
        t.SetMirrored(True)
        best = None
        words = s.split()
        two = " ".join(words[:(len(words) + 1) // 2]) + "\n" + " ".join(words[(len(words) + 1) // 2:])
        # the whole label beside the part (one line, then two); in a crowded spot just the part's reference (the printed
        # silkscreen carries the whole label); a label for a box may move further
        short = isinstance(where, str) and words[0] == where.split(".")[0]
        tries = ([(s, 6.0), (two, 6.0)] + ([(words[0], 10.0)] if short else [(s, 15.0), (two, 15.0)])
                 if isinstance(where, str) else [(s, 30.0), (two, 30.0)])
        for text, rmax in tries:
            if best or (text == two and len(words) < 2):
                break
            t.SetText(text)
            for sz, ang in ((size, 0), (size, 90), (1.0, 0), (1.0, 90)):
                t.SetTextSize(pcbnew.VECTOR2I(MM(sz), MM(sz)))
                t.SetTextThickness(MM(sz * 0.15))
                t.SetTextAngleDegrees(ang)
                t.SetPosition(pcbnew.VECTOR2I(0, 0))
                r0 = rect(t.GetBoundingBox())
                w, h = r0[2] - r0[0], r0[3] - r0[1]
                best = nearest(near, w, h, rmax, copper_free)
                if best:
                    break
            if best:
                break
        if not best:
            failed.append(s)
            continue
        x, y, r = best
        t.SetPosition(pcbnew.VECTOR2I(MM(x), MM(y)))
        cr = rect(t.GetBoundingBox())                       # nudge so the real box sits where the test box was
        t.Move(pcbnew.VECTOR2I(MM(r[0] - cr[0]), MM(r[1] - cr[1])))
        b.Add(t)
        taken.append(rect(t.GetBoundingBox()))
        placed.append(s if t.GetText().replace("\n", " ") == s else s + " (ref only)")

    # ---- silkscreen lines on pads: a printed silkscreen is not clipped by a PCB shop, so ink would land on the pads ---
    padr = [rect(p.GetBoundingBox(), 0.15) for p in all_pads]
    def on_pad(g):
        if g.GetShape() != pcbnew.SHAPE_T_SEGMENT:
            return False
        sg = (mm(g.GetStart().x), mm(g.GetStart().y), mm(g.GetEnd().x), mm(g.GetEnd().y))
        return any(rs_gap(r, sg) < mm(g.GetWidth()) / 2 for r in padr)
    clipped = 0
    for f, items in fp_graphics:
        for g in [g for g in items if g.GetLayer() == pcbnew.F_SilkS and isinstance(g, pcbnew.PCB_SHAPE) and on_pad(g)]:
            f.Remove(g)
            clipped += 1
    for g in [g for g in drawings if g.GetLayer() == pcbnew.F_SilkS and isinstance(g, pcbnew.PCB_SHAPE) and on_pad(g)]:
        drawings.remove(g)
        b.Delete(g)
        clipped += 1

    # ---- silkscreen: a part with a label gets the whole label (pin order); every other part its reference ----------
    # resistors and capacitors: reference + value ("R1 10k", "C1 100nF"), so the board shows what to fit where
    valued = {r: f.GetValue() for r, f in fps.items() if r[:1] in ("R", "C") and r[1:].isdigit() and f.GetValue()}
    mine = lambda t: t in texts or t.split(" ")[0] in valued            # texts this script wrote on an earlier run
    for d in [d for d in drawings if isinstance(d, pcbnew.PCB_TEXT) and d.GetLayer() == pcbnew.F_SilkS
              and mine(d.GetText().replace("\n", " "))]:
        drawings.remove(d)
        b.Delete(d)
    allpads = [rect(p.GetBoundingBox(), 0.25) for p in all_pads]
    silk_taken = [rect(d.GetBoundingBox(), 0.8) for d in drawings
                  if isinstance(d, pcbnew.PCB_TEXT) and d.GetLayer() == pcbnew.F_SilkS]
    silk_taken += [rect(t.GetBoundingBox(), 0.3) for t in tracks if t.GetLayer() == pcbnew.F_Cu]     # wire links on top
    for f, items in fp_graphics:                                                                # pin-1 marks
        for g in items:
            if g.GetLayer() == pcbnew.F_SilkS and isinstance(g, pcbnew.PCB_SHAPE):
                q = rect(g.GetBoundingBox())
                if q[2] - q[0] < 2.5 and q[3] - q[1] < 2.5:
                    silk_taken.append((q[0] - 0.3, q[1] - 0.3, q[2] + 0.3, q[3] + 0.3))
    edge_in = (edge[0] + 0.7, edge[1] + 0.7, edge[2] - 0.7, edge[3] - 0.7)   # silkscreen keeps 0.7 mm from the edge
    label_of = {where.split(".")[0]: (txt, where) for txt, where in mod.LABELS if isinstance(where, str)}
    for r, v in valued.items():                                          # "C5 +" -> "C5 1000uF 16V +"
        txt, where = label_of.get(r, (r, r))
        rest = txt.split(" ", 1)[1] if " " in txt else ""
        label_of[r] = (f"{r} {v}" + (f" {rest}" if rest else ""), where)

    def put(item, near, own):
        """nearest spot round `near` off all pads, other silk text and the edge; first also off other parts' bodies."""
        others = [body[k] for k in fps if k and k != own]
        if own in valued:                                    # a resistor / capacitor: right beside it (visible once fitted)
            for ang in (0, 90):
                item.SetTextAngleDegrees(ang)
                item.SetPosition(pcbnew.VECTOR2I(0, 0))
                r0 = rect(item.GetBoundingBox())
                w, h = r0[2] - r0[0], r0[3] - r0[1]
                ok2 = lambda q: ((inside(q) if getattr(mod, "OUTLINE", None) else True) and q[0] >= edge_in[0] and q[1] >= edge_in[1] and q[2] <= edge_in[2] and q[3] <= edge_in[3]
                                 and all(rr_gap(q, p) > 0 for p in allpads) and all(rr_gap(q, t) > 0 for t in silk_taken)
                                 and not any(rr_gap(q, o) == 0 for o in others))
                got = nearest(near, w, h, 1.6, ok2)
                if got:
                    x, y, q = got
                    item.SetPosition(pcbnew.VECTOR2I(MM(x), MM(y)))
                    cr = rect(item.GetBoundingBox())
                    item.Move(pcbnew.VECTOR2I(MM(q[0] - cr[0]), MM(q[1] - cr[1])))
                    silk_taken.append(rect(item.GetBoundingBox(), 0.8))
                    return True
        if own in valued and own.startswith("R"):            # no room beside: inside its own outline, between the legs
            x0, y0, x1, y1 = body[own]
            for ang in ((0, 90) if x1 - x0 >= y1 - y0 else (90, 0)):
                item.SetTextAngleDegrees(ang)
                item.SetPosition(pcbnew.VECTOR2I(MM((x0 + x1) / 2), MM((y0 + y1) / 2)))
                q = rect(item.GetBoundingBox())
                if all(rr_gap(q, p) > 0 for p in allpads) and all(rr_gap(q, t) > 0 for t in silk_taken):
                    silk_taken.append(rect(item.GetBoundingBox(), 0.8))
                    return True
        for strict in (True, False):
            for ang in (0, 90):
                item.SetTextAngleDegrees(ang)
                item.SetPosition(pcbnew.VECTOR2I(0, 0))
                r0 = rect(item.GetBoundingBox())
                w, h = r0[2] - r0[0], r0[3] - r0[1]
                def ok(q):
                    return (inside(q) if getattr(mod, "OUTLINE", None) else True) and (q[0] >= edge_in[0] and q[1] >= edge_in[1] and q[2] <= edge_in[2] and q[3] <= edge_in[3]
                            and all(rr_gap(q, p) > 0 for p in allpads) and all(rr_gap(q, t) > 0 for t in silk_taken)
                            and not (strict and any(rr_gap(q, o) == 0 for o in others)))
                got = nearest(near, w, h, 5.0, ok)
                if got:
                    x, y, q = got
                    item.SetPosition(pcbnew.VECTOR2I(MM(x), MM(y)))
                    cr = rect(item.GetBoundingBox())
                    item.Move(pcbnew.VECTOR2I(MM(q[0] - cr[0]), MM(q[1] - cr[1])))
                    silk_taken.append(rect(item.GetBoundingBox(), 0.8))   # a clear gap: two labels never read as one
                    return True
        return False

    refs_done, silk_labels, refs_failed = 0, 0, []
    # labelled parts first (longest text), then big parts: small ones squeeze into what is left
    order = sorted((k for k in fps if k), key=lambda k: (k not in valued, k not in label_of, -len(label_of.get(k, ("", ""))[0]),
                                                         -(body[k][2] - body[k][0]) * (body[k][3] - body[k][1])))
    for r in order:
        f, fld = fps[r], fps[r].Reference()
        fld.SetLayer(pcbnew.F_SilkS)
        fld.SetTextSize(pcbnew.VECTOR2I(MM(silk), MM(silk)))
        fld.SetTextThickness(MM(max(0.12, silk * 0.15)))
        if "MountingHole" in f.GetFPID().GetUniStringLibItemName():
            fld.SetVisible(False)
            continue
        if r in label_of:
            t = pcbnew.PCB_TEXT(b)
            t.SetText(label_of[r][0])
            t.SetLayer(pcbnew.F_SilkS)
            t.SetTextSize(pcbnew.VECTOR2I(MM(silk), MM(silk)))
            t.SetTextThickness(MM(max(0.12, silk * 0.15)))
            if put(t, anchor(label_of[r][1]) or body[r], r):
                b.Add(t)
                fld.SetVisible(False)                        # the label starts with the reference
                silk_labels += 1
                continue
        fld.SetVisible(True)
        if put(fld, body[r], r):
            refs_done += 1
        else:
            refs_failed.append(r)

    # ---- values (F.Fab, never manufactured): in the middle of each part's body, never off the board -----------------
    for r, f in fps.items():
        if not r:
            continue
        v = f.Value()
        if "MountingHole" in f.GetFPID().GetUniStringLibItemName():
            v.SetVisible(False)
            continue
        x0, y0, x1, y1 = body[r]
        v.SetLayer(pcbnew.B_Fab if f.IsFlipped() else pcbnew.F_Fab)   # a part flipped onto the copper side: its own side
        v.SetTextSize(pcbnew.VECTOR2I(MM(silk), MM(silk)))
        v.SetTextThickness(MM(max(0.12, silk * 0.15)))
        v.SetTextAngleDegrees(0 if x1 - x0 >= y1 - y0 else 90)
        v.SetPosition(pcbnew.VECTOR2I(MM((x0 + x1) / 2), MM((y0 + y1) / 2)))

    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    b.Save(out)
    print(f"copper labels: {len(placed)} placed" + (f", not placed: {failed}" if failed else ""))
    print(f"silkscreen lines removed from pads: {clipped}")
    print(f"silkscreen at {silk} mm: {silk_labels} part labels, {refs_done} refs" + (f", no free spot: {refs_failed}" if refs_failed else "")
          + (f"; renamed duplicate refs: {renamed}" if renamed else "") + f" -> {out}")


if __name__ == "__main__":
    main()
