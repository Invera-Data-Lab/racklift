"""Make a single-sided PCB end to end and export it for the dashboard's PCB page.

What it is: the one command for a board in pcb/<board>/<board>.py (e.g. pcb/leg_board/leg_board.py):
  1. build    KiCad's Python (pcb/build_pcb.py build): footprints, nets, outline, mounting holes -> pads.json
  2. route    with Freerouting if its jar is there (pcb/freeroute.py: B.Cu only), KiCad imports it and fills GND,
              DRC lists what is left, pcb/route1layer.py --repair joins that with wire links and places the copper
              labels, KiCad adds them (build_pcb.py ses / finish). Without Freerouting (or --own-router):
              pcb/route1layer.py routes everything and build_pcb.py apply adds it.
  4. check    kicad-cli DRC -> drc.json
  5. export   to sim/build/pcb/<board>/: <board>.kicad_pcb, top.svg (component side), copper.svg (bottom copper),
              toner_B.Cu.pdf (1:1 black bottom copper for toner transfer: print it as is, it reads right after
              transfer), <board>.glb (3D with parts, for the dashboard), gerbers + drill (<board>_gerbers.zip),
              summary.json (size, counts, DRC, parts, connectors) read by sim/view_pcb.py.
How to use: pixi run pcb-leg   (= python pcb/make_pcb.py pcb/leg_board/leg_board.py [--tries N] [--gnd-first])
What it expects: KiCad 10 at /Applications/KiCad (or KICAD_APP=/path/to/KiCad.app).
"""
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))
APP = os.environ.get("KICAD_APP", "/Applications/KiCad/KiCad.app")
KPY = os.path.join(APP, "Contents/Frameworks/Python.framework/Versions/Current/bin/python3")
CLI = os.path.join(APP, "Contents/MacOS/kicad-cli")


def run(cmd, **kw):
    print("$", " ".join(cmd[:4]), "...", flush=True)
    r = subprocess.run(cmd, capture_output=True, text=True, **kw)
    if r.returncode not in (0, 5):                     # kicad-cli drc returns 5 when it finds violations
        sys.stdout.write(r.stdout[-3000:] + r.stderr[-3000:])
        raise SystemExit(f"failed: {' '.join(cmd[:3])}")
    return r


def add_art(mod, board_py, kpcb):
    """BRAND_ART = "<file>" next to the board data: KiCad S-expression drawings (logo, credits on the silkscreen) put
    into the board file, so a --regenerate never loses them"""
    name = getattr(mod, "BRAND_ART", None)
    if not name:
        return
    art = "".join(ln for ln in open(os.path.join(os.path.dirname(board_py), name)) if not ln.startswith(";;"))
    t = open(kpcb).read().rstrip()
    assert t.endswith(")"), "unexpected board file end"
    open(kpcb, "w").write(t[:-1] + art + "\n)\n")
    print(f"brand art: {art.count('(gr_')} items from {name}")


def set_rules(pro, mod):
    """the project's Default net class = the board data's CLEARANCE / SIGNAL_W, so KiCad's DRC checks the real rules"""
    if not os.path.isfile(pro):
        return
    d = json.load(open(pro))
    for c in d.get("net_settings", {}).get("classes", []):
        if c.get("name") == "Default":
            c["clearance"] = mod.CLEARANCE
            c["track_width"] = mod.SIGNAL_W
    rules = d.get("board", {}).get("design_settings", {}).get("rules", {})
    rules["min_clearance"] = min(rules.get("min_clearance", mod.CLEARANCE), mod.CLEARANCE)
    rules["min_track_width"] = min(rules.get("min_track_width", mod.SIGNAL_W), mod.SIGNAL_W)
    json.dump(d, open(pro, "w"), indent=2)


