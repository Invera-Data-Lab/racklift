"""Board heat over time, per load scenario, for the dashboard's PCB heat map (body board).

What it is: run with the pixi Python (numpy, scipy, PIL) from the repo root:
    pixi run python pcb/thermal_map.py <board.kicad_pcb> <gerbers.zip> <out thermal.json>
It needs KiCad's Python for the pad list (pcb/body_board_O4/pads_json.py) and draws the copper from the exported Gerbers with
pcb/body_board_O4/gerber_test.py (both layers, plated holes), then solves heat on a 0.5 mm grid of the whole board:
  - copper (35 um, by how much of each cell is copper) and FR4 conduct sideways on each layer, FR4 + vias join the layers;
  - both faces lose heat to 25 C air (h = 10 W/m2K, still air, no fan); copper + FR4 + each part's own heat capacity store it;
  - the powered parts lose the scenario's power (same loss model and junction-to-board resistances as copper_test.py
    `heat`, which this file extends with time, every part's heat capacity and its temperature limit).
It steps time (implicit Euler) from a cold board to 30 min and adds the steady state, and writes per scenario the top-layer
temperature at each time (0.5 mm grid, uint8 over 20-220 C) and every part's temperature: a powered part's junction is the
copper under its heat pad plus power x its junction-to-board resistance; an unpowered part takes the hottest copper under it.
Part limits are typical datasheet ratings (LIMITS below); check the datasheet before trusting a margin. Estimates only.
"""
import base64, json, math, os, subprocess, sys, tempfile, zipfile, zlib
import numpy as np
import scipy.sparse as sp
from scipy.sparse.linalg import splu

HERE = os.path.dirname(os.path.abspath(__file__))
KPY = "/Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/Current/bin/python3"
K = 20                      # 40 px/mm Gerber raster -> 0.5 mm cells
TMIN, TMAX = 20.0, 220.0    # colour / uint8 scale
TIMES = [0, 2, 5, 10, 20, 30, 45, 60, 90, 120, 180, 240, 300, 420, 600, 900, 1200, 1800]
H_AIR = 10.0                # W/m2K per face

# Scenarios: (6 V load A, each DRV8871 motor A, TMC2209 coil A, 5 V load A) - copper_test.py `heat`, plus stepper 1.7 A
SCEN = [("normal", "Normal: 6 V 1 A, motors 0.6 A, stepper 1.0 A", (1, .6, 1.0, .3)),
        ("heavy", "One servo jammed: 6 V 3 A, motors 1.0 A, stepper 1.2 A", (3, 1.0, 1.2, .4)),
        ("6v4a", "6 V 4 A continuous", (4, 1.0, 1.2, .4)),
        ("stepper17", "Stepper set to 1.7 A (don't): 6 V 1 A, motors 0.6 A", (1, .6, 1.7, .3)),
        ("jam2", "Both servos jammed: 6 V 6 A, motors stalled 1.4 A", (6, 1.4, 1.2, .4))]


def losses(i6, im, ist, i5):
    """(watts, junction-to-board K/W) per powered part - copied from pcb/body_board_O4/copper_test.py"""
    D = .42
    return {'U_6V': (i6**2*.08*1.3*D+.5*14.8*i6*60e-9*180e3+.05, 2.5), 'D2': (.5*i6*(1-D), 15), 'L2': (i6**2*.03, 10),
            'U_M1': (im**2*.565*1.4+.05, 4), 'U_M2': (im**2*.565*1.4+.05, 4), 'U_TMC': (ist**2*2*.34*1.3+.15, 5),
            'U_LDO': (1.4*i5*.6, 60), 'U_5V': (.15, 30), 'D_5V': (.35*i5, 20), 'Q_REV': ((i6*.47+2*im+.7)**2*.017, 15),
            'L1': (i5**2*.04+.02, 10), 'U_ESP': (.25, 8)}


PAD = {'U_6V': ('U_6V.3', 5), 'D2': ('D2.1', 1.5), 'L2': ('L2.1', 3), 'U_M1': ('U_M1.9', 1.2), 'U_M2': ('U_M2.9', 1.2),
       'U_TMC': ('U_TMC.29', 1.4), 'U_LDO': ('U_LDO.2', .5), 'U_5V': ('U_5V.1', .4), 'D_5V': ('D_5V.1', 1.5),
       'Q_REV': ('Q_REV.6', 1), 'L1': ('L1.1', 3), 'U_ESP': ('U_ESP.39', 2)}

