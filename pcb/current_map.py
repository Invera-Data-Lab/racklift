"""Where the current flows on the body board, per load scenario, for the dashboard's PCB current-flow map.

What it is: run with the pixi Python from the repo root (after the board is exported):
    pixi run python pcb/current_map.py <board.kicad_pcb> <gerbers.zip> <out current.json>
It draws the copper from the Gerbers (pcb/body_board_O4/gerber_test.py: each net's copper piece on both layers, plated holes)
and, per scenario (thermal_map.SCEN: 6 V load, each motor, stepper coil, 5 V load), solves every power net on its own copper
(1 oz = 35 um at about 60 C, 0.3 mm vias 1.4 mOhm): the net's source pad is held, every load pad draws its current. From the
voltages it gets the current in every 0.25 mm cell (A per mm of copper width) on each layer, the drop to each load and the
busiest via. It writes per scenario and layer a 0.5 mm map of the current density (uint8, log scale 0.03-30 A/mm, zlib +
base64) and flow arrows on a 2 mm grid (direction of the current; 'into a load' for supply nets, back to J1 for GND).
Loads are estimates (same model as copper_test.py `ir`); the copper is the real exported board.
"""
import base64, json, math, os, subprocess, sys, tempfile, zipfile, zlib
import numpy as np
import scipy.sparse as sp
from scipy.sparse.linalg import spsolve
from scipy.sparse.csgraph import connected_components

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import thermal_map as tm

K = 10                     # 40 px/mm Gerber raster -> 0.25 mm cells
RS = 0.00049 * 1.15        # ohm per square, 35 um copper at about 60 C
JMIN, JMAX = 0.03, 30.0    # A/mm, log colour scale
V = 14.8


def cases(i6, im, ist, i5):
    """(net, source pads (held at 0 V), {pad: amps drawn (+) or put in (-)}) for one scenario"""
    ib6 = i6 * 6.1 / .88 / V; i5b = i5 * 5 / .9 / V; itmc = ist * .6; tot = ib6 + 2 * im + itmc + i5b
    D = .42
    return [
        ('VBAT_RAW', ['J1.2'], {f'Q_REV.{p}': tot / 4 for p in (5, 6, 7, 8)}),
        ('VBAT', ['Q_REV.1', 'Q_REV.2', 'Q_REV.3'], {'U_6V.5': ib6, 'U_M1.5': im, 'U_M2.5': im, 'U_TMC.22': itmc / 2, 'U_TMC.28': itmc / 2, 'U_5V.3': i5b}),
        ('+6V', ['L2.2'], {'J8.9': i6 / 2, 'J9.9': i6 / 2}),
        ('SW_6V', ['U_6V.3'], {'L2.1': i6 * D}), ('SW_6V', ['D2.1'], {'L2.1': i6 * (1 - D)}),
        ('+5V', ['L1.2'], {'D_5V.2': max(.05, i5 - .2), 'J8.1': .1, 'J9.1': .1}),
        ('V5_LOGIC', ['D_5V.1'], {'U_LDO.1': max(.05, i5 - .2)}),
        ('+3V3', ['U_LDO.5'], {'U_ESP.2': max(.05, i5 - .3), 'U_HX.16': .01, 'U_PCA.28': .02, 'U_MCP.9': .02, 'U_TMC.15': .02, 'U_USB.16': .03}),
        ('H1_MOT_A', ['U_M1.6'], {'J8.13': im}), ('H1_MOT_B', ['U_M1.8'], {'J8.14': im}),
        ('H2_MOT_A', ['U_M2.6'], {'J9.13': im}), ('H2_MOT_B', ['U_M2.8'], {'J9.14': im}),
        ('M_OA1', ['U_TMC.24'], {'J4.1': ist}), ('M_OA2', ['U_TMC.21'], {'J4.2': ist}),
        ('M_OB1', ['U_TMC.26'], {'J4.3': ist}), ('M_OB2', ['U_TMC.1'], {'J4.4': ist}),
        # GND: returns come in (-) at the leg plugs and the chips, the catch diode takes current out (+), J1.1 back to the battery
        ('GND', ['J1.1'], {'J8.10': -i6 / 4, 'J8.12': -i6 / 4, 'J9.10': -i6 / 4, 'J9.12': -i6 / 4, 'D2.2': i6 * (1 - D),
                           'U_M1.9': -im, 'U_M2.9': -im, 'U_TMC.29': -itmc, 'U_ESP.39': -max(.05, i5 - .3), 'U_6V.1': -ib6 * .1}),
    ]