def main():
    board_py = os.path.abspath(sys.argv[1])
    extra = sys.argv[2:]
    spec = importlib.util.spec_from_file_location("board_data", board_py)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    out = os.path.join(ROOT, "sim", "build", "pcb", mod.NAME)
    work = os.path.join(out, "work")
    os.makedirs(work, exist_ok=True)
    pcb = os.path.join(work, mod.NAME + ".kicad_pcb")
    # the board you edit by hand in KiCad: pcb/<board>/kicad/<NAME>.kicad_pcb. Once it exists it is only exported (your
    # edits stay); --regenerate builds and routes a new one from the data file and overwrites it.
    kdir = os.path.join(os.path.dirname(board_py), "kicad")
    kpcb = os.path.join(kdir, mod.NAME + ".kicad_pcb")
    if os.path.isfile(kpcb) and "--regenerate" not in extra:
        print(f"exporting your KiCad board {kpcb} (pass --regenerate to rebuild it from {os.path.basename(board_py)})")
        export(mod, kpcb, out, work, routes=None)
        return

    run([KPY, os.path.join(HERE, "build_pcb.py"), "build", board_py, work])
    set_rules(os.path.join(work, mod.NAME + ".kicad_pro"), mod)
    sys.path.insert(0, HERE)
    from freeroute import find_jar
    drc = lambda name: run([CLI, "pcb", "drc", "--format", "json", "--severity-error", "--severity-warning", "-o", os.path.join(work, name), pcb])
    if getattr(mod, "ROUTE_PATHS", None):
        # hand-routed board: the data file gives every track (net, width, polyline) and every wire link
        segs = []
        for net, w, pts in mod.ROUTE_PATHS:
            for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
                segs.append([x1, y1, x2, y2, w, net])
        hops = [{"net": n, "x1": a[0], "y1": a[1], "x2": b[0], "y2": b[1]} for n, a, b in getattr(mod, "ROUTE_HOPS", [])]
        routes = {"segments": segs, "hops": hops, "airwires": [], "router": "hand-routed (ROUTE_PATHS in the data file)"}
        json.dump(routes, open(os.path.join(work, "routes.json"), "w"), indent=1)
        run([KPY, os.path.join(HERE, "build_pcb.py"), "apply", board_py, work])
    elif find_jar() and "--own-router" not in extra:
        layers = int(getattr(mod, "LAYERS", 1))
        r = run([sys.executable, os.path.join(HERE, "freeroute.py"), board_py, work])
        print(r.stdout.strip())
        run([KPY, os.path.join(HERE, "build_pcb.py"), "ses", board_py, work])
        if layers >= 2:
            # Dual-layer: F.Cu + B.Cu + vias handled natively by Freerouting (no top-side wire-link repair pass)
            if getattr(mod, "POWER_FINISH", None):
                # wide power copper + F.Cu GND pour + stitching vias (pcb/power_finish.py), each step checked by DRC
                r = subprocess.run([KPY, os.path.join(HERE, "power_finish.py"), board_py, pcb], capture_output=True, text=True)
                print("\n".join(ln for ln in r.stdout.splitlines() if ln.strip()))
            st = json.load(open(os.path.join(work, "state.json")))
            routes = {"segments": st["segments"], "hops": [], "airwires": [],
                      "router": "Freerouting (2-layer F.Cu + B.Cu + vias)"}
        else:
            # Freerouting on B.Cu only, KiCad imports it + fills GND, DRC lists what is left, our router joins that with
            # wire links and places the copper labels, KiCad adds them and refills
            drc("drc_pre.json")
            r = run([sys.executable, os.path.join(HERE, "route1layer.py"), work, "--repair"])
            print(r.stdout.strip().splitlines()[-1])
            run([KPY, os.path.join(HERE, "build_pcb.py"), "finish", board_py, work])
            routes = json.load(open(os.path.join(work, "repair.json")))
            routes["router"] = "Freerouting (B.Cu only) + wire links"
            routes["segments"] = json.load(open(os.path.join(work, "state.json")))["segments"] + routes["segments"]
    else:
        tries = extra[extra.index("--tries") + 1] if "--tries" in extra else "10"
        r = run([sys.executable, os.path.join(HERE, "route1layer.py"), work, "--tries", tries] + (["--gnd-first"] if "--gnd-first" in extra else []))
        print(r.stdout.strip().splitlines()[-1] if r.stdout.strip() else "")
        run([KPY, os.path.join(HERE, "build_pcb.py"), "apply", board_py, work])
        routes = json.load(open(os.path.join(work, "routes.json")))
        routes["router"] = "pcb/route1layer.py"
    drc("drc.json")
    os.makedirs(kdir, exist_ok=True)
    shutil.copy(pcb, kpcb)                                   # the editable copy
    run([KPY, os.path.join(HERE, "place_labels.py"), board_py, kpcb])   # copper labels beside their parts, small silkscreen
    add_art(mod, board_py, kpcb)
    pro = os.path.join(work, mod.NAME + ".kicad_pro")
    if os.path.isfile(pro):
        shutil.copy(pro, os.path.join(kdir, mod.NAME + ".kicad_pro"))
    json.dump(routes, open(os.path.join(kdir, "routing.json"), "w"), indent=1)
    export(mod, kpcb, out, work, routes)