# Cooling options (the heat map's "cooling" list). Heatsinks: standard finned aluminium squares under the board's bottom,
# on a 1 mm insulating silicone pad (3 W/mK), each >= 3 mm from every connector pin (largest that fits, found from the board).
SINKS = [  # (label, size mm, fin height mm, centre x, centre y, heat capacity J/K)
    ("TMC2209", 25, 10, 63.0, 24.0, 7.0), ("DRV8871 H1", 25, 10, 22.5, 36.5, 7.0),
    ("DRV8871 H2", 25, 10, 22.5, 70.5, 7.0), ("XL4015 + D2 + L2", 40, 11, 71.6, 65.3, 18.0)]
FAN = {"label": "5015 blower fan (50 x 50 x 15 mm), outlet blowing along +x under the board", "x0": -54.0, "x1": -3.0,
       "y0": 22.0, "y1": 73.0, "thick": 15.0}
# (id, label, top h W/m2K, bottom h, sink-to-air K/W by size or None, fan shown)
COOLING = [("none", "No heatsinks, still air", 10, 10, None, False),
           ("sinks", "4 heatsinks under the board, no fan", 10, 5, {25: 25.0, 40: 12.0}, False),
           ("sinks_fan", "4 heatsinks + blower fan through the cavity", 25, 15, {25: 9.0, 40: 4.0}, True)]
# future REV P temperature sensors (NTC): where they read the chips best (bottom side under the thermal vias, on the big sink)
SENSORS = [("NTC under TMC2209 thermal vias", "B", 63.0, 19.5), ("NTC under DRV8871 H1", "B", 17.5, 39.5),
           ("NTC under DRV8871 H2", "B", 17.5, 65.0), ("NTC on the 40 mm heatsink (XL4015 / D2)", "sink", 71.6, 65.3),
           ("NTC beside D2 on the top copper", "T", 79.0, 70.5)]

# typical datasheet limits (C): ref or prefix -> (limit, what it is)
LIMITS = [("U_TMC", 143, "TMC2209 thermal shutdown (warning at 120 C)"), ("U_M", 150, "DRV8871 max junction (shutdown 175 C)"),
          ("U_6V", 125, "XL4015 max junction"), ("U_5V", 150, "TPS54302 max junction"), ("U_LDO", 125, "AP2112K max junction"),
          ("U_ESP", 85, "ESP32-WROOM-32E max operating"), ("U_USB", 85, "CH340C max operating"), ("U_HX", 85, "HX711 max operating"),
          ("U_PCA", 85, "PCA9685 max operating"), ("U_MCP", 125, "MCP23017-E max operating"), ("U_ESD", 125, "USBLC6 max"),
          ("Q_REV", 150, "AO4407A max junction"), ("Q", 150, "MMBT3904 max junction"), ("D_TVS", 150, "SMBJ18A max"),
          ("D_ZREV", 150, "BZT52 max junction"), ("D_E", 125, "BAT54S max junction"), ("D_PWR", 85, "LED max operating"),
          ("D_STAT", 85, "LED max operating"), ("D", 125, "SS54 max junction"), ("L", 105, "CDRH127 inductor max (incl. self-heating)"),
          ("J_USB", 80, "USB-C socket max"), ("J", 85, "JST-XH / terminal max"), ("SW", 70, "B3U button max"), ("BZ", 70, "buzzer max"),
          ("R", 155, "0805 / 1206 resistor max")]
ELEC_CAP, X5R_CAP = 105, 85      # 220 uF electrolytic, X5R MLCC (10/22/4.7 uF); other MLCC (X7R / C0G) 125


def limit(ref, value, footprint):
    if ref.startswith("C"):
        if "CP_Elec" in (footprint or "") or "220uF" in value:
            return ELEC_CAP, "220 uF electrolytic, 105 C rated"
        if any(v in value for v in ("10uF", "22uF", "4.7uF")):
            return X5R_CAP, "X5R ceramic max"
        return 125, "X7R / C0G ceramic max"
    for pre, lim, what in LIMITS:
        if ref.startswith(pre):
            return lim, what
    return 125, "assumed"


def heat_cap(ref, value, w, h):
    """J/K of a part, from its pad-area size: big power parts and modules weigh more"""
    big = {'U_ESP': 3.0, 'L1': 4.0, 'L2': 4.0, 'U_6V': 1.3, 'C_VBAT': .8, 'C_6OUT1': .8, 'C_MOT': .8, 'C1': .8, 'J8': 1.5, 'J9': 1.5,
           'J1': 1.0, 'BZ1': .8, 'J_USB': .4}
    return big.get(ref, max(.005, 0.25 * w * h / 100))


