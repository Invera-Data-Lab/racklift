"""All the robot's boards and cables as one circuit: voltage at every motor, servo and sensor, current in every connector pin,
loss in every board / cable / contact, per load scenario. Also the leg hub's and sensor heads' current and heat maps.

What it is: run with the pixi Python from the repo root, after the boards are exported (sim/build/pcb/<board>/):
    pixi run python pcb/system_power.py
For each scenario of thermal_map.SCEN it solves every net of every board on its real copper (pcb/copper_solver.py): the body
board (power nets, current_map.cases), the leg hub (one per leg: servo 6 V and ground, motor, sensor 5 V, every signal line
with its small current) and the P08 / P09 sensor heads. It chains them through the 14-pin umbilical, the servo lead, the
motor wires and the sensor cables (lengths from cad/build_wire_harness.py WIRE_ROUTES, gauges in CABLE below) and the
connector contacts (CONTACT below), and writes:
  - sim/build/pcb/system_power.json + docs/hardware/system_power.md: per leg the servo, motor and sensor voltages, each
    connector pin's current against its rating, the loss in each segment, and the loop resistances for sim3d/config/robot.json
    (servo_path_ohm, motor_path_ohm), so the whole-robot power run (pixi run power) uses the real copper and cables;
  - sim/build/pcb/{leg_hub,p08_board,p09_board}/current.json and thermal.json for the dashboard's PCB maps (their heat is the
    copper's own I^2 R: these boards have no chips).
Loads, wire gauges and contact resistances are estimates (stated below); the copper is the real exported boards.
"""
import base64, importlib.util, json, math, os, sys, zlib
import numpy as np
import scipy.sparse as sp
from scipy.sparse.linalg import splu

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import copper_solver as cs
import current_map as cm
import thermal_map as tm

BUILD = os.path.join(ROOT, "sim", "build", "pcb")
AWG_OHM_M = {20: 0.0333, 22: 0.0530, 24: 0.0842, 26: 0.1339, 28: 0.2128}       # copper at 20 C
CABLE = {"umbilical": 24, "servo_lead": 22, "motor": 20, "sensor": 26}        # gauges (umbilical: JST-XH crimp range 22-28)
CONTACT = {"xh": 0.010, "jr": 0.020, "kf": 0.005}                              # ohm per mated contact (typ. datasheet max)
RATING = {"xh": 3.0, "jr": 3.0, "kf": 8.0}                                     # A per pin (XH: 3 A with 22 AWG, less with thinner)
V6, V5 = 6.125, 5.1
SENS = {"p08": 2 * 0.006, "p09": 2 * 0.0044, "enc": 0.010}                     # A from 5 V (2 x 49E, 2 x A3144, Hall encoder)
SIG = {"hall": 0.00017, "switch": 0.00033, "pwm": 0.001}                       # A in a signal wire (divider, pull-up, servo input)


def leg_cases(i_servo, im):
    return [('+6V', ['J1.9'], {'J5.2': i_servo}),
            ('GND', ['J1.2', 'J1.10', 'J1.12'], {'J5.1': -i_servo, 'J2.2': -SENS["p08"], 'J3.2': -SENS["p09"], 'J4.2': -SENS["enc"]}),
            ('MOT_A', ['J1.13'], {'J6.1': im}), ('MOT_B', ['J6.2'], {'J1.14': im}),
            ('+5V', ['J1.1'], {'J2.1': SENS["p08"], 'J3.1': SENS["p09"], 'J4.1': SENS["enc"]}),
            ('H_49A', ['J2.3'], {'J1.3': SIG["hall"]}), ('H_49B', ['J2.4'], {'J1.4': SIG["hall"]}),
            ('H_EA', ['J4.3'], {'J1.5': SIG["switch"]}), ('H_EB', ['J4.4'], {'J1.6': SIG["switch"]}),
            ('H_S0', ['J3.4'], {'J1.7': SIG["switch"]}), ('H_S90', ['J3.3'], {'J1.8': SIG["switch"]}),
            ('SRV_PWM', ['J1.11'], {'J5.3': SIG["pwm"]})]


def p08_cases():
    return [('+5V', ['J1.1'], {'U1.1': SENS["p08"] / 2, 'U2.1': SENS["p08"] / 2}),
            ('GND', ['J1.2'], {'U1.2': -SENS["p08"] / 2, 'U2.2': -SENS["p08"] / 2}),
            ('HA', ['U1.3'], {'J1.3': SIG["hall"]}), ('HB', ['U2.3'], {'J1.4': SIG["hall"]})]


