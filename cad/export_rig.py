"""Robot rig: one JSON description of the current robot for the raylib/Jolt sim (and, later, the web views).

    pixi run rig                          # after the builders and `pixi run light-models`

Writes sim/build/rig/robot_rig.json:
  constants  rack geometry (bay pitch, rail heights, shelf heights, rack module, pinion radius, fork reach) and the
             fixed frames the viewers use (pod frame -> hub frame matrix, servo / climb pivots)
  parts      every viewer mesh: key, full-detail GLB ("mesh") and light GLB ("mesh_light") paths, moving group,
             colour / opacity, estimated mass
  mass       totals: one leg, the robot without legs, the whole robot (2 legs), the forklift's moving stages

Groups (what moves together; the sim and the robot view place each group the same way):
  world                fixed rack: rails, in-slot racks, crossing brackets, mounts, magnets, shelf racks
  crossing.turn        one crossing turntable (instanced at the 4 crossings, pod frame, turns with the legs)
  crossing.deadbolt    deadbolt parts that do not move; crossing.locked / crossing.unlocked = pin, rocker, roller poses
  robot                moves with the robot pose (column, hoods, body, battery, load-cell boom, forklift frame)
  fork.mid / fork.tines / fork.pinion   forklift stage 1 (half the reach), stage 2 (full reach), 1:2 pinions
  leg.fixed / leg.servo / leg.carriage / leg.climb   one swivel leg (pod frame), instanced for H1 and H2
  load                 the reference load (skid)

Colours, metalness and roughness come from sim/view_robot.py (its `mats` / `cpMats`), so the look is set in one place;
each part's "label" (shown when the mouse hovers the part in the sim) is its row in that view's parts tree (`TREE`).
Masses: volume of the full-detail STL x density of the part's material class (PETG parts at the print preset's
effective fill), or a fixed value from MASS_OVERRIDES_KG for bought parts. All masses are ESTIMATES: weigh real parts.
"""

import json
import math
import os
import re

import trimesh

import params_v3 as PV

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))
BUILD = os.path.join(ROOT, "sim", "build")
OUT = os.path.join(BUILD, "rig", "robot_rig.json")
POD, FULL = "meshes_t_slot_option1", "meshes_forklift_robot_full"

GROUPS = {
    "world": [(FULL, k) for k in ("rails_vert", "racks_vert", "rails_horiz", "racks_horiz", "crossings_fixed", "rack_mounts_cross", "rack_mounts_vert", "rack_mounts_horiz",
                                  "rack_mount_hw", "crossing_magnets", "rack_bays")],
    "crossing.turn": [(POD, k) for k in ("xp_rail", "xp_rack", "xp_rotor", "xp_pivot_608zz", "xp_pivot_m8_stack",
                                         "xp_rotor_screws", "xp_stop_pin", "xp_tnuts")],
    "crossing.deadbolt": [(POD, k) for k in ("cp_bracket", "cp_tnuts", "cp_m5_bolts", "cp_piv_pin", "cp_spring")],
    "crossing.locked": [(POD, k + "_locked") for k in ("cp_pin", "cp_rocker", "cp_roller")],
    "crossing.unlocked": [(POD, k) for k in ("cp_pin", "cp_rocker", "cp_roller")],
    "robot": [(FULL, k) for k in ("column_bar", "anti_crush_inserts", "leg_hood_upper", "leg_hood_lower", "body_collar",
                                  "body_fasteners", "battery_pod", "battery_lid", "battery_pack", "tray_boom", "live_wishbone",
                                  "load_cell", "compartment_deck", "fork_rear_cradle", "fork_under_tie", "fork_top_cover",
                                  "fork_cover_fasteners", "fork_bay_cover", "fork_bay_cover_fasteners", "fork_limit_switches",
                                  "fork_hold_rails", "fork_hold_fasteners", "fork_base_rails", "fork_drive",
                                  "pcb_body_mount", "pcb_body_cover", "pcb_body_board",
                                  "pcb_body_heatsinks", "pcb_body_blower",
                                  "pcb_leg_up_mount", "pcb_leg_up_cover", "pcb_leg_up_board",
                                  "pcb_leg_lo_mount", "pcb_leg_lo_cover", "pcb_leg_lo_board",
                                  "wire_harness")],
    "fork.mid": [(FULL, k) for k in ("fork_mid_stage", "fork_t8_nut", "fork_mid_fasteners")],
    "fork.pinion": [(FULL, k) for k in ("fork_pinion_left", "fork_pinion_right")],
    "fork.tines": [(FULL, "fork_tines")],
    "leg.fixed": [(POD, k) for k in ("body_mount", "bearing_bot", "bearing_top", "m8_hardware", "servo_body", "fasteners_fixed")]
                 + [(FULL, "sensors_pod_fixed")],
    "leg.servo": [(POD, k) for k in ("gear_20t", "alum_horn", "servo_spline", "fasteners_gear")],
    "leg.carriage": [(POD, k) for k in ("carriage_pod", "motor_cap", "pinion_cover", "bearing_pinion", "motor_housing",
                                        "gantry_plate", "v_wheels", "fasteners_turn", "screws_cap", "cp_pod_cam")]
                    + [(FULL, k) for k in ("sensors_pod_turn", "sensors_hardware")],
    "leg.climb": [(POD, k) for k in ("motor_shaft", "pinion", "retainer", "screw_pinion")],
    "load": [(FULL, "ref_load")],
}
# forklift 1:2 pinion centres in the robot frame (they turn about their own axis as the mid stage moves)
PINION_CENTRES = {"fork_pinion_left": (148.5, -202.0), "fork_pinion_right": (211.5, -202.0)}