def check_modules(mod, pads_json):
    """plug-in modules must not overlap each other and keep MODULE_GAP apart; returns a list of findings."""
    P = json.load(open(pads_json))["pads"]
    rects = []
    for m in getattr(mod, "MODULES", []):
        pts = [(p["x"], p["y"]) for p in P if p["ref"] in m["refs"]]
        if not pts:
            continue
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
        if m["kind"] == "bluepill":
            w, l = m.get("size", [22.9, 53.0])
            r = (cx - w / 2, cy - l / 2, cx + w / 2, cy + l / 2)
        elif m["kind"] in ("board", "esp32s3", "stepstick"):   # a plain board centred on its sockets (+ offset)
            w, l = m["size"]
            ox, oy = m.get("offset", [0, 0])
            r = (cx + ox - w / 2, cy + oy - l / 2, cx + ox + w / 2, cy + oy + l / 2)
        else:
            along, depth = m.get("size", [16, 14])
            inset = m.get("pin_inset", 1.3)
            dx, dy = {"+x": (1, 0), "-x": (-1, 0), "+y": (0, 1), "-y": (0, -1)}[m.get("body", "+y")]
            if dx:
                e = cx - dx * inset
                r = (min(e, e + dx * depth), cy - along / 2, max(e, e + dx * depth), cy + along / 2)
            else:
                e = cy - dy * inset
                r = (cx - along / 2, min(e, e + dy * depth), cx + along / 2, max(e, e + dy * depth))
        rects.append((m["label"], r))
    gap_min = getattr(mod, "MODULE_GAP", 2.0)
    found = []
    for i in range(len(rects)):
        for j in range(i + 1, len(rects)):
            (na, a), (nb, b) = rects[i], rects[j]
            gx = max(b[0] - a[2], a[0] - b[2])
            gy = max(b[1] - a[3], a[1] - b[3])
            gap = max(gx, gy)                                  # > 0: apart by that much; <= 0: they overlap
            found.append({"a": na, "b": nb, "gap": round(gap, 2), "ok": gap >= gap_min})
    return found


