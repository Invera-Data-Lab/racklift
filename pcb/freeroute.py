"""Route a single-sided board with Freerouting: tune KiCad's DSN export, run the router, leave a .ses for KiCad.

What it is: step 2 of pcb/make_pcb.py when Freerouting is available (FREEROUTING_JAR or pcb/tools/freerouting*.jar).
  1. tune the DSN that pcb/build_pcb.py exported: the board's own rules (track width per net, clearance) instead of
     KiCad's defaults, and the top copper made a "power" layer, so Freerouting puts every track on B.Cu (single-sided)
  2. run Freerouting headless (-de in.dsn -do out.ses), never necking a track below the board's signal width
build_pcb.py `ses` then imports the .ses into the KiCad board.
How to use: python freeroute.py <board.py> <work_dir> [--passes N]
"""
import importlib.util
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def find_jar():
    j = os.environ.get("FREEROUTING_JAR")
    if j and os.path.isfile(j):
        return j
    tools = os.path.join(HERE, "tools")
    if os.path.isdir(tools):
        for f in sorted(os.listdir(tools), reverse=True):
            if f.startswith("freerouting") and f.endswith(".jar"):
                return os.path.join(tools, f)
    return None


def tune_dsn(src, dst, mod, boundary=None):
    t = open(src).read()
    layers = int(getattr(mod, "LAYERS", 1))
    if layers < 2:
        # single-sided: the router only sees B.Cu (the top layer and every top-side pad shape are taken out)
        t = re.sub(r"\(layer F\.Cu\n\s+\(type signal\)\n\s+\(property\n\s+\(index 0\)\n\s+\)\n\s+\)\n\s+", "", t, count=1)
        t = t.replace("(index 1)", "(index 0)", 1)
        # a top-only SMD padstack ([T]) belongs to a part flipped onto the copper side (placed "back"): Freerouting mirrors
        # it to the other side, which on a 1-layer board is B.Cu again; so keep its shape, on B.Cu, instead of deleting it
        t = re.sub(r"\(padstack ([^\n]*\[T\][^\n]*)\n(.*?)\(attach off\)",
                   lambda m: "(padstack " + m.group(1) + "\n" + m.group(2).replace("F.Cu", "B.Cu") + "(attach off)", t, flags=re.S)
        t = re.sub(r"\n\s+\(keepout \"\" \(circle F\.Cu [^)]*\)\)", "", t)   # mounting-hole keepouts on the removed layer
        t = re.sub(r"\n\s+\(shape \([a-z]+ F\.Cu [^\n]*\)", "", t)
        t = re.sub(r'\(via "Via\[0-1\]_600:300_um"\)', "", t)
    um = lambda mm: str(int(round(mm * 1000)))
    clear = um(mod.CLEARANCE)
    # Freerouting keeps track centres inside the outline: shrink it so every track stays EDGE_CLEARANCE from the edge
    i = mod.EDGE_CLEARANCE + max([mod.SIGNAL_W] + list(mod.NET_W.values())) / 2 + 0.05   # it keeps only track centres inside
    W, H = mod.BOARD_W, mod.BOARD_H
    rect = f"{um(W - i)} -{um(H - i)}  {um(i)} -{um(H - i)}  {um(i)} -{um(i)}  {um(W - i)} -{um(i)}  {um(W - i)} -{um(H - i)}"
    if boundary:                                             # an odd-shaped board: its outline, already moved inward
        rect = "  ".join(f"{um(x)} -{um(y)}" for x, y in list(boundary) + [boundary[0]])
    t = re.sub(r"\(boundary\n\s+\(path pcb 0 [^)]*\)", f"(boundary\n      (path pcb 0  {rect})", t, count=1)
    t = re.sub(r"\(rule\n\s+\(width \d+\)\n\s+\(clearance \d+\)", f"(rule\n      (width {um(mod.SIGNAL_W)})\n      (clearance {clear})", t, count=1)
    # one class per track width
    m = re.search(r"\(class kicad_default (.*?)\n\s+\(circuit", t, re.S)
    nets = m.group(1).split()
    by_w = {}
    for raw_n in nets:
        n = raw_n.strip('"')
        by_w.setdefault(mod.NET_W.get(n, mod.SIGNAL_W), []).append(n)
    start = t.index("(class kicad_default")
    end = t.index("(wiring")
    end = t.rindex(")", start, end)                         # closes (network
    classes = ""
    for i, (w, ns) in enumerate(sorted(by_w.items())):
        classes += (f"    (class w{i} {' '.join(chr(34) + n + chr(34) for n in ns)}\n      (circuit\n      )\n"
                    f"      (rule\n        (width {um(w)})\n        (clearance {clear})\n      )\n    )\n")
    t = t[:start] + classes.lstrip() + "  " + t[end:]
    open(dst, "w").write(t)


def main():
    board_py, work = sys.argv[1], sys.argv[2]
    passes = sys.argv[sys.argv.index("--passes") + 1] if "--passes" in sys.argv else "12"
    threads = sys.argv[sys.argv.index("--mt") + 1] if "--mt" in sys.argv else "0"
    spec = importlib.util.spec_from_file_location("board_data", board_py)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    jar = find_jar()
    if not jar:
        raise SystemExit("Freerouting not found: set FREEROUTING_JAR or put freerouting-*.jar in pcb/tools/")
    src = os.path.join(work, mod.NAME + ".dsn")
    layers = int(getattr(mod, "LAYERS", 1))
    dsn = os.path.join(work, f"{mod.NAME}_{layers}layer.dsn")
    ses = os.path.join(work, mod.NAME + ".ses")
    pj = os.path.join(work, "pads.json")
    tune_dsn(src, dsn, mod, json.load(open(pj)).get("boundary") if os.path.isfile(pj) else None)
    if os.path.exists(ses):
        os.remove(ses)
    # Keep neck width >= 0.25 mm on 2-layer boards (fits 0.5 mm QFN & SOT-23-5/6 pads while blocking 0.15 mm power runs)
    neck = str(int(round((0.25 if layers >= 2 else mod.SIGNAL_W) * 1000)))
    r = subprocess.run(["java", "-Djava.awt.headless=true", "-jar", jar, "-de", dsn, "-do", ses,
                        "-mp", passes, "-mt", threads, f"--router.neck_width_um={neck}",
                        "--gui.enabled=false"], capture_output=True, text=True, timeout=1800)
    log = r.stdout + r.stderr
    open(os.path.join(work, "freerouting.log"), "w").write(log)
    if not os.path.exists(ses):
        sys.stdout.write(log[-3000:])
        raise SystemExit("Freerouting wrote no .ses")
    lines = [ln for ln in log.splitlines() if "unrouted" in ln.lower() or "completed" in ln.lower()]
    print("\n".join(lines[-4:]))
    print(f"routed -> {ses}")


if __name__ == "__main__":
    main()
