"""Power finishing pass for a routed 2-layer board: wide power copper, a solid ground, checked by KiCad's DRC.

What it is: step 3 of pcb/make_pcb.py for boards with LAYERS >= 2 that give POWER_FINISH (run with KiCad's Python):
    KPY power_finish.py <board.py> <board.kicad_pcb>
Why: Freerouting may neck any track down to its neck width near pads (0.25 mm on 2-layer boards, so 0.5 mm QFN pins
can be reached), so power nets come out with long 0.25 mm runs that cannot carry amps. This pass fixes that:
  1. re-route each POWER_FINISH net (net: (width, min neck) in mm): its tracks narrower than the width (and every via of
     the net) are removed, every other track is frozen, Freerouting routes only that net, the result is imported;
  2. delete track clusters of those nets left touching no pad and no pour (orphans of the old route);
  3. widen every power track (NET_W, POWER_FINISH widths) as far as DRC allows, one step at a time;
  4. add a GND pour on F.Cu (VBAT-style POWER_POURS keep priority), up to 4 GND vias within 3 mm of each POWER_GND_PADS
     pad and GND stitching vias on a 3.5 mm grid wherever both layers' GND fill surrounds them; SOLID_GND_REFS pads join
     the pours solid (no thermal spokes); then DRC once more.
It expects KiCad to have the board closed. Prints a summary; exits 1 if the final DRC has errors or unconnected items.
"""
import importlib.util
import json
import math
import os
import re
import subprocess
import sys

import pcbnew

HERE = os.path.dirname(os.path.abspath(__file__))
CLI = "/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli"
MM, mm = pcbnew.FromMM, pcbnew.ToMM
STEPS = [1.6, 1.4, 1.2, 1.0, 0.9, 0.8, 0.7, 0.65, 0.6, 0.5, 0.45, 0.4, 0.35, 0.3]