def export(mod, pcb, out, work, routes):
    """DRC + dashboard exports of a finished board file (generated, or edited by hand in KiCad)."""
    if getattr(mod, "MPN", None):                            # PCBA order files (BOM + pick-and-place)
        print(run([KPY, os.path.join(HERE, "export_assembly.py"), mod.__file__, pcb, out]).stdout.strip())
    board_py_dir = os.path.dirname(pcb)
    if routes is None:
        rj = os.path.join(board_py_dir, "routing.json")
        routes = json.load(open(rj)) if os.path.isfile(rj) else {"segments": [], "hops": [], "airwires": [], "router": "edited in KiCad"}
        routes["router"] = routes.get("router", "") + " (then edited in KiCad)"
    run([CLI, "pcb", "drc", "--format", "json", "--severity-error", "--severity-warning", "-o", os.path.join(work, "drc.json"), pcb])

    # exports
    shutil.copy(pcb, os.path.join(out, mod.NAME + ".kicad_pcb"))
    svg = lambda layers, name, *more: run([CLI, "pcb", "export", "svg", "--layers", layers, "--mode-single", "--page-size-mode", "2",
                                            "--exclude-drawing-sheet", *more, "-o", os.path.join(out, name), pcb])
    if getattr(mod, "LAYERS", 1) >= 2:
        svg("F.Cu,F.SilkS,Edge.Cuts", "top.svg")
        svg("B.Cu,B.SilkS,Edge.Cuts", "copper.svg", "--mirror")
    else:
        svg("F.SilkS,F.Cu,B.Cu,Edge.Cuts", "top.svg")
        svg("B.Cu,Edge.Cuts", "copper.svg", "--mirror")
    # Individual aligned layer SVGs (same Edge.Cuts bbox) for interactive transparent stacking in the PCB viewer
    svg("F.Cu,Edge.Cuts", "layer_f_cu.svg")
    svg("F.SilkS,Edge.Cuts", "layer_f_silks.svg")
    svg("B.Cu,Edge.Cuts", "layer_b_cu.svg")
    svg("B.SilkS,Edge.Cuts", "layer_b_silks.svg")
    run([CLI, "pcb", "export", "pdf", "--layers", "B.Cu,Edge.Cuts", "--mode-single", "--black-and-white", "--drill-shape-opt", "1",
         "--scale", "1", "-o", os.path.join(out, "toner_B.Cu.pdf"), pcb])
    run([CLI, "pcb", "export", "glb", "--force", "--include-tracks", "--include-pads", "--include-zones", "--include-silkscreen",
         "--include-soldermask", "-o", os.path.join(out, mod.NAME + ".glb"), pcb])
    gdir = os.path.join(work, "gerbers")
    shutil.rmtree(gdir, ignore_errors=True)
    os.makedirs(gdir)
    run([CLI, "pcb", "export", "gerbers", "--layers", "B.Cu,F.Cu,F.SilkS,B.SilkS,F.Paste,B.Mask,F.Mask,Edge.Cuts", "-o", gdir + "/", pcb])
    run([CLI, "pcb", "export", "drill", "-o", gdir + "/", pcb])
    with zipfile.ZipFile(os.path.join(out, mod.NAME + "_gerbers.zip"), "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(os.listdir(gdir)):
            z.write(os.path.join(gdir, f), f)

    drc = json.load(open(os.path.join(work, "drc.json")))
    edited = None
    if "edited" in routes.get("router", ""):
        # a hand-edited board: parts, pads, size and wire links come from the board itself, not from the data file
        rj = os.path.join(work, "board_read.json")
        run([KPY, os.path.join(HERE, "build_pcb.py"), "read", pcb, rj, str(getattr(mod, "LAYERS", 1))])
        edited = json.load(open(rj))
        json.dump({"pads": edited["pads"]}, open(os.path.join(work, "pads_edited.json"), "w"))
        routes["hops"] = edited["hops"]
        ox, oy = edited["origin"]                 # after hand edits: what is still open comes from DRC
        routes["airwires"] = [{"net": "", "from": u["items"][0]["description"], "to": u["items"][1]["description"], "open": True,
                               "x1": u["items"][0]["pos"]["x"] - ox, "y1": u["items"][0]["pos"]["y"] - oy,
                               "x2": u["items"][1]["pos"]["x"] - ox, "y2": u["items"][1]["pos"]["y"] - oy} for u in drc.get("unconnected_items", [])]
    count = {}
    for v in drc.get("violations", []):
        count[v["type"]] = count.get(v["type"], 0) + 1
    summary = {
        "name": mod.NAME, "title": mod.TITLE, "rev": mod.REV, "w": mod.BOARD_W, "h": mod.BOARD_H,
        "rules": {"signal_w": mod.SIGNAL_W, "net_w": mod.NET_W, "clearance": mod.CLEARANCE, "pad_d": mod.PAD_D},
        "doc": (mod.__doc__ or "").strip(),
        "parts": [{"ref": p[0], "value": p[2], "footprint": mod.LIB[p[1]].split(":")[1], "nets": {str(k): v for k, v in p[6].items()},
                   "x": p[3], "y": p[4], "rot": p[5],
                   "pads": [[q["x"], q["y"]] for q in json.load(open(os.path.join(work, "pads.json")))["pads"] if q["ref"] == p[0]]}
                  for p in mod.PARTS],
        "modules": getattr(mod, "MODULES", []),
        "hop_side": getattr(mod, "HOP_SIDE", "top"),                     # which side the wire links run on
        "pin_names": getattr(mod, "PIN_NAMES", {}),
        "goes_to": {r: {"to": t, "img": i} for r, (t, i) in getattr(mod, "GOES_TO", {}).items()},
        "module_check": check_modules(mod, os.path.join(work, "pads_edited.json" if edited else "pads.json")), "module_gap": getattr(mod, "MODULE_GAP", 2.0),
        "tracks": len(routes["segments"]), "hops": routes["hops"], "airwires": routes["airwires"], "router": routes["router"],
        "labels": len(routes.get("labels", [])),
        "drc": {"violations": count, "unconnected": len(drc.get("unconnected_items", [])),
                "errors": sum(1 for v in drc.get("violations", []) if v.get("severity") == "error")},
        "files": {"glb": mod.NAME + ".glb", "top": "top.svg", "copper": "copper.svg", "toner": "toner_B.Cu.pdf",
                  "kicad": mod.NAME + ".kicad_pcb", "gerbers": mod.NAME + "_gerbers.zip"},
    }
    if edited:
        summary.update(w=edited["w"], h=edited["h"], origin=edited["origin"], parts=edited["parts"], tracks=edited.get("tracks", summary["tracks"]))
    json.dump(summary, open(os.path.join(out, "summary.json"), "w"), indent=1)
    print(f"{mod.NAME}: {summary['tracks']} tracks, {len(summary['hops'])} wire links, {len(summary['airwires'])} air wires, "
          f"DRC {summary['drc']['errors']} errors, {summary['drc']['unconnected']} unconnected -> {out}")


if __name__ == "__main__":
    main()