# density classes (g/cm3). PETG prints at 4 walls + 40-50 % gyroid: about 60 % of solid
DENSITY = {"petg": 1.27 * 0.60, "aluminium": 2.70, "steel": 7.85, "delrin": 1.41}
MASS_OVERRIDES_KG = {           # bought parts whose CAD is an envelope, not the real material (ESTIMATES)
    "motor_housing": 0.105,     # 4632-370 worm gear motor (gearbox + can)
    "servo_body": 0.065,        # TD-8125MG
    "fork_drive": 0.42,         # 17HS4401 NEMA 17 (0.28) + T8 lead screw, nut, coupler, bearings
    "battery_pack": PV.BAT_MASS,
    "load_cell": 0.032,         # TAL220 5 kg
    "wire_harness": 0.080,      # 14-wire umbilicals + VBAT + motor/sensor harness (non-printed)
    "pcb_body_heatsinks": 0.048,  # 3x 25x25x10 mm + 1x 40x40x11 mm extruded aluminium heatsinks
    "pcb_body_blower": 0.028,   # 5015 24 V radial blower fan (50 x 50 x 15 mm)
    "ref_load": 0.0,            # the payload is a sim setting, not part of the robot
}
STEEL = re.compile(r"fastener|screw|_hw$|hardware|bearing|shaft|pivot|stop_pin|tnuts|cp_pin|spring|piv_pin|m5_bolts|t8_nut|retainer")
ALUMINIUM = re.compile(r"^rails_|column_bar|gantry_plate|xp_rail|crossings_fixed|fork_base_rails|alum_horn|servo_spline|xp_rotor$")


def material_of(key: str) -> str:
    base = key.replace("_locked", "")
    if base == "v_wheels":                      # Delrin V-wheels (their 625 bearings are small)
        return "delrin"
    if STEEL.search(base):
        return "steel"
    if ALUMINIUM.search(base):
        return "aluminium"
    return "petg"


def viewer_colours() -> dict:
    """{part: (hex, opacity, metalness, roughness)} from the robot view's materials, so the look lives in one place."""
    src = open(os.path.join(ROOT, "sim", "view_robot.py")).read()
    out = {}
    for m in re.finditer(r"(\w+):\s*(?:mat\(|new THREE\.MeshStandardMaterial\(\{\s*color:\s*)0x([0-9a-fA-F]{6})([^)]*)\)", src):
        extra = m.group(3)
        num = lambda key, default: float(g.group(1)) if (g := re.search(key + r":\s*([0-9.]+)", extra)) else default
        out[m.group(1)] = ("#" + m.group(2).lower(), num("opacity", 1.0), num("metalness", 0.0), num("roughness", 0.42))
    out.setdefault("anti_crush_inserts", out.get("anti_crush", ("#f59e0b", 1.0, 0.0, 0.42)))
    for k in ("cp_pin", "cp_rocker", "cp_roller"):
        if k in out:
            out[k + "_locked"] = out[k]
    return out


DEADBOLT_KEYS = ("cp_bracket", "cp_tnuts", "cp_m5_bolts", "cp_piv_pin", "cp_spring", "cp_pin", "cp_rocker", "cp_roller")


