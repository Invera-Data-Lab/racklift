"""Firmware 'virtual temperature sensor' for the body board: a small table the controller can run, made from the board heat model.

What it is: run with the pixi Python from the repo root (it uses pcb/thermal_map.py's heat network of the real board):
    pixi run python pcb/thermal_estimator.py <board.kicad_pcb> <gerbers.zip> <summary.json> <out.json> [<out.md>]
For every heat source j (the parts with a loss model in thermal_map.losses) it solves the board with 1 W in j only and reads
the rise at every watched part i: R[i][j] in K/W (steady), so neighbours' heat counts too. Each watched part also gets a time
constant tau_i (s): the 63 % point of its own warm-up with all sources on in the 'heavy' scenario.
Firmware use, every control tick dt (seconds), with P_j the estimated watts of each source (from its loss formula and the
commanded current / duty, see thermal_map.losses):
    target_i = T_room + sum_j R[i][j] * P_j          (a powered part adds its own P_i * theta_jb_i: already inside R[i][i])
    T_i     += (target_i - T_i) * (1 - exp(-dt / tau_i))
Compare T_i with the part's limit (also in the file). It is an estimate (still air, 25 C room, h = 10 W/m2K): use it with a
margin, and check it against the TMC2209's own temperature flags (120 / 143 / 150 / 157 C).
"""
import json, math, os, sys
import numpy as np
import scipy.sparse as sp
from scipy.sparse.linalg import splu

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import thermal_map as tm

WATCH = ["U_TMC", "U_M1", "U_M2", "U_6V", "D2", "L2", "L1", "U_5V", "U_LDO", "Q_REV", "U_ESP", "C_6IN4", "C_VBAT", "C_6OUT1"]


def main():
    board, gz, summ, out = sys.argv[1:5]
    md = sys.argv[5] if len(sys.argv) > 5 else None
    S = tm.build(board, gz, summ)
    L, Cn, N = S["L"], S["Cn"], S["N"]
    lu = splu(L.tocsc())
    theta = {r: v[1] for r, v in tm.losses(1, 1, 1, 1).items()}          # junction-to-board K/W per source
    sources = list(theta)
    cell = lambda r: S["source"](r) if r in theta else S["cells"][r]
    R = {i: {} for i in WATCH}
    for j in sources:
        q = S["source"](j); rhs = np.zeros(N); rhs[q] = 1.0 / len(q)
        T = lu.solve(rhs)
        for i in WATCH:
            if i in theta:
                R[i][j] = round(float(T[cell(i)].mean()) + (theta[j] if i == j else 0.0), 2)
            else:
                R[i][j] = round(float(T[cell(i)].max()), 2)
    # time constants from a step of the 'heavy' scenario
    P = tm.losses(*[a for sid, _, a in tm.SCEN if sid == "heavy"][0])
    rhs = np.zeros(N)
    for r, (pw, _) in P.items():
        q = S["source"](r); rhs[q] += pw / len(q)
    Tss = lu.solve(rhs); T = np.zeros(N); t = 0.0; dt = 2.0
    f = splu((L + sp.diags(Cn / dt)).tocsc()); tau = {}
    rise = lambda Tv, i: float(Tv[cell(i)].mean()) if i in theta else float(Tv[cell(i)].max())
    while len(tau) < len(WATCH) and t < 3600:
        T = f.solve(Cn / dt * T + rhs); t += dt
        for i in WATCH:
            if i not in tau and rise(T, i) >= 0.632 * rise(Tss, i):
                tau[i] = round(t, 0)
    limits = {i: S["partinfo"][i]["limit"] for i in WATCH}
    res = {"about": __doc__.strip().splitlines()[0], "t_room_c": 25, "sources": sources, "theta_jb_k_per_w": theta,
           "watch": WATCH, "r_k_per_w": R, "tau_s": tau, "limit_c": limits,
           "loss_model": "thermal_map.losses(i6, im, ist, i5): 6 V load A, each DRV8871 motor A, TMC2209 coil A, 5 V load A"}
    json.dump(res, open(out, "w"), indent=1)
    if md:
        lines = ["# Body board virtual temperature sensor (firmware table)", "",
                 "Made by `pcb/thermal_estimator.py` from the board heat model (`pcb/thermal_map.py`, still air, 25 C room).", "",
                 "Per tick: `target_i = 25 + sum_j R[i][j] * P_j`, then `T_i += (target_i - T_i) * (1 - exp(-dt / tau_i))`.", "",
                 "K/W: rise at the watched part (row) per watt in the source (column).", "",
                 "| part | limit C | tau s | " + " | ".join(sources) + " |", "|---|---|---|" + "---|" * len(sources)]
        for i in WATCH:
            lines.append(f"| {i} | {limits[i]} | {tau.get(i, '-')} | " + " | ".join(f"{R[i][j]:.1f}" for j in sources) + " |")
        open(md, "w").write("\n".join(lines) + "\n")
    for i in WATCH:
        top = sorted(R[i].items(), key=lambda kv: -kv[1])[:3]
        print(f"{i:7} tau {tau.get(i, '?'):>5} s | biggest K/W: {top}")
    print("->", out)


if __name__ == "__main__":
    main()