def build(board, gzip, summary_json):
    """The board's heat network: conductance L, heat capacity Cn, part cells, limits, and a source-cell finder"""
    tmp = tempfile.mkdtemp()
    gdir = os.path.join(tmp, "g"); os.makedirs(gdir)
    zipfile.ZipFile(gzip).extractall(gdir)
    pj, npz = os.path.join(tmp, "pads.json"), os.path.join(tmp, "cu.npz")
    subprocess.run([KPY, os.path.join(HERE, "body_board_O4", "pads_json.py"), board, pj], check=True, capture_output=True)
    subprocess.run([sys.executable, os.path.join(HERE, "body_board_O4", "gerber_test.py"), gdir, pj, npz], check=True, capture_output=True)
    z = np.load(npz); pads_l = json.load(open(pj)); pads = {}
    for p in pads_l:
        pads.setdefault(p['n'], []).append(p)
    coarse = lambda m: m[:m.shape[0]//K*K, :m.shape[1]//K*K].reshape(m.shape[0]//K, K, m.shape[1]//K, K).mean((1, 3), dtype=np.float32)
    F, B = coarse(z['Fc']), coarse(z['Bc']); h, w = F.shape; n = h*w; N = 2*n; cell = K/40*1e-3
    kc, kf = 390*35e-6, .3*.8e-3
    sheet = lambda x: kc*np.clip(x, 0, 1)**1.5 + kf
    c = np.concatenate([F.ravel(), B.ravel()]).astype(float); ix = np.arange(n).reshape(h, w); I, J, G = [], [], []
    for o in (0, n):
        for a, b in ((ix[:, :-1], ix[:, 1:]), (ix[:-1], ix[1:])):
            a = a.ravel()+o; b = b.ravel()+o; g = 2*sheet(c[a])*sheet(c[b])/(sheet(c[a])+sheet(c[b])); I.append(a); J.append(b); G.append(g)
    I.append(np.arange(n)); J.append(np.arange(n)+n); G.append(np.full(n, .3/1.5e-3*cell**2))        # FR4 through the board
    for x, y, d in z['vias']:
        i = ix[min(h-1, int(y*40/K)), min(w-1, int(x*40/K))]; I.append([i]); J.append([i+n]); G.append([.0049 if d < .35 else .02])
    I, J, G = map(np.concatenate, (I, J, G))
    L = sp.csr_matrix((np.r_[G, G, -G, -G], (np.r_[I, J, I, J], np.r_[I, J, J, I])), shape=(N, N)) + sp.diags(np.full(N, H_AIR*cell**2))
    Cn = np.full(N, 1.85e6*.8e-3*cell**2) + 3.45e6*35e-6*c*cell**2                                    # FR4 half + copper
    # parts: footprint box from pads, heat capacity spread over the top cells under it, limits
    summ = json.load(open(summary_json))
    meta = {p['ref']: p for p in summ.get('parts', []) if isinstance(p, dict)}
    refs = sorted({p['n'].split('.')[0] for p in pads_l if p['num'] and not p['npth']})
    box, cells, partinfo = {}, {}, {}
    for r in refs:
        ps = [p for p in pads_l if p['n'].split('.')[0] == r and p['num']]
        x0, x1 = min(p['x'] for p in ps)-.6, max(p['x'] for p in ps)+.6; y0, y1 = min(p['y'] for p in ps)-.6, max(p['y'] for p in ps)+.6
        q = ix[max(0, int(y0*2)):min(h, int(y1*2)+1), max(0, int(x0*2)):min(w, int(x1*2)+1)].ravel()
        cells[r] = q; m = meta.get(r, {})
        Cn[q] += heat_cap(r, m.get('value', ''), x1-x0, y1-y0)/max(1, len(q))
        lim, what = limit(r, m.get('value', ''), m.get('footprint', ''))
        partinfo[r] = {"value": m.get('value', ''), "limit": lim, "limit_src": what, "x": round((x0+x1)/2, 2), "y": round((y0+y1)/2, 2)}
    yy, xx = np.ogrid[:h, :w]
    def source(r):
        nm, rad = PAD[r]; p = max(pads[nm], key=lambda q: q['x']) if r == 'U_6V' else pads[nm][0]
        m = ((xx+.5)*K/40-p['x'])**2 + ((yy+.5)*K/40-p['y'])**2 < rad**2; q = np.flatnonzero(m.ravel()); q2 = q[F.ravel()[q] > .3]
        return q2 if len(q2) else q
    return dict(L=L, Cn=Cn, n=n, N=N, h=h, w=w, ix=ix, cell=cell, refs=refs, cells=cells, partinfo=partinfo, source=source)


def cooled(S, cid):
    """conductance + heat capacity of the board with one cooling option"""
    _, _, htop, hbot, theta, _ = [c for c in COOLING if c[0] == cid][0]
    n, cell, ix = S["n"], S["cell"], S["ix"]
    d = np.r_[np.full(n, (htop - H_AIR) * cell**2), np.full(n, (hbot - H_AIR) * cell**2)]; Cn = S["Cn"].copy()
    if theta:
        for _, size, _, cx, cy, cap in SINKS:
            x0, y0 = cx - size/2, cy - size/2
            q = ix[int(y0*2):int((y0+size)*2), int(x0*2):int((x0+size)*2)].ravel() + n
            pad = 1e-3 / (3 * (size*1e-3)**2); d[q] += 1 / (pad + theta[size]) / len(q); Cn[q] += cap / len(q)
    return S["L"] + sp.diags(d), Cn


def main():
    board, gzip, out = sys.argv[1:4]
    S = build(board, gzip, os.path.join(os.path.dirname(out), "summary.json"))
    L, Cn, n, N, h, w, refs, cells, partinfo = (S[k] for k in ("L", "Cn", "n", "N", "h", "w", "refs", "cells", "partinfo"))
    res = {"grid": {"w": w, "h": h, "cell_mm": K/40}, "scale": [TMIN, TMAX], "times": TIMES + ["steady"], "ambient": 25,
           "parts": partinfo, "scenarios": [],
           "notes": "Estimated on the real O6 copper (both layers, vias, FR4), still air h=10 W/m2K per face, no case or fan, "
                    "25 C room. Part losses and junction-to-board resistances from copper_test.py; part heat capacities estimated; "
                    "limits are typical datasheet ratings. A closed box adds roughly 15-20 C."}
    res["cooling"] = [{"id": c[0], "label": c[1], "fan": c[5]} for c in COOLING]
    res["sinks"] = [{"label": l, "size": sz, "fin_h": fh, "x": x, "y": y} for l, sz, fh, x, y, _ in SINKS]
    res["fan"] = FAN; res["sensors"] = [{"label": l, "side": sd, "x": x, "y": y} for l, sd, x, y in SENSORS]
    res["frame_codec"] = "zlib"
    SYS = {}
    for cid, *_ in COOLING:
        Lc, Cc = cooled(S, cid); SYS[cid] = (Lc, Cc, {}, splu(Lc.tocsc()))
    for sid, label, a in SCEN:
      sc_out = {"id": sid, "label": label, "cool": {}}
      for cid in SYS:
        L, Cn, lu_cache, lu_ss = SYS[cid]
        def lu(dt):
            if dt not in lu_cache:
                lu_cache[dt] = splu((L + sp.diags(Cn/dt)).tocsc())
            return lu_cache[dt]
        P = losses(*a); rhs = np.zeros(N); src = {}
        for r, (pw, _) in P.items():
            q = S["source"](r); src[r] = q; rhs[q] += pw/len(q)
        T = np.zeros(N); frames, ptemps = [], {r: [] for r in refs}; t = 0.0
        def record(Tv):
            top = 25 + Tv[:n].reshape(h, w)
            frames.append(base64.b64encode(zlib.compress(np.clip((top-TMIN)/(TMAX-TMIN)*255, 0, 255).astype(np.uint8).tobytes(), 9)).decode())
            for r in refs:
                if r in P:
                    ptemps[r].append(round(25 + float(Tv[src[r]].mean()) + P[r][0]*P[r][1], 1))
                else:
                    ptemps[r].append(round(25 + float(Tv[cells[r]].max()), 1))
        record(T)
        for tt in TIMES[1:]:
            seg = tt - t; steps = max(1, int(math.ceil(seg / max(1.0, seg/4)))); dt = seg/steps
            f = lu(round(dt, 3))
            for _ in range(steps):
                T = f.solve(Cn/dt*T + rhs)
            t = tt; record(T)
        record(lu_ss.solve(rhs))
        over = sorted(((ptemps[r][-1]-partinfo[r]['limit'], r) for r in refs), reverse=True)
        sc_out.update({"power": {r: round(v[0], 3) for r, v in P.items()}, "total_w": round(sum(v[0] for v in P.values()), 2)})
        sc_out["cool"][cid] = {"frames": frames, "part_temps": ptemps}
        hot = {r: ptemps[r][-1] for r in sorted(P, key=lambda r: -ptemps[r][-1])[:5]}
        print(f"[{cid}] {label}: {sum(v[0] for v in P.values()):.1f} W | steady {hot} | over limit: {[(r, round(d,1)) for d, r in over if d > 0]}")
      res["scenarios"].append(sc_out)
    json.dump(res, open(out, "w"), separators=(",", ":"))
    print("->", out, f"{os.path.getsize(out)/1e6:.1f} MB")


if __name__ == "__main__":
    main()