def p09_cases():
    return [('+5V', ['J1.1'], {'U1.1': SENS["p09"] / 2, 'U2.1': SENS["p09"] / 2}),
            ('GND', ['J1.2'], {'U1.2': -SENS["p09"] / 2, 'U2.2': -SENS["p09"] / 2}),
            ('S0', ['U1.3'], {'J1.4': SIG["switch"]}), ('S90', ['U2.3'], {'J1.3': SIG["switch"]})]


def cable_lengths():
    spec = importlib.util.spec_from_file_location("wh", os.path.join(ROOT, "cad", "build_wire_harness.py"))
    m = importlib.util.module_from_spec(spec); sys.path.insert(0, os.path.join(ROOT, "cad")); spec.loader.exec_module(m)
    return {r[0]: sum(math.dist(r[3][i], r[3][i + 1]) for i in range(len(r[3]) - 1)) / 1000 for r in m.WIRE_ROUTES}


def thermal_small(ctx, heat_by_scen, out, board_name):
    """thermal.json for a chipless board: the copper's I^2 R heat spread on the board, still air (same format as the body's)"""
    z, K2 = ctx["z"], 20
    co = lambda m: m[:m.shape[0]//K2*K2, :m.shape[1]//K2*K2].reshape(m.shape[0]//K2, K2, m.shape[1]//K2, K2).mean((1, 3))
    F, B = co(z['Fc']), co(z['Bc']); h, w = F.shape; n = h * w; N = 2 * n; cell = K2 / 40 * 1e-3
    kc, kf = 390 * 35e-6, .3 * .8e-3; sheet = lambda x: kc * np.clip(x, 0, 1)**1.5 + kf
    c = np.r_[F.ravel(), B.ravel()]; ix = np.arange(n).reshape(h, w); I, J, G = [], [], []
    for o in (0, n):
        for a, b in ((ix[:, :-1], ix[:, 1:]), (ix[:-1], ix[1:])):
            a = a.ravel() + o; b = b.ravel() + o; I.append(a); J.append(b); G.append(2 * sheet(c[a]) * sheet(c[b]) / (sheet(c[a]) + sheet(c[b])))
    I.append(np.arange(n)); J.append(np.arange(n) + n); G.append(np.full(n, .3 / 1.5e-3 * cell**2))
    I, J, G = map(np.concatenate, (I, J, G))
    L = sp.csr_matrix((np.r_[G, G, -G, -G], (np.r_[I, J, I, J], np.r_[I, J, J, I])), shape=(N, N)) + sp.diags(np.full(N, tm.H_AIR * cell**2))
    Cn = np.full(N, 1.85e6 * .8e-3 * cell**2) + 3.45e6 * 35e-6 * c * cell**2
    summ = json.load(open(os.path.join(BUILD, board_name, "summary.json"))); meta = {p['ref']: p for p in summ.get('parts', []) if isinstance(p, dict)}
    refs = sorted({nm.split('.')[0] for nm in ctx["pads"] if nm.split('.')[-1]}); cells, partinfo = {}, {}
    for r in refs:
        ps = [p for nm, lst in ctx["pads"].items() if nm.split('.')[0] == r for p in lst]
        x0, x1 = min(p['x'] for p in ps) - .6, max(p['x'] for p in ps) + .6; y0, y1 = min(p['y'] for p in ps) - .6, max(p['y'] for p in ps) + .6
        cells[r] = ix[max(0, int(y0 * 2)):min(h, int(y1 * 2) + 1), max(0, int(x0 * 2)):min(w, int(x1 * 2) + 1)].ravel()
        v = meta.get(r, {}).get('value', ''); lim, what = tm.limit(r, v, meta.get(r, {}).get('footprint', ''))
        if r.startswith("U"): lim, what = 85, "Hall sensor max operating (49E / A3144)"
        if r.startswith("C") and "1000" in v: lim, what = 85, "1000 uF electrolytic (85-105 C rated)"
        partinfo[r] = {"value": v, "limit": lim, "limit_src": what, "x": round((x0 + x1) / 2, 2), "y": round((y0 + y1) / 2, 2)}
    lu_ss = splu(L.tocsc()); cache = {}
    res = {"grid": {"w": w, "h": h, "cell_mm": K2 / 40}, "scale": [tm.TMIN, tm.TMAX], "times": tm.TIMES + ["steady"], "ambient": 25,
           "parts": partinfo, "cooling": [{"id": "none", "label": "Still air (no chips: copper I2R heat only)", "fan": False}],
           "sinks": [], "sensors": [], "frame_codec": "zlib", "scenarios": [],
           "notes": "Heat from the copper's own resistance (I^2 R in the tracks) on this chipless board, still air h=10 W/m2K, 25 C room."}
    for sid, label, heat in heat_by_scen:
        hh = heat[:ctx["n"]].reshape(ctx["h"], ctx["w"]) + heat[ctx["n"]:].reshape(ctx["h"], ctx["w"])
        hh = hh[:h * 2, :w * 2].reshape(h, 2, w, 2).sum((1, 3)); rhs = np.zeros(N); rhs[n:] = hh.ravel(); rhs[:n] += 0   # copper on B (1 layer)
        if F.sum() > B.sum(): rhs[:n], rhs[n:] = hh.ravel(), 0
        T = np.zeros(N); t = 0.0; frames, pt = [], {r: [] for r in refs}
        def rec(Tv):
            top = 25 + np.maximum(Tv[:n], Tv[n:]).reshape(h, w)
            frames.append(base64.b64encode(zlib.compress(np.clip((top - tm.TMIN) / (tm.TMAX - tm.TMIN) * 255, 0, 255).astype(np.uint8).tobytes(), 9)).decode())
            for r in refs: pt[r].append(round(25 + float(np.maximum(Tv[cells[r]], Tv[cells[r] + n]).max()), 2))
        rec(T)
        for tt in tm.TIMES[1:]:
            seg = tt - t; steps = max(1, int(math.ceil(seg / max(1.0, seg / 4)))); dt = round(seg / steps, 3)
            if dt not in cache: cache[dt] = splu((L + sp.diags(Cn / dt)).tocsc())
            for _ in range(steps): T = cache[dt].solve(Cn / dt * T + rhs)
            t = tt; rec(T)
        rec(lu_ss.solve(rhs))
        res["scenarios"].append({"id": sid, "label": label, "power": {}, "total_w": round(float(heat.sum()), 3),
                                 "cool": {"none": {"frames": frames, "part_temps": pt}}})
    json.dump(res, open(out, "w"), separators=(",", ":"))
    return res


def main():
    L = cable_lengths()
    body = cs.load(os.path.join(ROOT, "pcb/body_board/kicad/body_board.kicad_pcb"), os.path.join(BUILD, "body_board/body_board_gerbers.zip"), 99.0, 96.0)
    leg = cs.load(os.path.join(ROOT, "pcb/leg_hub/kicad/leg_hub.kicad_pcb"), os.path.join(BUILD, "leg_hub/leg_hub_gerbers.zip"), 54.0, 35.0)
    p08 = cs.load(os.path.join(ROOT, "pcb/p08_board/kicad/p08_board.kicad_pcb"), os.path.join(BUILD, "p08_board/p08_board_gerbers.zip"), 18.5, 23.6)
    p09 = cs.load(os.path.join(ROOT, "pcb/p09_board/kicad/p09_board.kicad_pcb"), os.path.join(BUILD, "p09_board/p09_board_gerbers.zip"), 15.0, 51.5)
    rows, out = [], {"assumptions": {"awg": CABLE, "contact_ohm": CONTACT, "pin_rating_a": RATING, "v6": V6, "v5": V5,
                                     "sensor_a": SENS, "signal_a": SIG}, "cable_m": {k: round(v, 3) for k, v in L.items()}, "scenarios": []}
    legheat, p08heat, p09heat, legsc, p08sc, p09sc = [], [], [], [], [], []
    for sid, label, a in tm.SCEN:
        i6, im, ist, i5 = a; isv = i6 / 2
        rb = cs.solve(body, cm.cases(*a)); rl = cs.solve(leg, leg_cases(isv, im)); r8 = cs.solve(p08, p08_cases()); r9 = cs.solve(p09, p09_cases())
        legsc.append((sid, label, leg_cases(isv, im))); p08sc.append((sid, label, p08_cases())); p09sc.append((sid, label, p09_cases()))
        legheat.append((sid, label, rl["heat"])); p08heat.append((sid, label, r8["heat"])); p09heat.append((sid, label, r9["heat"]))
        d = rb["drops"]; ld = rl["drops"]; sc = {"id": sid, "label": label, "legs": {}}
        gnd_ref = d["GND"].get("U_6V.1", 0.0)
        for legname, J, umb, srv, mot, s08, s09, enc in (("H1", "J8", "h1_umbilical", "h1_servo", "h1_motor", "h1_p08", "h1_p09", "h1_encoder"),
                                                       ("H2", "J9", "h2_umbilical", "h2_servo", "h2_motor", "h2_p08", "h2_p09", "h2_encoder")):
            ru = AWG_OHM_M[CABLE["umbilical"]] * L[umb]
            i_ret = isv + sum(SENS.values())
            seg = {   # volts lost in each part of the servo's 6 V loop
                "body +6V copper": d["+6V"].get(f"{J}.9", 0) / 1000,
                "XH pin 9 contacts (2)": 2 * CONTACT["xh"] * isv,
                "umbilical +6V wire": ru * isv,
                "leg hub +6V copper": ld["+6V"].get("J5.2", 0) / 1000,
                "servo plug + lead (+)": CONTACT["jr"] * isv + AWG_OHM_M[CABLE["servo_lead"]] * L[srv] * isv,
                "servo lead + plug (-)": CONTACT["jr"] * isv + AWG_OHM_M[CABLE["servo_lead"]] * L[srv] * isv,
                "leg hub GND copper": -ld["GND"].get("J5.1", 0) / 1000,
                "umbilical GND (3 wires) + contacts": (2 * CONTACT["xh"] + ru) / 3 * i_ret,
                "body GND copper": abs(-d["GND"].get(f"{J}.10", 0) + gnd_ref) / 1000,
            }
            v_servo = V6 - sum(seg.values()); r_servo = sum(seg.values()) / isv if isv else 0
            mseg = {"body motor copper (both)": (d.get(f"{legname}_MOT_A", {}).get(f"{J}.13", 0) + d.get(f"{legname}_MOT_B", {}).get(f"{J}.14", 0)) / 1000,
                    "XH pins 13/14 contacts (4)": 4 * CONTACT["xh"] * im, "umbilical motor wires (2)": 2 * ru * im,
                    "leg hub motor copper": (ld["MOT_A"].get("J6.1", 0) + ld["MOT_B"].get("J1.14", 0)) / 1000,
                    "J6 terminal (2)": 2 * CONTACT["kf"] * im, "motor wires (2)": 2 * AWG_OHM_M[CABLE["motor"]] * L[mot] * im}
            r_motor = sum(mseg.values()) / im if im else 0
            v5 = {}
            for sname, jl, cable, rboard, bp in (("P08 49E", "J2.1", s08, r8, ("U1.1", "U2.1")), ("P09 A3144", "J3.1", s09, r9, ("U1.1", "U2.1")),
                                                ("encoder", "J4.1", enc, None, ())):
                isn = SENS[{"P08 49E": "p08", "P09 A3144": "p09", "encoder": "enc"}[sname]]
                drop = (d["+5V"].get(f"{J}.1", 0) / 1000 + 2 * CONTACT["xh"] * 0.035 + ru * 0.035 + ld["+5V"].get(jl, 0) / 1000
                        + 2 * CONTACT["xh"] * isn + 2 * AWG_OHM_M[CABLE["sensor"]] * L[cable] * isn
                        + (max(rboard["drops"]["+5V"].get(p, 0) for p in bp) / 1000 if rboard else 0))
                v5[sname] = round(V5 - drop, 4)
            pins = {"XH pin 9 (+6V servo)": isv, "XH pins 2/10/12 (GND, each)": round(i_ret / 3, 3), "XH pin 13/14 (motor)": im,
                    "servo JR plug": isv, "J6 motor terminal": im}
            loss = {"copper (body + leg hub)": round(sum(v for k, v in seg.items() if "copper" in k) * isv + sum(v for k, v in mseg.items() if "copper" in k) * im, 3),
                    "cables": round((seg["umbilical +6V wire"] + seg["umbilical GND (3 wires) + contacts"]) * isv + (mseg["umbilical motor wires (2)"] + mseg["motor wires (2)"]) * im, 3),
                    "contacts": round((seg["XH pin 9 contacts (2)"] + 2 * CONTACT["jr"] * isv) * isv + (mseg["XH pins 13/14 contacts (4)"] + mseg["J6 terminal (2)"]) * im, 3)}
            sc["legs"][legname] = {"servo_v": round(v_servo, 3), "servo_a": isv, "servo_loop_ohm": round(r_servo, 4), "servo_segments_v": {k: round(v, 4) for k, v in seg.items()},
                                   "motor_a": im, "motor_loop_ohm": round(r_motor, 4), "motor_segments_v": {k: round(v, 4) for k, v in mseg.items()},
                                   "sensor_5v": v5, "pin_a": pins, "loss_w": loss}
            rows.append((label, legname, v_servo, r_servo, r_motor, v5, pins))
        out["scenarios"].append(sc)
        print(f"{label}: " + " | ".join(f"{l} servo {sc['legs'][l]['servo_v']:.2f} V ({sc['legs'][l]['servo_loop_ohm']*1000:.0f} mOhm loop), motor loop {sc['legs'][l]['motor_loop_ohm']*1000:.0f} mOhm, 49E {sc['legs'][l]['sensor_5v']['P08 49E']:.3f} V" for l in ("H1", "H2")))
    # loop resistances for the whole-robot power model (heaviest scenario, worst leg)
    worst = out["scenarios"][-1]["legs"]
    out["robot_json"] = {"servo_path_ohm": round(max(worst[l]["servo_loop_ohm"] for l in worst), 3),
                         "motor_path_ohm": round(max(worst[l]["motor_loop_ohm"] for l in worst), 3)}
    json.dump(out, open(os.path.join(BUILD, "system_power.json"), "w"), indent=1)
    # small boards: current + heat maps for the dashboard
    for name, ctx, scl, heat in (("leg_hub", leg, legsc, legheat), ("p08_board", p08, p08sc, p08heat), ("p09_board", p09, p09sc, p09heat)):
        cm.write(ctx, scl, os.path.join(BUILD, name, "current.json"),
                 notes=f"{name}: every net with its estimated current per scenario (servo, motor, sensor 5 V, signal lines); real copper, 35 um at 60 C.")
        thermal_small(ctx, heat, os.path.join(BUILD, name, "thermal.json"), name)
    write_md(out)
    print("robot.json loop resistances:", out["robot_json"])


def write_md(out):
    L = ["# All boards + cables as one circuit (REV O6 body board, leg hub REV D, P08 / P09 REV A)", "",
         "Made by `pcb/system_power.py` from the real copper of every board (`pcb/copper_solver.py`), the cable lengths of",
         "`cad/build_wire_harness.py` and the assumptions below. Estimates: check against the real robot.", "",
         f"Assumptions: wire gauges {out['assumptions']['awg']} AWG, contacts {out['assumptions']['contact_ohm']} ohm each, "
         f"pin ratings {out['assumptions']['pin_rating_a']} A, 6 V rail {V6} V, 5 V rail {V5} V.", "",
         "| scenario | leg | servo A | servo V (min 4.8) | servo loop mOhm | motor A | motor loop mOhm | 49E 5 V (min 4.5) | XH pin 9 A (3 A rating) |",
         "|---|---|---|---|---|---|---|---|---|"]
    for sc in out["scenarios"]:
        for l, v in sc["legs"].items():
            L.append(f"| {sc['label']} | {l} | {v['servo_a']:.2f} | {v['servo_v']:.2f} | {v['servo_loop_ohm']*1000:.0f} | {v['motor_a']:.2f} | "
                     f"{v['motor_loop_ohm']*1000:.0f} | {v['sensor_5v']['P08 49E']:.3f} | {v['pin_a']['XH pin 9 (+6V servo)']:.2f} |")
    L += ["", f"Loop resistances for `sim3d/config/robot.json`: {out['robot_json']}", "",
          "Where the servo's 6 V goes, both servos jammed (worst leg):", ""]
    sc = out["scenarios"][-1]; worst = max(sc["legs"], key=lambda l: sc["legs"][l]["servo_loop_ohm"])
    for k, v in sc["legs"][worst]["servo_segments_v"].items(): L.append(f"- {k}: {v*1000:.0f} mV")
    open(os.path.join(ROOT, "docs", "hardware", "system_power.md"), "w").write("\n".join(L) + "\n")


if __name__ == "__main__":
    main()
