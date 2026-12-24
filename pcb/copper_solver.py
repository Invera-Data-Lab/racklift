"""Shared copper solver for every board: current in the real copper of each net, its voltage drops, and its own heating.

What it is: a library (pixi Python) used by pcb/current_map.py (body board), pcb/board_maps.py (leg hub, P08, P09) and
pcb/system_power.py (all boards + cables as one circuit).
    ctx = load(board.kicad_pcb, gerbers.zip, width_mm, height_mm)      # pads + both copper layers drawn from the Gerbers
    res = solve(ctx, cases)                                            # cases: [(net, [source pads], {pad: amps drawn})]
It draws the copper with pcb/body_board_O4/gerber_test.py (each net's copper piece, plated holes), then for each case holds
the source pads at 0 V and draws each pad's current (negative = current put in), on a 0.25 mm grid of both layers (35 um
copper at about 60 C, 0.3 mm via 1.4 mOhm). It returns, per cell and layer, the current vector (A) and the Joule heat (W),
and per case the drop in mV to every load pad, the busiest via and the net's resistance from source to each load.
"""
import json, os, subprocess, sys, tempfile, zipfile
import numpy as np
import scipy.sparse as sp
from scipy.sparse.linalg import spsolve
from scipy.sparse.csgraph import connected_components

HERE = os.path.dirname(os.path.abspath(__file__))
KPY = "/Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/Current/bin/python3"
K = 10                      # 40 px/mm raster -> 0.25 mm cells
RS = 0.00049 * 1.15         # ohm per square, 35 um copper at about 60 C


def load(board, gzip, w_mm, h_mm):
    tmp = tempfile.mkdtemp(); g = os.path.join(tmp, "g"); os.makedirs(g); zipfile.ZipFile(gzip).extractall(g)
    pj, npz = os.path.join(tmp, "pads.json"), os.path.join(tmp, "cu.npz")
    subprocess.run([KPY, os.path.join(HERE, "body_board_O4", "pads_json.py"), board, pj], check=True, capture_output=True)
    r = subprocess.run([sys.executable, os.path.join(HERE, "body_board_O4", "gerber_test.py"), g, pj, npz, str(w_mm), str(h_mm)],
                       check=True, capture_output=True, text=True)
    z = np.load(npz); pads = {}
    for p in json.load(open(pj)):
        pads.setdefault(p['n'], []).append(p)
    coarse = lambda m: m[:m.shape[0]//K*K, :m.shape[1]//K*K].reshape(m.shape[0]//K, K, m.shape[1]//K, K).mean((1, 3), dtype=np.float32)
    h, w = coarse(z['F'] == 0).shape
    return dict(z=z, names=list(z['names']), pads=pads, coarse=coarse, h=h, w=w, n=h*w, N=2*h*w, cw=K/40,
                ix=np.arange(h*w).reshape(h, w), cache={}, gerber_test=r.stdout.strip().splitlines()[-3:])


def _net(ctx, net):
    if net in ctx["cache"]: return ctx["cache"][net]
    z, h, w, n, N, ix = ctx["z"], ctx["h"], ctx["w"], ctx["n"], ctx["N"], ctx["ix"]
    t = ctx["names"].index(net) + 1; F = ctx["coarse"](z['F'] == t); B = ctx["coarse"](z['B'] == t); c = np.r_[F.ravel(), B.ravel()]
    sheet = lambda x: np.where(x > .05, x, 0) / RS; I, J, G, ori = [], [], [], []
    for o in (0, n):
        for a, b, d in ((ix[:, :-1], ix[:, 1:], 0), (ix[:-1], ix[1:], 1)):
            a = a.ravel() + o; b = b.ravel() + o; sa, sb = sheet(c[a]), sheet(c[b])
            gg = np.where((sa > 0) & (sb > 0), 2 * sa * sb / (sa + sb + 1e-30), 0); q = gg > 0
            I.append(a[q]); J.append(b[q]); G.append(gg[q]); ori.append(np.full(q.sum(), d))
    vi = []
    for x, y, dd in z['vias']:
        i = ix[min(h - 1, int(y * 40 / K)), min(w - 1, int(x * 40 / K))]
        if c[i] > .05 and c[i + n] > .05: vi.append((i, i + n, 1 / .0014 if dd < .35 else 1 / .0003))
    if vi:
        a, b, gg = map(np.array, zip(*vi)); I.append(a); J.append(b); G.append(gg); ori.append(np.full(len(a), 2))
    I, J, G, ori = map(np.concatenate, (I, J, G, ori))
    L = sp.csr_matrix((np.r_[G, G, -G, -G], (np.r_[I, J, I, J], np.r_[I, J, J, I])), shape=(N, N))
    ctx["cache"][net] = (c, I, J, G, ori, L); return ctx["cache"][net]


def pad_cells(ctx, name, c):
    h, w, n, cw = ctx["h"], ctx["w"], ctx["n"], ctx["cw"]; yy, xx = np.ogrid[:h, :w]; o = []
    for p in ctx["pads"].get(name, []):
        for off, l in ((0, 'F'), (n, 'B')):
            if not p[l]: continue
            r = .35 if 'TMC' not in name or name == 'U_TMC.29' else .13
            m = ((xx + .5) * cw - p['x'])**2 + ((yy + .5) * cw - p['y'])**2 < r**2
            q = np.flatnonzero(m.ravel()) + off; o += [a for a in q if c[a] > .3]
    return np.array(o, int)


def solve(ctx, cases):
    N = ctx["N"]; Jx = np.zeros(N); Jy = np.zeros(N); heat = np.zeros(N); drops = {}; rpath = {}; vmax = (0.0, '')
    for net, src, snk in cases:
        if net not in ctx["names"]: continue
        c, I, J, G, ori, L = _net(ctx, net)
        fix = np.zeros(N, bool); rhs = np.zeros(N)
        for s in src: fix[pad_cells(ctx, s, c)] = True
        S = {}
        for s, i in snk.items():
            q = pad_cells(ctx, s, c)
            if len(q): S[s] = (q, i); rhs[q] -= i / len(q)
        if not fix.any(): continue
        _, lab = connected_components(L); ok = np.isin(lab, np.unique(lab[fix])); q = ok & ~fix
        v = np.zeros(N)
        if q.any(): v[q] = spsolve(L[q][:, q].tocsc(), rhs[q])
        cur = (v[I] - v[J]) * G
        for d, arr in ((0, Jx), (1, Jy)):
            m = ori == d; np.add.at(arr, I[m], cur[m] / 2); np.add.at(arr, J[m], cur[m] / 2)
        p = cur**2 / G; np.add.at(heat, I, p / 2); np.add.at(heat, J, p / 2)
        vm = ori == 2
        if vm.any() and np.abs(cur[vm]).max() > vmax[0]: vmax = (float(np.abs(cur[vm]).max()), net)
        d = drops.setdefault(net, {})
        for s, (qq, i) in S.items():
            mv = round(float(-v[qq].mean()) * 1000, 2)                       # mV below the source (negative: above it)
            if s not in d or abs(mv) > abs(d[s]): d[s] = mv                    # a net solved twice (two sources): the worse
            if abs(i) > 1e-6: rpath.setdefault(net, {})[s] = round(float(-v[qq].mean()) / i, 5)   # ohm source -> this pad
    return dict(Jx=Jx, Jy=Jy, heat=heat, drops=drops, r=rpath, max_via=vmax)