def main():
    import copper_solver as cs
    board, gz, out = sys.argv[1:4]
    ctx = cs.load(board, gz, 99.0, 96.0)
    write(ctx, [(sid, label, cases(*a)) for sid, label, a in tm.SCEN], out)


def write(ctx, scen_cases, out, notes=None):
    """current.json for the dashboard from a loaded board and [(id, label, cases)]"""
    import copper_solver as cs
    h, w, n, cw = ctx["h"], ctx["w"], ctx["n"], ctx["cw"]
    res = {"grid": {"w": w // 2, "h": h // 2, "cell_mm": cw * 2}, "scale_a_per_mm": [JMIN, JMAX], "arrow_mm": 2.0,
           "frame_codec": "zlib", "layers": ["F", "B"], "scenarios": [],
           "notes": notes or ("Current density in A per mm of copper width (log colours), on the real copper, 35 um copper at 60 C. "
                              "Loads are estimates per scenario; arrows show the direction (supply nets: towards the loads, GND: back to the supply).")}
    for sid, label, cs_list in scen_cases:
        r = cs.solve(ctx, cs_list); Jx, Jy = r["Jx"], r["Jy"]
        drops = {net: max((abs(v) for v in d.values()), default=0) for net, d in r["drops"].items()}
        mag = np.hypot(Jx, Jy) / cw
        sc = {"id": sid, "label": label, "drops_mv": {k: round(v, 1) for k, v in drops.items()}, "max_via_a": round(r["max_via"][0], 2),
              "max_via_net": r["max_via"][1], "maps": {}, "arrows": {}}
        for li, lname in ((0, "F"), (1, "B")):
            Mg = mag[li * n:(li + 1) * n].reshape(h, w); Mg2 = Mg[:h // 2 * 2, :w // 2 * 2].reshape(h // 2, 2, w // 2, 2).max((1, 3))
            with np.errstate(divide="ignore"):
                u8 = np.where(Mg2 > JMIN, np.clip(np.log(np.maximum(Mg2, JMIN) / JMIN) / math.log(JMAX / JMIN) * 254 + 1, 1, 255), 0).astype(np.uint8)
            sc["maps"][lname] = base64.b64encode(zlib.compress(u8.tobytes(), 9)).decode()
            bx = int(2.0 / cw); ax = Jx[li * n:(li + 1) * n].reshape(h, w); ay = Jy[li * n:(li + 1) * n].reshape(h, w); arrows = []
            for r0 in range(0, h - bx + 1, bx):
                for c0 in range(0, w - bx + 1, bx):
                    sx, sy = ax[r0:r0 + bx, c0:c0 + bx].sum(), ay[r0:r0 + bx, c0:c0 + bx].sum(); mm = math.hypot(sx, sy) / bx
                    if mm > .1 * min(1.0, max(.01, float(mag.max()) / 5)):
                        arrows.append([round((c0 + bx / 2) * cw, 1), round((r0 + bx / 2) * cw, 1), round(sx / (mm * bx), 2), round(sy / (mm * bx), 2), round(mm, 3)])
            sc["arrows"][lname] = arrows
        print(f"{label}: peak {float(mag.max()):.2f} A/mm | busiest via {r['max_via'][0]:.2f} A ({r['max_via'][1]}) | worst drops mV {dict(sorted(drops.items(), key=lambda kv: -kv[1])[:4])}")
        res["scenarios"].append(sc)
    json.dump(res, open(out, "w"), separators=(",", ":"))
    print("->", out, f"{os.path.getsize(out) / 1e6:.2f} MB")
    return res


if __name__ == "__main__":
    main()