def tree_labels() -> dict:
    """{part key: parts-tree row label} from the robot view's TREE / podSpec / crossSpec rows (`{ label: '...', parts: [...] }`).
    Keys written as `sc + '/carriage_pod'` or mapped with `.map(k => key + '/' + k)` lose their scope (H1 / X_b0_lo ...):
    the sim adds the instance name itself."""
    src = open(os.path.join(ROOT, "sim", "view_robot.py")).read()
    src = src[src.index("// ---- parts tree"):src.index("const tree = new PartTree")]
    out = {}
    for m in re.finditer(r"\{\s*label:\s*'([^']+)'[^{}]*?parts:\s*\[([^\]]*)\]", src):
        for key in re.findall(r"'/?([A-Za-z0-9_]+)'", m.group(2)):
            out.setdefault(key, m.group(1))
    if "deadbolt" in out:                                     # crossSpec lists the whole deadbolt as one holder
        for k in DEADBOLT_KEYS:
            out.setdefault(k, out["deadbolt"])
            out.setdefault(k + "_locked", out["deadbolt"])
    return out


def volume_cm3(path: str) -> float:
    m = trimesh.load(path, force="mesh")
    if m.is_volume:
        return abs(m.volume) / 1000.0
    return sum(abs(b.volume) for b in m.split(only_watertight=False)) / 1000.0


def main():
    colours = viewer_colours()
    labels = tree_labels()
    parts, missing = [], []
    for group, items in GROUPS.items():
        for folder, key in items:
            stl = os.path.join(BUILD, folder, key + ".stl")
            glb = os.path.join(BUILD, "full", folder, key + ".glb")
            glb_light = os.path.join(BUILD, "light", folder, key + ".glb")
            if not all(os.path.isfile(f) for f in (stl, glb, glb_light)):
                missing.append(f"{folder}/{key}")
                continue
            mat = material_of(key)
            mass = MASS_OVERRIDES_KG.get(key, volume_cm3(stl) * DENSITY[mat] / 1000.0)
            hexc, opacity, metalness, roughness = colours.get(key, ("#9aa5b4", 1.0, 0.0, 0.42))
            p = {"key": key, "group": group, "mesh": f"full/{folder}/{key}.glb", "mesh_light": f"light/{folder}/{key}.glb",
                 "color": hexc, "opacity": opacity, "metalness": metalness, "roughness": roughness,
                 "material": mat if key not in MASS_OVERRIDES_KG else "bought", "mass_kg": round(mass, 4),
                 "label": labels.get(key, key)}
            if key in PINION_CENTRES:
                p["pivot_mm"] = PINION_CENTRES[key]
            parts.append(p)
    unlabelled = [p["key"] for p in parts if p["label"] == p["key"]]
    if unlabelled:
        print("warning: parts not in the robot view's parts tree (hover shows the key):", ", ".join(unlabelled))
    if missing:
        raise SystemExit("missing meshes (run the builders, then `pixi run light-models`): " + ", ".join(missing))

    def total(groups, keys=None):
        return sum(p["mass_kg"] for p in parts if p["group"] in groups and (keys is None or p["key"] in keys))
    leg = total(("leg.fixed", "leg.servo", "leg.carriage", "leg.climb"))
    body = total(("robot",))
    fork_moving = total(("fork.mid", "fork.pinion", "fork.tines"))
    p = math.pi * 1.5                                   # rack circular pitch, module 1.5
    rig = {
        "units": "mm, kg; z up (rack frame)",
        "generated_by": "cad/export_rig.py",
        "constants": {
            "bay_pitch": 76 * p, "bays": 2, "rail_z_lower": 90.0, "rail_z_upper": 90.0 + 51 * p,
            "shelves_z": [0.0, 173.0, 346.0, 519.0], "climb_max": 535.0, "fork_reach": 240.0, "pick_lift": 10.0,
            "rack_module": 1.5, "rack_pitch": p, "climb_pinion_teeth": 14, "climb_pinion_r": 10.5,
            "swivel_gear_ratio": 2.0, "servo_pivot_mm": [-37.5, 0.0, 0.0], "climb_pivot_mm": [52.5, 0.0, 5.325],
            "pod_to_hub": [[0, -1, 0, 0], [0, 0, -1, -62.475], [1, 0, 0, 0], [0, 0, 0, 1]],
            "lower_leg_mirrored": True,
            "fork_mid_ratio": 0.5, "fork_pinion_r": 8.0,
        },
        "mass": {"leg_kg": round(leg, 3), "robot_without_legs_kg": round(body, 3), "fork_moving_kg": round(fork_moving, 3),
                 "robot_total_kg": round(body + fork_moving + 2 * leg, 3)},
        "parts": parts,
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w") as f:
        json.dump(rig, f, indent=1)
    m = rig["mass"]
    print(f"{len(parts)} parts -> {OUT}")
    print(f"mass estimate: leg {m['leg_kg']} kg x2, body + forklift frame {m['robot_without_legs_kg']} kg, "
          f"fork stages {m['fork_moving_kg']} kg -> robot {m['robot_total_kg']} kg")


if __name__ == "__main__":
    main()
