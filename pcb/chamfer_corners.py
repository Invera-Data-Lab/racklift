"""Chamfer square (90 deg) track corners with a 45 deg piece, keeping DRC clean.

What it does: on a KiCad board, finds every spot where exactly two tracks of the same net, layer and width
meet at about 90 deg (no pad, via or third track there). It shortens both tracks by up to CHAMFER mm (at most
40 % of either track), then joins them with a 45 deg segment. It then refills the zones and runs kicad-cli DRC,
and undoes every corner whose new or shortened tracks appear in an error. That repeats until no new errors
are left.

Usage (KiCad's Python):
    python3 pcb/chamfer_corners.py <board.kicad_pcb> [--chamfer 0.5] [--dry-run]
Expects: kicad-cli at the macOS KiCad path (or $KICAD_CLI). The board must not be open in KiCad.
Run pcb/power_check.py afterwards: the widths stay the same, but the copper paths get slightly shorter.
"""
import json, math, os, subprocess, sys, tempfile
import pcbnew

CLI = os.environ.get("KICAD_CLI", "/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli")
mm, F = pcbnew.ToMM, pcbnew.FromMM


def corners(board):
    ends = {}
    for t in board.GetTracks():
        if t.GetClass() != "PCB_TRACK":
            continue
        for which, p in (("s", t.GetStart()), ("e", t.GetEnd())):
            ends.setdefault((t.GetLayer(), p.x, p.y), []).append((t, which))
    vias = {(v.GetPosition().x, v.GetPosition().y) for v in board.GetTracks() if v.GetClass() == "PCB_VIA"}
    pads = [p for f in board.GetFootprints() for p in f.Pads()]
    out = []
    for (layer, x, y), lst in ends.items():
        if len(lst) != 2 or (x, y) in vias:
            continue
        (a, wa), (b, wb) = lst
        if a.GetNetCode() != b.GetNetCode() or a.GetWidth() != b.GetWidth():
            continue
        P = pcbnew.VECTOR2I(x, y)
        if any(p.IsOnLayer(layer) and p.HitTest(P) for p in pads):
            continue
        def away(t, w):                      # unit vector from the corner along the track
            o = t.GetEnd() if w == "s" else t.GetStart()
            dx, dy = o.x - x, o.y - y
            L = math.hypot(dx, dy)
            return (dx / L, dy / L, L) if L else None
        da, db = away(a, wa), away(b, wb)
        if not da or not db or abs(da[0] * db[0] + da[1] * db[1]) > 0.05:
            continue
        out.append((a, wa, da, b, wb, db, P))
    return out


def apply(board, cs, chamfer):
    done = []
    for a, wa, da, b, wb, db, P in cs:
        c = min(F(chamfer), 0.4 * da[2], 0.4 * db[2])
        if c < F(0.1):
            continue
        pa = pcbnew.VECTOR2I(int(P.x + da[0] * c), int(P.y + da[1] * c))
        pb = pcbnew.VECTOR2I(int(P.x + db[0] * c), int(P.y + db[1] * c))
        (a.SetStart if wa == "s" else a.SetEnd)(pa)
        (b.SetStart if wb == "s" else b.SetEnd)(pb)
        n = pcbnew.PCB_TRACK(board)
        n.SetStart(pa); n.SetEnd(pb); n.SetWidth(a.GetWidth()); n.SetLayer(a.GetLayer()); n.SetNet(a.GetNet())
        board.Add(n)
        done.append(dict(a=a, wa=wa, b=b, wb=wb, P=P, n=n))
    return done


def undo(board, d):
    (d["a"].SetStart if d["wa"] == "s" else d["a"].SetEnd)(d["P"])
    (d["b"].SetStart if d["wb"] == "s" else d["b"].SetEnd)(d["P"])
    board.Delete(d["n"])


def drc(board):
    pcbnew.ZONE_FILLER(board).Fill(board.Zones())
    with tempfile.TemporaryDirectory() as tmp:
        pcb, rpt = os.path.join(tmp, "b.kicad_pcb"), os.path.join(tmp, "r.json")
        board.Save(pcb)
        subprocess.run([CLI, "pcb", "drc", "--format", "json", "--severity-error", "-o", rpt, pcb],
                       capture_output=True)
        r = json.load(open(rpt))
    bad = set()
    for v in r.get("violations", []) + r.get("unconnected_items", []):
        for it in v.get("items", []):
            bad.add(it.get("uuid"))
    return bad, len(r.get("violations", [])), len(r.get("unconnected_items", []))


def main():
    path = sys.argv[1]
    chamfer = float(sys.argv[sys.argv.index("--chamfer") + 1]) if "--chamfer" in sys.argv else 0.5
    board = pcbnew.LoadBoard(path)
    base_bad, base_v, base_u = drc(board)
    cs = corners(board)
    nets = {}
    for c in cs:
        nets[c[0].GetNetname()] = nets.get(c[0].GetNetname(), 0) + 1
    print(f"{len(cs)} square corners found ({sum(v for k, v in nets.items() if k == 'GND')} on GND); "
          f"baseline DRC errors {base_v}, unconnected {base_u}")
    if "--dry-run" in sys.argv:
        return
    done = apply(board, cs, chamfer)
    for rnd in range(6):
        bad, v, u = drc(board)
        hit = [d for d in done if {d["a"].m_Uuid.AsString(), d["b"].m_Uuid.AsString(),
                                   d["n"].m_Uuid.AsString()} & (bad - base_bad)]
        print(f"round {rnd}: {len(done)} chamfered, DRC errors {v}, unconnected {u}, undoing {len(hit)}")
        if not hit:
            break
        for d in hit:
            undo(board, d); done.remove(d)
    bad, v, u = drc(board)
    if v > base_v or u > base_u:
        sys.exit(f"DRC got worse ({v} errors, {u} unconnected vs {base_v}/{base_u}): not saved")
    board.Save(path)
    print(f"saved: {len(done)} corners chamfered, DRC errors {v}, unconnected {u}")


if __name__ == "__main__":
    main()