def load_mod(path):
    spec = importlib.util.spec_from_file_location("board_data", path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def drc(path, refill=True):
    out = path + ".drc.json"
    cmd = [CLI, "pcb", "drc", "--format", "json", "--severity-error", "-o", out, path]
    if refill:
        cmd.insert(-1, "--refill-zones")
    subprocess.run(cmd, capture_output=True)
    return json.load(open(out))


def find_jar():
    sys.path.insert(0, HERE)
    from freeroute import find_jar as fj
    return fj()


def reroute(path, net, width, neck, jar, mod, keep=False):
    """rip up and re-route one net wide (keep=True: rip up nothing, only route its missing connections); every other
    track stays where it is"""
    b = pcbnew.LoadBoard(path)
    gone = [] if keep else [t for t in b.GetTracks() if t.GetNetname() == net and (
        t.Type() == pcbnew.PCB_VIA_T or (mm(t.GetWidth()) < width - 1e-6 and mm(t.GetLength()) >= 1.5))]
    for t in gone:
        b.Delete(t)
    work = os.path.dirname(os.path.abspath(path))
    dsn, ses = os.path.join(work, "power_net.dsn"), os.path.join(work, "power_net.ses")
    pcbnew.ExportSpecctraDSN(b, dsn)
    t = open(dsn).read().replace("(type route)", "(type protect)")
    um = lambda v: str(int(round(v * 1000)))
    # keep the new track EDGE_CLEARANCE from the edge: Freerouting only keeps track centres inside the boundary
    i = mod.EDGE_CLEARANCE + width / 2 + 0.05
    W, H = mod.BOARD_W, mod.BOARD_H
    rect = f"{um(W - i)} -{um(H - i)}  {um(i)} -{um(H - i)}  {um(i)} -{um(i)}  {um(W - i)} -{um(i)}  {um(W - i)} -{um(H - i)}"
    t = re.sub(r"\(boundary\n\s+\(path pcb 0 [^)]*\)", f"(boundary\n      (path pcb 0  {rect})", t, count=1)
    m = re.search(r"\(class kicad_default (.*?)\n\s+\(circuit", t, re.S)
    nets = [n.strip('"') for n in m.group(1).split()]
    start = t.index("(class kicad_default")
    end = t.rindex(")", start, t.index("(wiring"))
    others = " ".join('"' + n + '"' for n in nets if n != net)
    cls = (f"    (class rest {others}\n      (circuit\n      )\n      (rule\n        (width 150)\n        (clearance 150)\n      )\n    )\n"
           f"    (class power \"{net}\"\n      (circuit\n        (use_via \"Via[0-1]_600:300_um\")\n      )\n"
           f"      (rule\n        (width {um(width)})\n        (clearance 160)\n      )\n    )\n")
    open(dsn, "w").write(t[:start] + cls.lstrip() + "  " + t[end:])
    if os.path.exists(ses):
        os.remove(ses)
    r = subprocess.run(["java", "-Djava.awt.headless=true", "-jar", jar, "-de", dsn, "-do", ses, "-mp", "40", "-mt", "0",
                        f"--router.neck_width_um={um(neck)}", "--gui.enabled=false"],
                       capture_output=True, text=True, timeout=1800)
    if not os.path.exists(ses):
        print(f"  {net}: Freerouting wrote no session, net left as it was")
        return False
    pcbnew.ImportSpecctraSES(b, ses)
    b.Save(path)
    unrouted = [ln for ln in (r.stdout + r.stderr).splitlines() if "unrouted" in ln.lower()]
    print(f"  {net}: removed {len(gone)} items, re-routed at {width} mm (neck {neck})" + (f"; {unrouted[-1].strip()[-60:]}" if unrouted else ""))
    return True


def prune(path, nets):
    """delete clusters of these nets' tracks/vias that touch no pad and no pour of their net"""
    b = pcbnew.LoadBoard(path)
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    removed = 0
    for net in nets:
        items = [t for t in b.GetTracks() if t.GetNetname() == net]
        pads = [p for f in b.GetFootprints() for p in f.Pads() if p.GetNetname() == net]
        fills = [(z.GetFilledPolysList(L), L) for z in b.Zones() if z.GetNetname() == net and not z.GetIsRuleArea()
                 for L in z.GetLayerSet().Seq()]
        ends = lambda t: [t.GetPosition()] if t.Type() == pcbnew.PCB_VIA_T else [t.GetStart(), t.GetEnd()]
        par = list(range(len(items)))

        def find(i):
            while par[i] != i:
                par[i] = par[par[i]]
                i = par[i]
            return i
        for i, a in enumerate(items):
            for j in range(i + 1, len(items)):
                c = items[j]
                same = a.Type() == pcbnew.PCB_VIA_T or c.Type() == pcbnew.PCB_VIA_T or a.GetLayer() == c.GetLayer()
                if same and (any(c.HitTest(p, 1000) for p in ends(a)) or any(a.HitTest(p, 1000) for p in ends(c))):
                    par[find(i)] = find(j)
        anchored = set()
        for i, a in enumerate(items):
            for p in ends(a):
                if any(pd.HitTest(p) for pd in pads) or any(
                        fp.Contains(p) for fp, L in fills if a.Type() == pcbnew.PCB_VIA_T or a.GetLayer() == L):
                    anchored.add(find(i))
        for i, a in enumerate(items):
            if find(i) not in anchored:
                b.Delete(a)
                removed += 1
    b.Save(path)
    return removed


def widen(path, targets):
    """every track of a target net thinner than its target gets the widest step DRC accepts"""
    key = lambda t: (t.GetLayerName(), t.GetStart().x, t.GetStart().y, t.GetEnd().x, t.GetEnd().y)
    b = pcbnew.LoadBoard(path)
    orig, todo = {}, {}
    for t in b.GetTracks():
        if t.Type() == pcbnew.PCB_TRACE_T and t.GetNetname() in targets and mm(t.GetWidth()) < targets[t.GetNetname()] - 1e-6:
            w = mm(t.GetWidth())
            orig[key(t)] = w
            todo[key(t)] = [s for s in STEPS if w < s <= targets[t.GetNetname()]]
    for _ in range(40):
        b = pcbnew.LoadBoard(path)
        for t in b.GetTracks():
            k = key(t) if t.Type() == pcbnew.PCB_TRACE_T else None
            if k in todo:
                t.SetWidth(MM(todo[k][0] if todo[k] else orig[k]))
        b.Save(path)
        d = drc(path)
        b = pcbnew.LoadBoard(path)
        bad = set()
        for t in b.GetTracks():
            k = key(t) if t.Type() == pcbnew.PCB_TRACE_T else None
            if k not in todo or not todo[k]:
                continue
            for v in d["violations"]:
                for it in v["items"]:
                    if "Track" in it["description"] and f"[{t.GetNetname()}]" in it["description"] and \
                            t.HitTest(pcbnew.VECTOR2I(MM(it["pos"]["x"]), MM(it["pos"]["y"])), MM(0.05)):
                        bad.add(k)
        if not bad:
            break
        for k in bad:
            todo[k] = todo[k][1:]
    return sum(1 for k, ws in todo.items() if ws), len(todo)


def ground(path, mod):
    """F.Cu GND pour, power-pad GND vias, stitching vias, solid GND pads"""
    b = pcbnew.LoadBoard(path)
    gnd = b.FindNet("GND")
    for z in b.Zones():
        if not z.GetIsRuleArea() and z.GetNetname() != "GND":
            z.SetAssignedPriority(max(1, z.GetAssignedPriority()))
    if not any(z.GetNetname() == "GND" and z.GetLayer() == pcbnew.F_Cu for z in b.Zones()):
        z = pcbnew.ZONE(b)
        z.SetLayer(pcbnew.F_Cu)
        z.SetNet(gnd)
        z.SetAssignedPriority(0)
        z.SetLocalClearance(MM(0.2))
        z.SetMinThickness(MM(0.25))
        z.SetPadConnection(pcbnew.ZONE_CONNECTION_THT_THERMAL)
        z.SetThermalReliefGap(MM(0.3))
        z.SetThermalReliefSpokeWidth(MM(0.5))
        z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
        ol = z.Outline()
        ol.NewOutline()
        e = mod.EDGE_CLEARANCE
        for x, y in [(e, e), (mod.BOARD_W - e, e), (mod.BOARD_W - e, mod.BOARD_H - e), (e, mod.BOARD_H - e)]:
            ol.Append(MM(x), MM(y))
        b.Add(z)
    for f in b.GetFootprints():
        if f.GetReference() in getattr(mod, "SOLID_GND_REFS", []):
            for p in f.Pads():
                if p.GetNetname() == "GND":
                    p.SetLocalZoneConnection(pcbnew.ZONE_CONNECTION_FULL)
    filler = pcbnew.ZONE_FILLER(b)
    filler.Fill(b.Zones())
    fills = [(L, z.GetFilledPolysList(L)) for z in b.Zones() if z.GetNetname() == "GND" and not z.GetIsRuleArea()
             for L in z.GetLayerSet().Seq()]
    holes = [t.GetPosition() for t in b.GetTracks() if t.Type() == pcbnew.PCB_VIA_T]
    holes += [p.GetPosition() for f in b.GetFootprints() for p in f.Pads() if p.GetDrillSize().x > 0]
    margin = 0.38                                             # via copper (r 0.3) stays inside both GND fills

    def ok(x, y):
        if any(math.hypot(mm(h.x) - x, mm(h.y) - y) < 0.9 for h in holes):
            return False
        for want in (pcbnew.F_Cu, pcbnew.B_Cu):
            polys = [ps for L, ps in fills if L == want]
            pts = [(x, y)] + [(x + margin * math.cos(a * math.pi / 6), y + margin * math.sin(a * math.pi / 6)) for a in range(12)]
            if not all(any(ps.Contains(pcbnew.VECTOR2I(MM(px), MM(py))) for ps in polys) for px, py in pts):
                return False
        return True

    def via(x, y):
        v = pcbnew.PCB_VIA(b)
        v.SetPosition(pcbnew.VECTOR2I(MM(x), MM(y)))
        v.SetWidth(MM(0.6))
        v.SetDrill(MM(0.3))
        v.SetNet(gnd)
        v.SetViaType(pcbnew.VIATYPE_THROUGH)
        v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
        b.Add(v)
        holes.append(v.GetPosition())

    pads = {f.GetReference() + "." + p.GetNumber(): p for f in b.GetFootprints() for p in f.Pads()}
    n_pad = 0
    for name in getattr(mod, "POWER_GND_PADS", []):
        p = pads.get(name)
        if p is None or p.GetNetname() != "GND":
            continue
        cx, cy = mm(p.GetPosition().x), mm(p.GetPosition().y)
        cands = sorted({(round(cx + i * 0.4, 2), round(cy + j * 0.4, 2)) for i in range(-8, 9) for j in range(-8, 9)
                        if 0.6 <= math.hypot(i * 0.4, j * 0.4) <= 3.2}, key=lambda q: math.hypot(q[0] - cx, q[1] - cy))
        n = 0
        for x, y in cands:
            if n >= 4:
                break
            if ok(x, y):
                via(x, y)
                n += 1
        n_pad += n
    n_grid = 0
    y = 2.0
    while y < mod.BOARD_H - 2:
        x = 2.0
        while x < mod.BOARD_W - 2:
            if ok(x, y):
                via(x, y)
                n_grid += 1
            x += 3.5
        y += 3.5
    filler.Fill(b.Zones())
    b.Save(path)
    return n_pad, n_grid


def main():
    mod, path = load_mod(sys.argv[1]), sys.argv[2]
    finish = getattr(mod, "POWER_FINISH", {})
    jar = find_jar()
    print("power finish: re-routing power nets wide")
    for net, (width, neck) in finish.items():
        b = pcbnew.LoadBoard(path)
        thin = [t for t in b.GetTracks() if t.Type() == pcbnew.PCB_TRACE_T and t.GetNetname() == net
                and mm(t.GetWidth()) < 0.75 * width and mm(t.GetLength()) >= 2.5]
        if thin and jar:
            reroute(path, net, width, neck, jar, mod)
            prune(path, [net])
            for w2, n2 in ((0.8, 0.6), (0.6, 0.4), (0.4, 0.25)):    # still open: route only the gaps, narrower
                if not any(f"[{net}]" in it["description"] for u in drc(path)["unconnected_items"] for it in u["items"]):
                    break
                reroute(path, net, w2, n2, jar, mod, keep=True)
                prune(path, [net])
    print(f"  pruned {prune(path, list(finish))} orphan track/via pieces")
    targets = dict(mod.NET_W)
    targets.update({n: w for n, (w, _) in finish.items()})
    kept, tried = widen(path, targets)
    print(f"  widened {kept} of {tried} thin power-track segments")
    n_pad, n_grid = ground(path, mod)
    print(f"  F.Cu GND pour, {n_pad} power-pad GND vias, {n_grid} stitching vias")
    d = drc(path)
    print(f"power finish DRC: {len(d['violations'])} errors, {len(d['unconnected_items'])} unconnected")
    sys.exit(1 if d["violations"] or d["unconnected_items"] else 0)


if __name__ == "__main__":
    main()
