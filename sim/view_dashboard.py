"""RackLift5 web dashboard - the official documentation of the current robot.

Serves the Option 1 robot views (pod + crossing, legs, body, full robot, forklift compartment, robot + forklift),
the Print & Build Parts catalog (3D STL + ISO A3 2D drawings) and live-reloads when a builder re-exports meshes.
Older design iterations live on the `legacy` git branch.

Usage:
  pixi run dashboard                                    # -> http://127.0.0.1:8860/
  pixi run python sim/view_dashboard.py --port 8860 --no-open
"""

import argparse
import http.server
import importlib.util
import json
import math
import os
import re
import socketserver
import sys
import threading
import time
import urllib.parse
import webbrowser

_BOOT_TAG = int(time.time())

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from view_diagnostics import DIAG_HTML, read_report  # noqa: E402  (sim/ is not a package)
from view_buy_list import BUY_HTML, read_items as read_buy_items, stl_path as buy_stl_path  # noqa: E402
from view_circuit import CIRCUIT_HTML, read_circuit  # noqa: E402
from view_datasheets import DATASHEETS_HTML, datasheet_file, read_datasheets  # noqa: E402
from view_pcb import PCB_HTML, read_boards, board_file  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))
BUILD_DIR = os.path.join(HERE, "build")
MODELS_DIR = os.path.join(ROOT, "models", "components")


STAGES = [
    {
        "id": "robot",
        "step": "01",
        "title": "RackLift5 Robot (current design)",
        "category": "option1",
        "badge": "Current design",
        "viewer_module": "view_robot",
        "cad_files": ["cad/build_forklift_robot_full.py", "cad/build_option1_full.py", "cad/build_option1_crossing.py"],
        "sim_file": "sim/view_robot.py",
        "summary": "The whole robot in its rack: H1/H2 swivel legs with deadbolt cams, column + leg hoods, body, load-cell tray, "
                   "the embedded CNC4759-A two-stage forklift, 2020 rails, 4 crossings with the Center-Presence deadbolt and the 2-bay racks.",
        "notes": "Parts tree: every group and part can be solid, ghosted, hidden or isolated. 0 collisions verified across Home, "
                 "+240 mm fork reach, -45/-90 deg swivels and the Bay 0 -> Bay 1 traverse.",
        "uses": [],
        "used_by": ["pod_detail", "forklift_detail"],
        "mounts": {
            "/meshes_pod/": os.path.join(BUILD_DIR, "meshes_t_slot_option1"),
            "/meshes_full/": os.path.join(BUILD_DIR, "meshes_forklift_robot_full"),
            "/light/": os.path.join(BUILD_DIR, "light"),
        },
    },
    {
        "id": "pod_detail",
        "step": "02",
        "title": "Detail: Swivel Pod on a Crossing",
        "category": "option1",
        "badge": "Detail · exploded",
        "viewer_module": "view_t_slot_option1",
        "cad_files": ["cad/build_t_slot_option1.py", "cad/build_option1_crossing.py"],
        "sim_file": "sim/view_t_slot_option1.py",
        "summary": "One Option 1 swivel pod (M8 spindle, dual 608ZZ, 20T:40T gear, Hall stops) parked on a 17.5-pitch crossing turntable "
                   "with the Center-Presence deadbolt unlocked.",
        "notes": "Exploded view with removal directions for P01..P04, the motor cap and the pinion cover: the assembly reference for the pod.",
        "uses": ["robot"],
        "used_by": [],
        "mounts": {"/meshes/": os.path.join(BUILD_DIR, "meshes_t_slot_option1")},
    },
    {
        "id": "forklift_detail",
        "step": "03",
        "title": "Detail: Objects Compartment Forklift",
        "category": "option1",
        "badge": "Detail · exploded",
        "viewer_module": "view_objects_compartment",
        "cad_files": ["cad/build_objects_compartment.py", "cad/build_option1_body.py"],
        "sim_file": "sim/view_objects_compartment.py",
        "summary": "The 2-stage 1:2 differential reach forklift (R46..R58) on its deck, around the CNC4759-A T8 lead screw kit and the "
                   "17HS4401 NEMA 17 stepper.",
        "notes": "Exploded view and reach animation: the assembly reference for the forklift.",
        "uses": ["robot"],
        "used_by": [],
        "mounts": {"/meshes/": os.path.join(BUILD_DIR, "meshes_objects_compartment")},
    },
]

STAGES.append({
    "id": "facility",
    "step": "04",
    "title": "Facility preview (planned)",
    "category": "option1",
    "badge": "Plan · preview",
    "viewer_module": "view_facility",
    "cad_files": ["cad/export_rig.py", "cad/export_light.py"],
    "sim_file": "sim/view_facility.py",
    "summary": "The planned full system: our 2-bay rack module joined into long continuous lines, stacked in tiers, with one "
               "robot per line running pick-and-place. A preview of the deployment, not built yet; moving robots between lines "
               "is still to be designed.",
    "notes": "Built from robot_rig.json + the light GLBs (sim/web/rig_scene.js, the same transform chain as the C++ sim). "
             "One grid: tiers stacked tight with every vertical rail running on into the tier above; how a robot changes "
             "rows is still to be designed (row-link markers off by default). Shows the "
             "selling point: storage as high as the building allows on a small floor, slots above human reach served by "
             "robots only. Rows, bays, tiers, links and robots adjustable; ?rows=&bays=&tiers=&robots=&tierlinks=&rowlinks=.",
    "uses": ["robot"],
    "used_by": [],
    "mounts": {"/meshes_build/": BUILD_DIR},
})

STAGE_BY_ID = {s["id"]: s for s in STAGES}
_VIEWER_HTML_CACHE = {}


def load_stage_html(stage: dict) -> str:
    sid = stage["id"]
    if sid in _VIEWER_HTML_CACHE:
        return _VIEWER_HTML_CACHE[sid]

    mod_name = stage["viewer_module"]
    mod_path = os.path.join(HERE, f"{mod_name}.py")
    spec = importlib.util.spec_from_file_location(f"_dash_{mod_name}", mod_path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    raw_html = mod.HTML

    prefix = f"/stage/{sid}"
    # Rewrite root-relative STL routes (/meshes/, /meshes_pod/, /meshes_env/, /meshes_body/, /meshes_full/)
    rewritten = re.sub(
        r"""(['"])/(meshes(?:_[a-z]+)?/|light/)""",
        rf"\1{prefix}/\2",
        raw_html,
    )
    rewritten = re.sub(r"(\.stl)(['\"])", rf"\1?v={_BOOT_TAG}\2", rewritten)
    _VIEWER_HTML_CACHE[sid] = rewritten
    return rewritten


def collect_stage_manifest() -> list:
    out = []
    for s in STAGES:
        stls = []
        for mount_url, folder in s["mounts"].items():
            if os.path.isdir(folder):
                for fname in sorted(os.listdir(folder)):
                    low = fname.lower()
                    # print-only supports (tear-off inserts, slicer support previews) never belong in the assembly
                    if any(tag in low for tag in ("tearoff", "tear_off", "_support", "_after_tree", "_after_normal",
                                                  "_before_tree", "_before_normal")):
                        continue
                    if low.endswith(".stl"):
                        stls.append(f"/stage/{s['id']}{mount_url}{fname}?v={_BOOT_TAG}")
        item = {k: v for k, v in s.items() if k not in ("mounts", "viewer_module")}
        item["stl_count"] = len(stls)
        item["stl_urls"] = stls
        out.append(item)
    return out


PRINT_PARTS_CATALOG = [
    # 1. Forklift Objects Compartment (R46A, R46B, R47..R58, Batch B01)
    {"id": "R46A", "mark": "R46A-B01", "group": "forklift", "process": "3D PRINT (FDM)", "qty": "1", "color": "#26A69A",
     "name": "Front Forklift Sloped Deck, Skid Channels & 7mm Stop Wall",
     "material": "PETG · 0.2mm · 4 walls · 40% gyroid",
     "bed_cfg": "Flat 0° on 220×220 Bed (186.5×181.5 mm · 33.5×38.5 mm spare)",
     "notes": "Split at Y=-245.0 mm stop wall so it prints flat & straight on 220x220 bed! Lowered 178.60 mm skid channels + 2x tenon mortises + 2x M3 wall bores.",
     "rel_path": "models/components/objects_compartment/R46A_forklift_deck_B01.stl"},
    {"id": "R46B", "mark": "R46B-B01", "group": "forklift", "process": "3D PRINT (FDM)", "qty": "1", "color": "#0D9488",
     "name": "Bolt-On Rear 17HS4401 Motor, KP08 & Rack-Tail Housing",
     "material": "PETG · 0.2mm · 4 walls · 40% gyroid",
     "bed_cfg": "Flat 0° on 220×220 Bed (104.8×96.9 mm · 115×123 mm spare)",
     "notes": "Split at Y=-245.0 mm stop wall; triple-clamped to R46A via 2x alignment shear tenons + 2x M3x14 wall bolts + R56 top lid bridge + R53 bottom tie plate.",
     "rel_path": "models/components/objects_compartment/R46B_fork_rear_cradle_B01.stl"},
    {"id": "R47", "mark": "R47-B01", "group": "forklift", "process": "3D PRINT (FDM)", "qty": "1", "color": "#00897B",
     "name": "Fixed Base Guide Rail + Solid Rack (Left)",
     "material": "PETG · 0.2mm · 4 walls · 40% gyroid",
     "notes": "Full-length solid MOD=1.0 rack seated flush on R46A sewer ceiling + 2x M2x14 & 4x M2x4 anchors.",
     "rel_path": "models/components/objects_compartment/R47_rail_left_B01.stl"},
    {"id": "R48", "mark": "R48-B01", "group": "forklift", "process": "3D PRINT (FDM)", "qty": "1", "color": "#1B5E20",
     "name": "Fixed Base Guide Rail + Solid Rack (Right)",
     "material": "PETG · 0.2mm · 4 walls · 40% gyroid",
     "notes": "Mirrored right full-length guide track & solid MOD=1.0 fixed rack.",
     "rel_path": "models/components/objects_compartment/R48_rail_right_B01.stl"},
    {"id": "R50", "mark": "R50-B01", "group": "forklift", "process": "3D PRINT (FDM)", "qty": "1", "color": "#43A047",
     "name": "Stage-1 55° MGN Linear-Rail H-Carriage (+120 mm)",
     "material": "PETG · 0.15mm · 5 walls · 100% infill · -0.15mm E-foot",
     "notes": "Closed double-chord box bridge (sewer 174.35 + top 188.35) & 55° MGN T-rail; rub dry PTFE/wax.",
     "rel_path": "models/components/objects_compartment/R50_stage1_carriage_B01.stl"},
    {"id": "R51", "mark": "R51-B01", "group": "forklift", "process": "3D PRINT (FDM)", "qty": "1", "color": "#F97316",
     "name": "Stage-2 Fork Tine + 55° MGN Carriage & Tail Hook (L)",
     "material": "PETG · 0.15mm · 5 walls · 100% infill · -0.15mm E-foot",
     "bed_cfg": "★ Rotate 45° Diagonal on 220×220 Bed (200.6×200.6 mm · 1-Piece No Split!)",
     "notes": "272.0 x 11.75 mm blade fits 220x220 bed as 1 solid piece when rotated 45° diagonally (19.4 mm spare margin; print L+R side-by-side in 1 job!).",
     "rel_path": "models/components/objects_compartment/R51_fork_tine_left_B01.stl"},
    {"id": "R52", "mark": "R52-B01", "group": "forklift", "process": "3D PRINT (FDM)", "qty": "1", "color": "#EA580C",
     "name": "Stage-2 Fork Tine + 55° MGN Carriage & Tail Hook (R)",
     "material": "PETG · 0.15mm · 5 walls · 100% infill · -0.15mm E-foot",
     "bed_cfg": "★ Rotate 45° Diagonal on 220×220 Bed (200.6×200.6 mm · 1-Piece No Split!)",
     "notes": "272.0 x 11.75 mm mirrored right blade fits 220x220 bed at 45° diagonal alongside R51-B01 with zero splice joint!",
     "rel_path": "models/components/objects_compartment/R52_fork_tine_right_B01.stl"},
    {"id": "R53", "mark": "R53-B01", "group": "forklift", "process": "3D PRINT (FDM)", "qty": "1", "color": "#2E7D32",
     "name": "Removable Under-Tray Rear Cantilever Tie Plate",
     "material": "PETG · 0.2mm · 4 walls · 40% gyroid",
     "notes": "Bottom flange bridge across Y=-245 seam (66.0x79.35 mm): extends 36.5 mm deep under blue R44 tray pad w/ 4x identical collinear M3x14 screws + 2x M5 KP08 bolts at X=159 & 201.",
     "rel_path": "models/components/objects_compartment/R53_under_tie_B01.stl"},
    {"id": "R54", "mark": "R54", "group": "forklift", "process": "3D PRINT (FDM)", "qty": "1", "color": "#EAB308",
     "name": "16T MOD=1.0 Spur Pinion (Left, F683ZZ Hub)",
     "material": "PETG · 0.15-0.2mm · 100% infill",
     "notes": "Press-fit 1x F683ZZ bearing; 1:2 differential gear meshing R47 & R51.",
     "rel_path": "models/components/objects_compartment/R54_pinion_left_B01.stl"},
    {"id": "R55", "mark": "R55", "group": "forklift", "process": "3D PRINT (FDM)", "qty": "1", "color": "#CA8A04",
     "name": "16T MOD=1.0 Spur Pinion (Right, F683ZZ Hub)",
     "material": "PETG · 0.15-0.2mm · 100% infill",
     "notes": "Press-fit 1x F683ZZ bearing; 1:2 differential gear meshing R48 & R52.",
     "rel_path": "models/components/objects_compartment/R55_pinion_right_B01.stl"},
    {"id": "R56", "mark": "R56-B01", "group": "forklift", "process": "3D PRINT (FDM)", "qty": "1", "color": "#0E7490",
     "name": "Screwed Top Motor & Fork-Tail Enclosure + Seam Bridge Lid",
     "material": "PETG · 0.2mm · 4 walls · 40% gyroid",
     "notes": "Top flange bridge across Y=-245 seam (104.8x100.9 mm): bolts to R46B (6x M3x10) & R46A stop wall (2x M3x10 at Y=-241.5).",
     "rel_path": "models/components/objects_compartment/R56_fork_top_cover_B01.stl"},
    {"id": "R57", "mark": "R57-B01", "group": "forklift", "process": "3D PRINT (FDM)", "qty": "2 (L+R)", "color": "#6366F1",
     "name": "Screwed 55° MGN/T-Slot Linear Hold-Down Guide Rails",
     "material": "PETG · 0.15mm · 5 walls · 100% infill · -0.15mm E-foot",
     "notes": "5x M2x14/side bolt through R47/R48 into R46+R44 locking R50 MGN wings below 192 mm crate (0.8 mm side walls).",
     "rel_path": "models/components/objects_compartment/R57_hold_rail_left_B01.stl"},
    {"id": "R58", "mark": "R58-B01", "group": "forklift", "process": "3D PRINT (FDM)", "qty": "1", "color": "#0284C7",
     "name": "1-Piece Center-Bay Overhead Shroud + Integrated 688ZZ Arch & Full Front L-Apron",
     "material": "PETG · 0.2mm · 4 walls · 100% infill",
     "notes": "Combines center shroud, front 688ZZ bearing saddle, and full front L-shaped apron wall down to Z=168.00 mm (clamped by 4x M2x14 top corner screws + 2x M3x10 horizontal front screws into R44-FK).",
     "rel_path": "models/components/objects_compartment/R58_fork_bay_cover_B01.stl"},

    # 2. Option 1 Robot Body, Boom, Load Base & Column Plugs
    {"id": "R44-FK", "mark": "R44 (Forklift)", "group": "body", "process": "3D PRINT (FDM)", "qty": "1", "color": "#0EA5E9",
     "name": "Printed Tray Base (Sewer Duct, T8 Trench & Bolt Bores)",
     "material": "PETG · 0.2mm · 4 walls · 40% gyroid",
     "notes": "USE THIS R44 FOR FORKLIFT BUILD: includes sewer duct (Z=174.0), pylon slots & R46/R47/R53 bores.",
     "rel_path": "models/components/objects_compartment/R44_forklift_tray_deck_B01.stl"},
    {"id": "R40", "mark": "R40", "group": "body", "process": "3D PRINT (FDM)", "qty": "1", "color": "#1F7A4D",
     "name": "Body Column Collar",
     "material": "PETG · 0.2mm · 4 walls · 40% gyroid",
     "notes": "Clamps 40x25 column; 11 mm access bores over lower pod bolts.",
     "rel_path": "models/components/option1_body/opt1_body_column_collar_R40.stl"},
    {"id": "R41", "mark": "R41", "group": "body", "process": "3D PRINT (FDM)", "qty": "1", "color": "#4CAF50",
     "name": "Tray Boom (Column -> TAL220 Load Cell)",
     "material": "PETG · 0.2mm · 4 walls · 40% gyroid",
     "notes": "Fixed cantilever arm supporting the TAL220 load cell.",
     "rel_path": "models/components/option1_body/opt1_body_tray_boom_R41.stl"},
    {"id": "R42", "mark": "R42", "group": "body", "process": "3D PRINT (FDM)", "qty": "1", "color": "#66BB6A",
     "name": "Battery / Electronics Counterweight Pod",
     "material": "PETG · 0.2mm · 3-4 walls · 25% gyroid",
     "notes": "Mounts opposite tray on 40x25 column collar.",
     "rel_path": "models/components/option1_body/opt1_body_battery_pod_R42.stl"},
    {"id": "R43", "mark": "R43", "group": "body", "process": "3D PRINT (FDM)", "qty": "1", "color": "#388E3C",
     "name": "Battery Pod Lid",
     "material": "PETG · 0.2mm · 3 walls · 25% gyroid",
     "notes": "Top cover for R42 electronics/battery box.",
     "rel_path": "models/components/option1_body/opt1_body_battery_lid_R43.stl"},
    {"id": "R45", "mark": "R45", "group": "body", "process": "3D PRINT (FDM)", "qty": "1", "color": "#2E6B47",
     "name": "Live Wishbone (TAL220 -> R44 Tray)",
     "material": "PETG · 0.2mm · 4 walls · 50% gyroid",
     "notes": "Transfers live tray & forklift weight onto TAL220 load cell.",
     "rel_path": "models/components/option1_body/opt1_body_live_wishbone_R45.stl"},
    {"id": "P07", "mark": "P07-B01", "group": "body", "process": "3D PRINT (FDM)", "qty": "2", "color": "#F29429",
     "name": "Column Anti-Crush Plug (End Inserts)",
     "material": "PETG · 0.2mm · 4 walls · 50% gyroid",
     "notes": "Fits top & bottom inside 40x25x2 alu column to stop M4 bolt crushing.",
     "rel_path": "models/components/option1_dual_legs/opt1_column_anticrush_plug.stl"},
    {"id": "P07B", "mark": "P07B", "group": "body", "process": "3D PRINT (FDM)", "qty": "1", "color": "#F59E0B",
     "name": "Mid-Column Collar Anti-Crush Plug",
     "material": "PETG · 0.2mm · 4 walls · 50% gyroid",
     "notes": "Mid-column insert inside R40 collar bolt zone.",
     "rel_path": "models/components/option1_body/opt1_body_anticrush_plug_P07B.stl"},

    # 3. Dual Swivel Pods (P01..P08, Print 2x per robot)
    {"id": "P01", "mark": "P01-B01", "group": "pod", "process": "3D PRINT (FDM)", "qty": "2", "color": "#2E8EE6",
     "name": "Swivel Carriage Pod (40T gear is now P11)",
     "material": "PETG · 0.2mm · 4 walls · 40% gyroid · Tree supports · 5 mm brim",
     "notes": "Print deck-down with a brim; flat-sided can clamp. Open Ø22.2 mm bottom 608ZZ bore (Z=3..16) retained by P01-RET ring. 4 posts carry P11.",
     "rel_path": "models/components/t_slot_option1/opt1_carriage_pod_40t.stl"},
    {"id": "P11", "mark": "P11-B01", "group": "pod", "process": "3D PRINT (FDM)", "qty": "2", "color": "#D97706",
     "name": "40T Swivel Gear (separate print)",
     "material": "PETG · 0.2mm · 4 walls · 40% gyroid · 5 mm brim · no supports",
     "notes": "Print flat (engraved face up). Slides over the P01 tower onto 4 posts; 4x M3 x 10 PT pan head (H20), heads sunk in the gear.",
     "rel_path": "models/components/t_slot_option1/P11_40t_swivel_gear.stl"},
    {"id": "P01-RET", "mark": "P01-RET", "group": "pod", "process": "3D PRINT (FDM)", "qty": "2", "color": "#38BDF8",
     "name": "Bottom 608ZZ Retaining & Sealing Ring (Ø21.8 × Ø14.0 × 5.9 mm)",
     "material": "PETG · 0.2mm · 100% infill (~4 min print)",
     "notes": "Drops into P01 bottom bore (Z=3.05..8.95) under 608ZZ; clamped by MT0134 plate, clears bottom M4 screw + Ø12 washer.",
     "rel_path": "models/components/t_slot_option1/opt1_bot_bearing_retainer.stl"},
    {"id": "P02", "mark": "P02-B01", "group": "pod", "process": "3D PRINT (FDM)", "qty": "2", "color": "#1B4A99",
     "name": "Motor Can Cap (Removable +Y)",
     "material": "PETG · 0.2mm · 4 walls · 40% gyroid",
     "notes": "Print on the flat back face, brim on. Bolts to P01 with 4x M3 screws; removable to insert 4632-370 motor.",
     "rel_path": "models/components/t_slot_option1/opt1_motor_cap.stl"},
    {"id": "P03", "mark": "P03-B01", "group": "pod", "process": "3D PRINT (FDM)", "qty": "2", "color": "#8FD0FF",
     "name": "Pinion Cover (623ZZ Outboard Housing)",
     "material": "PETG · 0.2mm · 4 walls · 40% gyroid",
     "notes": "Pulls off -Y for climber pinion service (3x M3 screws).",
     "rel_path": "models/components/t_slot_option1/opt1_pinion_cover.stl"},
    {"id": "P04", "mark": "P04-B01", "group": "pod", "process": "3D PRINT (FDM)", "qty": "2", "color": "#33B873",
     "name": "Fixed Body Mount (Servo Cage + Top M8 Boss)",
     "material": "PETG · 0.2mm · 4 walls · 40% gyroid",
     "notes": "Bolts to MT0134 gantry plate & column; houses TD-8125MG servo.",
     "rel_path": "models/components/t_slot_option1/opt1_body_mount.stl"},
    {"id": "P04-AX1", "mark": "P04-AX1", "group": "pod", "process": "LATHE (STEEL)", "qty": "2", "color": "#94A3B8",
     "name": "Common Swivel Axle Rod (Ø8 × 69 mm, 2× M4×10 Tapped Ends)",
     "material": "Bright Mild / Silver Steel · Ø8.00 mm (h8) · Lathe-cut + both ends drilled & tapped M4 × 10 mm",
     "notes": "Single coaxial shaft through P04 + both 608ZZ bearings; locked with 2× M4×10 SHCS + washers.",
     "rel_path": "models/components/t_slot_option1/P04-AX1_axle_rod.stl"},
    {"id": "P04-SP1", "mark": "P04-SP1", "group": "pod", "process": "LATHE / 3D PRINT", "qty": "2", "color": "#CBD5E1",
     "name": "Swivel Axle Bottom Spacer (Ø12 OD × Ø8.10 ID × 12.0 mm)",
     "material": "Alu / Brass (Lathe) or PETG 100% infill · Z = 16.0..28.0 mm",
     "notes": "Slips onto P04-AX1 between bottom 608ZZ inner race and P04 lower cap.",
     "rel_path": "models/components/t_slot_option1/P04-SP1_axle_spacer_bot.stl"},
    {"id": "P04-SP2", "mark": "P04-SP2", "group": "pod", "process": "LATHE / 3D PRINT", "qty": "2", "color": "#CBD5E1",
     "name": "Swivel Axle Middle Spacer (Ø12 OD × Ø8.10 ID × 4.5 mm)",
     "material": "Alu / Brass (Lathe) or PETG 100% infill · Z = 59.5..64.0 mm",
     "notes": "Slips onto P04-AX1 between P04 axle column top and upper 608ZZ inner race; trim for snug stack.",
     "rel_path": "models/components/t_slot_option1/P04-SP2_axle_spacer_mid.stl"},
    {"id": "P04-SP3", "mark": "P04-SP3", "group": "pod", "process": "LATHE / 3D PRINT", "qty": "2", "color": "#CBD5E1",
     "name": "Swivel Axle Top Spacer (Ø12 OD × Ø8.10 ID × 1.5 mm)",
     "material": "Alu / Brass (Lathe) or PETG 100% infill · Z = 71.0..72.5 mm",
     "notes": "Slips onto P04-AX1 between upper 608ZZ inner race and P04 top boss.",
     "rel_path": "models/components/t_slot_option1/P04-SP3_axle_spacer_top.stl"},
    {"id": "P05", "mark": "P05", "group": "pod", "process": "3D PRINT (FDM)", "qty": "2", "color": "#F59E0B",
     "name": "20T Swivel Servo Gear",
     "material": "PETG / Nylon · 0.15mm · 100% infill",
     "notes": "2:1 torque reduction driving P01 40T ring gear.",
     "rel_path": "models/components/t_slot_option1/opt1_20t_servo_gear.stl"},
    {"id": "P06", "mark": "P06", "group": "pod", "process": "3D PRINT (FDM)", "qty": "2", "color": "#EB7A24",
     "name": "14T Climb Pinion Gear",
     "material": "PETG / Nylon · 0.15mm · 100% infill",
     "notes": "Fits 6 mm D-shaft on 4632-370 climber motor.",
     "rel_path": "models/components/t_slot_option1/opt1_pinion_14t.stl"},
    {"id": "RET", "mark": "Unmarked", "group": "pod", "process": "3D PRINT (FDM)", "qty": "2", "color": "#64748B",
     "name": "Pinion Shaft Retainer Collar",
     "material": "PETG · 0.15mm · 100% infill",
     "notes": "Too small to mark (10x10x2.5 mm); store in labelled batch bag.",
     "rel_path": "models/components/t_slot_option1/opt1_shaft_retainer.stl"},
    {"id": "P08", "mark": "P08", "group": "pod", "process": "3D PRINT (FDM)", "qty": "2", "color": "#06B6D4",
     "name": "Crossing 49E Hall Sensor Dual-Fang Bracket",
     "material": "PETG · 0.15-0.2mm · 4 walls",
     "notes": "Clamps onto MT0134 corner slot; its tip (cut back 1.6 mm, M2 pilot hole) carries the P08 sensor PCB with the 2x 49E. P09 (printed A3144 bridge) is retired: the P09 sensor PCB replaced it (PCB page).",
     "rel_path": "models/components/option1_dual_legs/opt1_crossing_sensor_bracket.stl"},

    # 4. Protective Leg Hoods & Rail Crossing Parts
    {"id": "P10-UP", "mark": "P10-UP", "group": "hoods", "process": "3D PRINT (FDM)", "qty": "1", "color": "#A855F7",
     "name": "Upper Leg Protective Hood",
     "material": "PETG · 0.2mm · 3 walls · 25% gyroid",
     "notes": "Shrouds upper leg mechanism against rack debris.",
     "rel_path": "models/components/option1_full/opt1_P10_UP_leg_hood.stl"},
    {"id": "P10-LO", "mark": "P10-LO", "group": "hoods", "process": "3D PRINT (FDM)", "qty": "1", "color": "#9333EA",
     "name": "Lower Leg Protective Hood",
     "material": "PETG · 0.2mm · 3 walls · 25% gyroid",
     "notes": "Shrouds lower leg mechanism.",
     "rel_path": "models/components/option1_full/opt1_P10_LO_leg_hood.stl"},
    # 4b. Fitted PCB Enclosures & Vented Protective Lids (Zone A / C / D)
    {"id": "R60", "mark": "R60", "group": "body", "process": "3D PRINT (FDM)", "qty": "1", "color": "#33B873",
     "name": "Body PCB Cooling Enclosure + 5015 Blower Bracket + Wire Guides (Zone A)",
     "material": "PETG · 0.2mm · 4 walls · 35% gyroid",
     "notes": "16 mm rear cooling plenum for 4x heatsinks + integrated -X 5015 blower mount + 9x +X exhaust louvers + external umbilical guides. Reuses 6x existing R40/R41 M4 bolts.",
     "rel_path": "sim/build/meshes_forklift_robot_full/pcb_body_mount.stl"},
    {"id": "R61", "mark": "R61", "group": "body", "process": "3D PRINT (FDM)", "qty": "1", "color": "#22C55E",
     "name": "Body PCB Vented Protective Lid (Zone A)",
     "material": "PETG · 0.2mm · 3 walls · 30% gyroid",
     "notes": "Finger-safe dot-vented cover with 25 mm mated JST-XH headroom; clamped by the same 4x M3 corner screws as body_board REV O6.",
     "rel_path": "sim/build/meshes_forklift_robot_full/pcb_body_cover.stl"},
    {"id": "P12-UP", "mark": "P12-UP", "group": "hoods", "process": "3D PRINT (FDM)", "qty": "1", "color": "#2E8EE6",
     "name": "H1 Upper Leg Hub Enclosure + Umbilical Guide (Zone D)",
     "material": "PETG · 0.2mm · 3 walls · 30% gyroid",
     "notes": "Bolts to P10-UP side flanges via 4x M3x12 screws + captive hex nuts; houses 1-layer leg_hub REV D.",
     "rel_path": "sim/build/meshes_forklift_robot_full/pcb_leg_up_mount.stl"},
    {"id": "P13-UP", "mark": "P13-UP", "group": "hoods", "process": "3D PRINT (FDM)", "qty": "1", "color": "#3B82F6",
     "name": "H1 Upper Leg Hub Vented Protective Lid (Zone D)",
     "material": "PETG · 0.2mm · 3 walls · 30% gyroid",
     "notes": "23 mm mated JST-XH headroom; clamped by the same 4x M3 corner screws as H1 leg_hub.",
     "rel_path": "sim/build/meshes_forklift_robot_full/pcb_leg_up_cover.stl"},
    {"id": "P12-LO", "mark": "P12-LO", "group": "hoods", "process": "3D PRINT (FDM)", "qty": "1", "color": "#2E8EE6",
     "name": "H2 Lower Leg Hub Enclosure + Umbilical Guide (Zone C)",
     "material": "PETG · 0.2mm · 3 walls · 30% gyroid",
     "notes": "Bolts to P10-LO side flanges via 4x M3x12 screws + captive hex nuts; houses 1-layer leg_hub REV D.",
     "rel_path": "sim/build/meshes_forklift_robot_full/pcb_leg_lo_mount.stl"},
    {"id": "P13-LO", "mark": "P13-LO", "group": "hoods", "process": "3D PRINT (FDM)", "qty": "1", "color": "#3B82F6",
     "name": "H2 Lower Leg Hub Vented Protective Lid (Zone C)",
     "material": "PETG · 0.2mm · 3 walls · 30% gyroid",
     "notes": "23 mm mated JST-XH headroom; clamped by the same 4x M3 corner screws as H2 leg_hub.",
     "rel_path": "sim/build/meshes_forklift_robot_full/pcb_leg_lo_cover.stl"},
    {"id": "XP-ROT", "mark": "Crossing Rotor", "group": "hoods", "process": "CNC / 3D PRINT", "qty": "1/crossing", "color": "#A8B2C0",
     "name": "Turntable Rotor Disc",
     "material": "6061-T6 Alu (CNC) or PETG · 4 walls · 50%",
     "notes": "Preloaded 608ZZ duplex turntable rotor at rail crossings.",
     "rel_path": "models/components/t_slot_option1_crossing/xp_rotor.stl"},
    {"id": "XP-RCK", "mark": "Crossing Rack", "group": "hoods", "process": "CNC / 3D PRINT", "qty": "1/crossing", "color": "#F59E0B",
     "name": "Turntable Movable Rack Segment",
     "material": "PETG 100% or Delrin CNC",
     "notes": "Rotating tooth segment bridging vertical <-> horizontal rail crossing.",
     "rel_path": "models/components/t_slot_option1_crossing/xp_rack.stl"},
    {"id": "FX-BKT", "mark": "Crossing Bracket", "group": "hoods", "process": "CNC / 3D PRINT", "qty": "1/crossing", "color": "#7C8A9C",
     "name": "Fixed Crossing Bracket (w/ 0° & 90° Deadbolt Holes)",
     "material": "6061-T6 Alu (CNC/Laser) or PETG · 4 walls · 50%",
     "notes": "Links vertical & horizontal 2020 rails (96x96x10 mm) + twin Ø5.4 mm deadbolt holes at (+36,0) & (0,+36).",
     "rel_path": "models/components/t_slot_option1_crossing/fx_bracket.stl"},
    {"id": "XP-LBK", "mark": "Deadbolt Guide", "group": "hoods", "process": "3D PRINT", "qty": "1/crossing", "color": "#06B6D4",
     "name": "Crossing Center-Presence Deadbolt Guide & Anti-Wobble Bracket",
     "material": "PETG · 4 walls · 50% gyroid",
     "notes": "Bolts to xp_rail bottom T-slot (2x M5 T-nuts); guides Ø5 mm steel deadbolt pin & braces 8 mm seesaw rocker.",
     "rel_path": "models/components/t_slot_option1_crossing/cp_bracket.stl"},
    {"id": "XP-LRC", "mark": "Deadbolt Rocker", "group": "hoods", "process": "3D PRINT", "qty": "1/crossing", "color": "#22C55E",
     "name": "Crossing Center-Presence Seesaw Rocker Lever (1:1.33)",
     "material": "PETG · 4 walls · 100% infill",
     "notes": "8 mm gusseted seesaw on Ø3 mm steel pivot + 683ZZ mini roller; lifts Ø5 mm steel pin when pod parks at (0,0).",
     "rel_path": "models/components/t_slot_option1_crossing/cp_rocker.stl"},
    {"id": "XP-LCM", "mark": "Pod Trigger Cam", "group": "hoods", "process": "3D PRINT", "qty": "1/pod", "color": "#F59E0B",
     "name": "Pod Center-Presence Deadbolt Trigger Cam (20° Ramps)",
     "material": "PETG · 4 walls · 50% gyroid",
     "notes": "Bolts to MT0134 gantry plate -Y edge (2x M5); depresses XP-LRC roller 4.2 mm at (0,0) for zero-motor unlock.",
     "rel_path": "models/components/t_slot_option1_crossing/cp_pod_cam.stl"},

    # 5. Machined Metal / Lathe & Shop-Cut Stock Parts (2D Drawings + 3D STL Previews)
    {"id": "M01", "mark": "M01 (Lathe)", "group": "metal", "process": "LATHE TURNING", "qty": "2", "color": "#94A3B8",
     "name": "Common Swivel Axle (Bright Mild / Silver Steel)",
     "material": "Bright Mild / Silver Steel (NO hardened rod)",
     "notes": "Face square 69.0 mm; drill Ø3.3 x 12 & tap M4 x 10 both ends.",
     "rel_path": "models/components/metal_shop/M01_swivel_axle.stl"},
    {"id": "M02", "mark": "M02 (Lathe)", "group": "metal", "process": "LATHE TURNING", "qty": "2", "color": "#64748B",
     "name": "Bottom Bearing Steel Axle Spacer Tube",
     "material": "Steel Tube Ø12 OD x Ø8.2 ID",
     "notes": "Part off & face ends flat/square to 12.00 mm.",
     "rel_path": "models/components/metal_shop/M02_axle_spacer_bottom.stl"},
    {"id": "M03", "mark": "M03 (Lathe)", "group": "metal", "process": "LATHE TURNING", "qty": "2", "color": "#475569",
     "name": "Top Bearing Trim-to-Snug Steel Spacer",
     "material": "Steel Tube Ø12 OD x Ø8.2 ID",
     "notes": "Cut ~4.50 mm; lap/trim on assembly for snug 608ZZ preload.",
     "rel_path": "models/components/metal_shop/M03_axle_spacer_top.stl"},
    {"id": "M04", "mark": "M04 (Lathe)", "group": "metal", "process": "LATHE TURNING", "qty": "2", "color": "#334155",
     "name": "Axle Boss Steel Washer Spacer",
     "material": "Steel Tube Ø12 OD x Ø8.2 ID",
     "notes": "Thin 1.50 mm faced steel ring spacer.",
     "rel_path": "models/components/metal_shop/M04_axle_boss_spacer.stl"},
    {"id": "M11", "mark": "M11 (Lathe)", "group": "metal", "process": "LATHE TURNING", "qty": "1/crossing", "color": "#64748B",
     "name": "608ZZ Duplex Crossing Pivot Bearing Housing",
     "material": "6061-T6 Alu Bar Ø45 mm",
     "notes": "Spigot Ø27 g6 x 9.5; twin Ø22 H7 x 7 bearing seats; 4x Ø4.5 on 36 PCD.",
     "rel_path": "models/components/t_slot_option1_crossing/fx_pivot_housing.stl"},
    {"id": "M13", "mark": "M13 (Lathe)", "group": "metal", "process": "LATHE TURNING", "qty": "1/crossing", "color": "#475569",
     "name": "Crossing Axle Front Bearing Steel Spacer (2.5 mm)",
     "material": "Steel Tube Ø12 OD x Ø8.2 ID",
     "notes": "Faced square 2.50 mm steel tube spacer in M11 pivot stack.",
     "rel_path": "models/components/metal_shop/M13_crossing_front_spacer.stl"},
    {"id": "M14", "mark": "M14 (Lathe)", "group": "metal", "process": "LATHE TURNING", "qty": "1/crossing", "color": "#64748B",
     "name": "Crossing Inner-Race Preload Spacer (7.95 mm)",
     "material": "Steel Tube Ø12 OD x Ø8.2 ID (Faces Ground)",
     "notes": "Ground 0.05 mm shorter than M11 housing shoulder for 608ZZ preload.",
     "rel_path": "models/components/metal_shop/M14_crossing_preload_spacer.stl"},
    {"id": "M15", "mark": "M15 (Lathe)", "group": "metal", "process": "LATHE TURNING", "qty": "1/crossing", "color": "#334155",
     "name": "Crossing Rear Preload Steel Collar (2.0 mm)",
     "material": "Steel Tube Ø12 OD x Ø8.2 ID",
     "notes": "Faced square 2.00 mm rear collar under DIN 6796 disc spring.",
     "rel_path": "models/components/metal_shop/M15_crossing_preload_collar.stl"},
    {"id": "M16", "mark": "M16 (Shop Cut)", "group": "metal", "process": "SHOP CUT / DRILL", "qty": "1/crossing", "color": "#94A3B8",
     "name": "Crossing M5 Stop-Pin Steel Sleeve (20.0 mm)",
     "material": "Steel Tube Ø10 OD x Ø5.2 ID",
     "notes": "Cut square 20.0 mm; runs on M5 x 25 stop pin inside FX-BKT slot.",
     "rel_path": "models/components/metal_shop/M16_crossing_stop_pin_sleeve.stl"},
    {"id": "M17", "mark": "M17 (Lathe/Cut)", "group": "metal", "process": "LATHE TURNING", "qty": "1/crossing", "color": "#E2E8F0",
     "name": "Crossing Center-Presence Steel Deadbolt Pin (Ø5 x 12.5 mm)",
     "material": "Hardened Steel / Silver Steel Ø5 mm + Ø7.6 Lift Collar",
     "notes": "Drops 5.0 mm into FX-BKT 0°/90° holes (>80 kg CW/CCW shear lock); lifted by XP-LRC seesaw.",
     "rel_path": "models/components/t_slot_option1_crossing/cp_pin.stl"},
    {"id": "M-T8", "mark": "CNC4759-A Cut", "group": "metal", "process": "SHOP CUT / DRILL", "qty": "1", "color": "#CBD5E1",
     "name": "304SS T8 Lead Screw (Trimmed to ~202 mm)",
     "material": "304 Stainless Steel (from 500 mm kit)",
     "notes": "Cut 500 mm screw -> 202.0 mm; chamfer cut end for 688ZZ bearing.",
     "rel_path": "models/components/metal_shop/M-T8_lead_screw_202mm.stl"},
    {"id": "M-ROD", "mark": "MT0092 Cut", "group": "metal", "process": "SHOP CUT / DRILL", "qty": "2", "color": "#9CA3AF",
     "name": "Hardened Smooth Shafts (2 x 165 mm, Optional)",
     "material": "Case-Hardened Steel (Abrasive Cutoff ONLY)",
     "notes": "DO NOT tap/thread hardened MT0092 rod; cut with abrasive wheel.",
     "rel_path": "models/components/metal_shop/M-ROD_smooth_shaft_165mm.stl"},
    {"id": "M-COL", "mark": "Column 276 mm", "group": "metal", "process": "SHOP CUT / DRILL", "qty": "1", "color": "#94A3B8",
     "name": "40 x 25 x 2 mm Hollow Alu Spine Column",
     "material": "6063-T5 / 6061 Aluminum 40x25x2 mm",
     "notes": "Cut square 276.0 mm; drill M4/M5 patterns for H1/H2 pods & R40 collar.",
     "rel_path": "models/components/metal_shop/M-COL_spine_column_276mm.stl"},

    # 6. Fixed 2020 V-Slot Rails & Bed-Split In-Slot MOD=1.5 Racks (2-Bay Forklift Frame)
    {"id": "XP-RAIL", "mark": "Crossing 2020", "group": "rails", "process": "SHOP CUT / DRILL", "qty": "1/crossing", "color": "#94A3B8",
     "name": "2020 V-Slot Rail Segment on Turntable Crossing",
     "material": "2020 Anodized Aluminium V-Slot · Cut 168.65 mm",
     "notes": "Bolts to XP-ROT disc (2x M5x10 + T-nuts); 1.0 mm clearance gap each end.",
     "rel_path": "models/components/t_slot_option1_crossing/xp_rail.stl"},
    {"id": "RK-VMB", "mark": "RK-VMB", "group": "rails", "process": "3D PRINT (FDM)", "qty": "2", "color": "#F59E0B",
     "name": "In-Slot Rack: Vertical Middle Bridge (69.69 mm)",
     "material": "PETG · 0.12-0.15mm · 100% infill · Flat teeth +Z",
     "notes": "Slides between lower (Z=90) and upper (Z=330.3) crossings (10.4x5.0 mm).",
     "rel_path": "models/components/option1_rails/RK_VMB_vert_mid_rack.stl"},
    {"id": "RK-VUP-1", "mark": "RK-VUP-1", "group": "rails", "process": "3D PRINT (FDM)", "qty": "2", "color": "#F97316",
     "name": "In-Slot Rack: Vertical Climb Start (169.05 mm)",
     "material": "PETG · 0.12-0.15mm · 100% infill · Flat teeth +Z",
     "notes": "Bottom climb strip starting 1.0 mm above upper crossing; mates into RK-VUP-2.",
     "rel_path": "models/components/option1_rails/RK_VUP_1_climb_bot.stl"},
    {"id": "RK-VUP-2", "mark": "RK-VUP-2", "group": "rails", "process": "3D PRINT (FDM)", "qty": "4", "color": "#EA580C",
     "name": "In-Slot Rack: Vertical Climb 36P Mid Strip (169.45 mm)",
     "material": "PETG · 0.12-0.15mm · 100% infill · Flat teeth +Z",
     "notes": "Repeating 36-pitch middle section: print 4x (2x stacked end-to-end per mast).",
     "rel_path": "models/components/option1_rails/RK_VUP_2_climb_mid_36p.stl"},
    {"id": "RK-VUP-3", "mark": "RK-VUP-3", "group": "rails", "process": "3D PRINT (FDM)", "qty": "2", "color": "#C2410C",
     "name": "In-Slot Rack: Vertical Climb Top Cap (155.81 mm)",
     "material": "PETG · 0.12-0.15mm · 100% infill · Flat teeth +Z",
     "notes": "Top strip above 2x RK-VUP-2 reaching Z=1080 mm (completes 664.35 mm mast).",
     "rel_path": "models/components/option1_rails/RK_VUP_3_climb_top.stl"},
    {"id": "RK-HL", "mark": "RK-HL", "group": "rails", "process": "3D PRINT (FDM)", "qty": "2", "color": "#FBBF24",
     "name": "In-Slot Rack: Horizontal Left Approach Tail (94.68 mm)",
     "material": "PETG · 0.12-0.15mm · 100% infill · Flat teeth +Z",
     "notes": "Mounts along X = -180.0..-85.32 mm on lower & upper horizontal 2020 rails.",
     "rel_path": "models/components/option1_rails/RK_HL_horiz_left.stl"},
    {"id": "RK-HB", "mark": "RK-HB", "group": "rails", "process": "3D PRINT (FDM)", "qty": "2", "color": "#D97706",
     "name": "In-Slot Rack: Horizontal Bay-to-Bay Span (187.50 mm)",
     "material": "PETG · 0.12-0.15mm · 100% infill · Flat teeth +Z",
     "notes": "Compact Forklift 358.14 mm bay pitch (1 piece on 220x220 bed; X=85.3..272.8).",
     "rel_path": "models/components/option1_rails/RK_HB_horiz_bay_span.stl"},
    {"id": "RK-HR-1", "mark": "RK-HR-1", "group": "rails", "process": "3D PRINT (FDM)", "qty": "2", "color": "#EAB308",
     "name": "In-Slot Rack: Horizontal Right Overhang 1/2 (131.35 mm)",
     "material": "PETG · 0.12-0.15mm · 100% infill · Flat teeth +Z",
     "notes": "Inner half of 264.68 mm right overhang; joins cleanly into RK-HR-2 at valley.",
     "rel_path": "models/components/option1_rails/RK_HR_1_horiz_right_a.stl"},
    {"id": "RK-HR-2", "mark": "RK-HR-2", "group": "rails", "process": "3D PRINT (FDM)", "qty": "2", "color": "#CA8A04",
     "name": "In-Slot Rack: Horizontal Right Overhang 2/2 (133.13 mm)",
     "material": "PETG · 0.12-0.15mm · 100% infill · Flat teeth +Z",
     "notes": "Outer half ending flush at X = 708.14 mm right rail end.",
     "rel_path": "models/components/option1_rails/RK_HR_2_horiz_right_b.stl"},
    {"id": "M-VMB", "mark": "Cut 2020 (VMB)", "group": "rails", "process": "SHOP CUT / DRILL", "qty": "2", "color": "#94A3B8",
     "name": "2020 V-Slot Alu Rail: Vertical Middle Bridge (69.69 mm)",
     "material": "2020 Anodized Aluminium V-Slot",
     "notes": "Cut square 69.69 mm; sits between lower & upper crossings w/ RK-VMB.",
     "rel_path": "models/components/metal_shop/M-VMB_2020_vert_bridge.stl"},
    {"id": "M-VUP", "mark": "Cut 2020 (VUP)", "group": "rails", "process": "SHOP CUT / DRILL", "qty": "2", "color": "#94A3B8",
     "name": "2020 V-Slot Alu Rail: Vertical Upper Climb Mast (664.35 mm)",
     "material": "2020 Anodized Aluminium V-Slot",
     "notes": "Cut square 664.35 mm; holds RK-VUP-1 + 2x RK-VUP-2 + RK-VUP-3.",
     "rel_path": "models/components/metal_shop/M-VUP_2020_vert_climb.stl"},
    {"id": "M-HL", "mark": "Cut 2020 (HL)", "group": "rails", "process": "SHOP CUT / DRILL", "qty": "2", "color": "#94A3B8",
     "name": "2020 V-Slot Alu Rail: Horizontal Left Approach (94.68 mm)",
     "material": "2020 Anodized Aluminium V-Slot",
     "notes": "Cut square 94.68 mm; holds RK-HL strip on lower & upper rails.",
     "rel_path": "models/components/metal_shop/M-HL_2020_horiz_left.stl"},
    {"id": "M-HB", "mark": "Cut 2020 (HB)", "group": "rails", "process": "SHOP CUT / DRILL", "qty": "2", "color": "#94A3B8",
     "name": "2020 V-Slot Alu Rail: Horizontal Bay Span (187.50 mm)",
     "material": "2020 Anodized Aluminium V-Slot",
     "notes": "Cut square 187.50 mm (358.14 mm bay pitch); holds RK-HB strip.",
     "rel_path": "models/components/metal_shop/M-HB_2020_horiz_bay.stl"},
    {"id": "M-HR", "mark": "Cut 2020 (HR)", "group": "rails", "process": "SHOP CUT / DRILL", "qty": "2", "color": "#94A3B8",
     "name": "2020 V-Slot Alu Rail: Horizontal Right Overhang (264.68 mm)",
     "material": "2020 Anodized Aluminium V-Slot",
     "notes": "Cut square 264.68 mm; holds RK-HR-1 + RK-HR-2 strips.",
     "rel_path": "models/components/metal_shop/M-HR_2020_horiz_right.stl"},
]


def collect_print_parts() -> tuple[list, dict, dict, dict]:
    items = []
    by_rel = {}
    svg_by_name = {}
    dxf_by_name = {}
    root_real = os.path.realpath(ROOT)
    draw_dir = os.path.realpath(os.path.join(root_real, "docs", "drawings"))
    dxf_dir = os.path.realpath(os.path.join(draw_dir, "dxf"))

    man_by_id = {}
    man_file = os.path.join(draw_dir, "manifest.json")
    if os.path.isfile(man_file):
        try:
            with open(man_file, encoding="utf-8") as mf:
                for entry in json.load(mf):
                    man_by_id[entry["id"]] = entry
        except Exception:
            pass

    for row in PRINT_PARTS_CATALOG:
        rel = row["rel_path"]
        item = dict(row)
        fpath = os.path.realpath(os.path.join(root_real, *rel.split("/")))
        try:
            in_root = os.path.commonpath([root_real, fpath]) == root_real
        except ValueError:
            in_root = False
        if not (in_root and os.path.isfile(fpath)):
            continue
        if rel.lower().endswith(".stl"):
            item["abs_path"] = fpath
            item["has_stl"] = True
            item["size_kb"] = round(os.path.getsize(fpath) / 1024.0, 1)
            item["stl_url"] = f"/print-stl/{rel}?v={int(os.path.getmtime(fpath))}"
            by_rel[rel] = fpath
        else:
            item["abs_path"] = fpath
            item["has_stl"] = False
            item["size_kb"] = 0
            item["stl_url"] = None

        pid = row["id"]
        svg_file = os.path.realpath(os.path.join(draw_dir, f"{pid}.svg"))
        dxf_file = os.path.realpath(os.path.join(dxf_dir, f"{pid}.dxf"))
        try:
            in_svg = os.path.commonpath([draw_dir, svg_file]) == draw_dir
        except ValueError:
            in_svg = False
        try:
            in_dxf = os.path.commonpath([dxf_dir, dxf_file]) == dxf_dir
        except ValueError:
            in_dxf = False
        if in_svg and os.path.isfile(svg_file):
            fname = f"{pid}.svg"
            item["svg_url"] = f"/docs-drawing/{fname}"
            item["svg_path"] = svg_file
            svg_by_name[fname] = svg_file
        else:
            item["svg_url"] = None
            item["svg_path"] = None
        if in_dxf and os.path.isfile(dxf_file):
            dfname = f"{pid}.dxf"
            item["dxf_url"] = f"/docs-dxf/{dfname}"
            dxf_by_name[dfname] = dxf_file
        else:
            item["dxf_url"] = None

        m = man_by_id.get(pid, {})
        bbox = m.get("bbox_mm")
        item["bbox_mm"] = bbox
        item["scale"] = m.get("scale", "")
        item["holes"] = m.get("holes", [])
        item["bed_cfg"] = item.get("bed_cfg", "")

        # Optional LEGO / glue-assembly breakdown blocks in <part_dir>/lego_blocks/manifest.json
        blocks = []
        lego_manifest = os.path.realpath(os.path.join(os.path.dirname(fpath), "lego_blocks", "manifest.json"))
        try:
            in_lego = os.path.commonpath([root_real, lego_manifest]) == root_real
        except ValueError:
            in_lego = False
        if in_lego and os.path.isfile(lego_manifest):
            try:
                with open(lego_manifest, encoding="utf-8") as lmf:
                    for b in json.load(lmf):
                        bid = b.get("id", "")
                        if not (bid.startswith(f"{pid}-") or b.get("parent_id") == pid):
                            continue
                        brel = b.get("rel_path", "")
                        bfpath = os.path.realpath(os.path.join(root_real, *brel.split("/")))
                        try:
                            bin_root = os.path.commonpath([root_real, bfpath]) == root_real
                        except ValueError:
                            bin_root = False
                        if not (bin_root and os.path.isfile(bfpath)):
                            continue
                        bitem = {
                            "id": bid,
                            "mark": b.get("mark", bid),
                            "name": b.get("name", bid),
                            "group": item["group"],
                            "process": b.get("process", item["process"]),
                            "qty": b.get("qty", item["qty"]),
                            "material": b.get("material", item["material"]),
                            "color": b.get("color", item["color"]),
                            "notes": b.get("notes", ""),
                            "rel_path": brel,
                            "abs_path": bfpath,
                            "has_stl": True,
                            "size_kb": round(os.path.getsize(bfpath) / 1024.0, 1),
                            "stl_url": f"/print-stl/{brel}?v={int(os.path.getmtime(bfpath))}",
                            "svg_url": None,
                            "svg_path": None,
                            "dxf_url": None,
                            "bbox_mm": b.get("bbox_mm"),
                            "scale": "",
                            "holes": [],
                            "bed_cfg": b.get("bed_cfg", "Glue-assembly block"),
                            "parent_id": pid,
                            "is_block": True,
                        }
                        by_rel[brel] = bfpath
                        blocks.append(bitem)
            except Exception:
                pass
        item["blocks"] = blocks
        items.append(item)
    return group_split_parts(items), by_rel, svg_by_name, dxf_by_name


# Parts printed as separate pieces of one thing: shown on the Print Parts page as ONE row whose dropdown lists the
# pieces (the same dropdown as the LEGO glue-assembly blocks). (group id, row mark, row name, member IDs in order)
PRINT_SPLIT_GROUPS = [
    ("R46", "R46A + R46B", "Forklift deck, split for the 220 x 220 bed: front deck + rear motor housing", ["R46A", "R46B"]),
    ("P07-SET", "P07 + P07B", "Column anti-crush plugs: end inserts + mid-column collar plug", ["P07", "P07B"]),
    ("P10", "P10-UP + P10-LO", "Leg protective hoods: upper + lower", ["P10-UP", "P10-LO"]),
]
# Separately printed / machined parts that belong to one part's assembly (screwed or pressed onto it): listed in that
# part's dropdown after its LEGO blocks instead of as rows of their own. parent ID -> member IDs
PRINT_PART_FAMILIES = {
    "P01": ["P11", "P01-RET"],                          # 40T swivel gear screwed on, bottom 608ZZ retaining ring
    "P04": ["P04-AX1", "P04-SP1", "P04-SP2", "P04-SP3"],  # swivel axle rod + its 3 spacers
}


def group_split_parts(items: list) -> list:
    """PRINT_PART_FAMILIES members join their parent's dropdown; one row per PRINT_SPLIT_GROUPS entry (it shows its
    first piece), the pieces in its dropdown; each piece keeps its
    own ID, mark, colour, STL and drawing, so links like #print-parts&part=R46B still open that piece"""
    by_id = {it["id"]: it for it in items}
    out, used = [], set()
    for parent, members in PRINT_PART_FAMILIES.items():   # assembly members go into their parent's dropdown
        if parent not in by_id:
            continue
        head = by_id[parent]
        extra = []
        for m in members:
            if m in by_id:
                piece = dict(by_id[m])
                piece["parent_id"] = parent
                piece["family"] = True
                extra.append(piece)
                used.add(m)
        head["blocks"] = list(head.get("blocks") or []) + extra
    first_of = {g[3][0]: g for g in PRINT_SPLIT_GROUPS if all(m in by_id for m in g[3])}
    for it in items:
        if it["id"] in used:
            continue
        g = first_of.get(it["id"])
        if not g:
            out.append(it)
            continue
        gid, mark, name, members = g
        pieces = []
        for m in members:
            piece = dict(by_id[m])
            piece["parent_id"] = gid
            pieces.append(piece)
            used.add(m)
        head = dict(pieces[0])
        head.update({"id": gid, "mark": mark, "name": name, "qty": f"{len(pieces)} pieces", "blocks": pieces,
                     "split": True, "parent_id": None})
        out.append(head)
    return out


PRINT_PARTS_HTML = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8"/>
<meta name="viewport" content="width=device-width,initial-scale=1"/>
<title>RackLift5 · Print &amp; Fabrication Parts (3D + 2D)</title>
<style>
  :root{--bg:#090e1a;--panel:#0f172a;--panel2:#131d33;--border:#24324a;--text:#e2e8f0;--muted:#94a3b8;--accent:#38bdf8;--green:#10b981;}
  *{box-sizing:border-box;margin:0;padding:0}
  html,body{height:100%;background:var(--bg);color:var(--text);font:12.5px/1.4 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif;overflow:hidden}
  .layout{display:flex;height:100vh;width:100vw}
  .list-pane{width:520px;background:var(--panel);border-right:1px solid var(--border);display:flex;flex-direction:column;flex-shrink:0}
  .list-head{padding:12px 14px 10px;border-bottom:1px solid var(--border);display:flex;flex-direction:column;gap:8px}
  .head-top{display:flex;align-items:center;justify-content:space-between;gap:8px}
  .head-top h2{font-size:14px;font-weight:700;color:#f8fafc}
  .count-pill{font-size:10.5px;padding:2px 8px;border-radius:999px;background:#1e293b;color:#7dd3fc;border:1px solid var(--border);font-weight:600}
  .search{width:100%;background:#0b1222;border:1px solid var(--border);border-radius:6px;padding:6px 10px;color:#f8fafc;font-size:12px;outline:none}
  .search:focus{border-color:var(--accent)}
  .parts-list{flex:1;overflow-y:auto;padding:10px;display:flex;flex-direction:column;gap:7px}
  .parts-list::-webkit-scrollbar{width:6px}
  .parts-list::-webkit-scrollbar-thumb{background:#293752;border-radius:3px}
  .prow{display:flex;align-items:center;justify-content:space-between;gap:6px;margin-bottom:4px;flex-wrap:wrap}
  .pid-wrap{display:flex;align-items:center;gap:5px;min-width:0;flex-wrap:wrap}
  .swatch{width:10px;height:10px;border-radius:50%;flex-shrink:0;border:1px solid rgba(255,255,255,.35)}
  .pid{font-family:ui-monospace,SFMono-Regular,Menlo,monospace;font-size:11px;font-weight:700;color:#7dd3fc;background:#0b1222;border:1px solid var(--border);padding:1px 6px;border-radius:4px}
  .qty{font-size:10px;padding:1px 6px;border-radius:999px;background:rgba(16,185,129,.15);color:#34d399;border:1px solid rgba(16,185,129,.35);font-weight:600}
  .proc{font-size:9.5px;padding:1px 6px;border-radius:999px;font-weight:700;letter-spacing:.3px}
  .proc-fdm{background:#064e3b;color:#6ee7b7;border:1px solid #059669}
  .proc-cnc{background:#451a03;color:#fbbf24;border:1px solid #d97706}
  .proc-lathe{background:#4c1d95;color:#ddd6fe;border:1px solid #8b5cf6}
  .proc-cut{background:#1e293b;color:#cbd5e1;border:1px solid #64748b}
  .dim-badge{font-size:10px;color:#fbbf24;font-family:ui-monospace,SFMono-Regular,Menlo,monospace}
  .bed-pill{display:none;font-size:10px;padding:2px 7px;border-radius:4px;margin-bottom:4px;font-weight:700;background:rgba(14,165,233,.14);color:#7dd3fc;border:1px solid rgba(56,189,248,.32)}
  .bed-pill.diag{background:rgba(249,115,22,.18);color:#fdba74;border-color:#f97316}
  .pname{font-size:12.5px;font-weight:600;color:#f8fafc;margin-bottom:2px}
  .pmeta{font-size:10.5px;color:var(--muted);margin-bottom:5px}
  .path-box{display:flex;align-items:center;justify-content:space-between;gap:6px;background:#0b1222;border:1px solid #1e2d47;border-radius:5px;padding:4px 7px}
  .path-box code{font-family:ui-monospace,SFMono-Regular,Menlo,monospace;font-size:10.5px;color:#cbd5e1;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
  .act-btns{display:flex;gap:4px;flex-shrink:0}
  .sbtn{background:#1b2840;color:#e2e8f0;border:1px solid var(--border);border-radius:4px;padding:2px 6px;font-size:10px;cursor:pointer;text-decoration:none;display:inline-flex;align-items:center;gap:4px}
  .sbtn:hover{border-color:var(--accent);color:#fff}
  .sbtn.tab.active{background:#0284c7;border-color:#38bdf8;color:#fff;font-weight:600}
  .sbtn.disabled{opacity:.38;pointer-events:none}

  .view-pane{flex:1;position:relative;display:flex;flex-direction:column;min-width:0;background:#070b14}
  .view-bar{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:8px;padding:10px 14px;background:var(--panel);border-bottom:1px solid var(--border)}
  .vinfo h3{font-size:13.5px;color:#f8fafc;font-weight:700}
  .vinfo p{font-size:11px;color:var(--muted)}
  .vpath{font-family:ui-monospace,SFMono-Regular,Menlo,monospace;font-size:10.5px;color:#93c5fd;margin-top:2px;word-break:break-all}
  .vtools{display:flex;align-items:center;gap:6px;flex-wrap:wrap}
  .bbox-pill{font-family:ui-monospace,SFMono-Regular,Menlo,monospace;font-size:11px;padding:4px 8px;border-radius:6px;background:#0b1222;border:1px solid var(--border);color:#fbbf24}
  .vstage{flex:1;position:relative;min-height:0;display:flex;overflow:hidden}
  #threeWrap{flex:1;position:relative;min-height:0;overflow:hidden}
  #svgWrap{display:none;flex:1;min-height:0;overflow:auto;background:#1e293b;padding:14px;cursor:grab}
  #svgWrap.dragging{cursor:grabbing;user-select:none}
  #svgImg{display:block;margin:auto;max-width:100%;max-height:100%;object-fit:contain;background:#ffffff;border-radius:4px;box-shadow:0 10px 30px rgba(0,0,0,.45);flex-shrink:0}
  #svgImg.custom-zoom{max-width:none;max-height:none}
  #noStlNote{display:none;flex:1;align-items:center;justify-content:center;flex-direction:column;gap:8px;color:var(--muted);font-size:13px;padding:24px;text-align:center}

  /* simplified layout: compact one-line list on the left, every detail of the selected part on the right */
  .ph{font-size:1.1em;vertical-align:-0.12em}
  .list-pane{width:430px}
  .filter-row{display:flex;gap:6px}
  .filter-row .search{flex:1}
  .grp-sel{background:#0b1222;border:1px solid var(--border);border-radius:6px;color:#e2e8f0;padding:6px 8px;font-size:12px;cursor:pointer}
  .parts-list{padding:6px;gap:2px}
  .prow2{display:grid;grid-template-columns:40px 74px 1fr auto auto 18px;align-items:center;gap:8px;padding:7px 8px;border-radius:6px;
         cursor:pointer;border:1px solid transparent}
  .prow2:hover{background:#131d33}
  .prow2.active{background:#172542;border-color:#38bdf8}
  .thumb{position:relative;width:40px;height:40px;border-radius:6px;background:#0b1222;border:1px solid #1e2d47;display:grid;place-items:center;
         overflow:hidden;color:#475569;font-size:16px}
  .thumb img{width:100%;height:100%;object-fit:contain}
  .thumb .swatch{position:absolute;right:2px;bottom:2px;width:8px;height:8px}
  .prow2 .pname2{font-size:12.5px;color:#f1f5f9;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
  .prow2 .dim2{font-size:10.5px;color:#fbbf24;font-family:ui-monospace,SFMono-Regular,Menlo,monospace;white-space:nowrap}
  .prow2 .qty2{font-size:10.5px;color:#34d399;white-space:nowrap}
  .prow2.has-blocks{grid-template-columns:40px 74px 1fr auto auto auto 18px}
  .blk-toggle{display:inline-flex;align-items:center;gap:3px;padding:2px 6px;border-radius:999px;font-size:10px;font-weight:700;
              background:rgba(56,189,248,.12);color:#7dd3fc;border:1px solid rgba(56,189,248,.35);cursor:pointer;white-space:nowrap}
  .blk-toggle:hover{background:rgba(56,189,248,.24);color:#fff;border-color:#38bdf8}
  .blk-toggle .caret{transition:transform .15s ease;font-size:10px}
  .blk-toggle.open .caret{transform:rotate(180deg)}
  .blk-list{margin:2px 0 6px 20px;padding-left:8px;border-left:2px solid rgba(56,189,248,.35);display:flex;flex-direction:column;gap:2px}
  .blk-list[hidden]{display:none}
  .prow2.subrow{padding:5px 7px;grid-template-columns:32px 68px 1fr auto auto 16px;gap:6px;background:rgba(15,23,42,.55)}
  .prow2.subrow:hover{background:#131d33}
  .prow2.subrow.active{background:#172542;border-color:#38bdf8}
  .prow2.subrow .thumb{width:32px;height:32px;font-size:13px}
  .prow2.subrow .pid{font-size:10px;padding:1px 5px}
  .prow2.subrow .pname2{font-size:11.5px;color:#cbd5e1}
  .proc-ic{font-size:15px}
  .proc-ic.proc-fdm{color:#6ee7b7}.proc-ic.proc-cnc{color:#fbbf24}.proc-ic.proc-lathe{color:#c4b5fd}.proc-ic.proc-cut{color:#cbd5e1}
  .prow2 .proc-ic{background:none;border:none;padding:0}
  .view-bar{align-items:flex-start;flex-wrap:nowrap}
  .vinfo{min-width:0;flex:1}
  .vhead{display:flex;align-items:center;gap:7px;flex-wrap:wrap;margin-bottom:4px}
  .vhead h3{font-size:14px}
  .vtags{display:flex;gap:6px;flex-wrap:wrap;align-items:center;margin:2px 0 4px}
  .vinfo p{font-size:11.5px;line-height:1.45;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden;cursor:pointer}
  .vinfo p.open{display:block}
  .vpath{display:flex;gap:14px;color:#7f9cc4;margin-top:3px;min-width:0}
  .vpath span{white-space:nowrap;overflow:hidden;text-overflow:ellipsis;min-width:0}
  .vpath .ph{color:#475569;margin-right:3px}
  .vtags .bed-pill{font-size:10px;padding:1px 6px}
  .view-bar{padding:8px 14px}
  .vhead{margin-bottom:2px}
  .vtools{flex-wrap:nowrap}
  .seg{display:inline-flex;border:1px solid var(--border);border-radius:7px;overflow:hidden}
  .seg .sbtn{border:none;border-radius:0;padding:6px 11px;font-size:11.5px}
  .tbtn{padding:6px 10px !important;font-size:11.5px !important}
  .dl-menu{position:relative}
  .dl-pop{position:absolute;right:0;top:calc(100% + 6px);z-index:30;min-width:190px;background:#0f172a;border:1px solid #273449;border-radius:9px;
          padding:4px;box-shadow:0 12px 30px rgba(0,0,0,.45)}
  .dl-pop[hidden]{display:none}
  .dl-pop a{display:flex;align-items:center;gap:8px;padding:7px 9px;border-radius:6px;color:#e2e8f0;text-decoration:none;font-size:12px}
  .dl-pop a:hover{background:rgba(148,163,184,.12)}
  .dl-pop a small{margin-left:auto;color:#64748b}
  .corner-tools{position:absolute;right:12px;top:12px;z-index:5;display:flex;gap:4px;background:rgba(15,23,42,.85);border:1px solid var(--border);
                border-radius:8px;padding:3px}
  .corner-tools .sbtn{border:none;background:none;padding:5px 7px;font-size:14px}
  .corner-tools .sbtn:hover{background:rgba(148,163,184,.14)}
  .corner-tools .sbtn.on{color:#38bdf8}
</style>
<script type="importmap">
{
  "imports": {
    "three": "https://unpkg.com/three@0.160.0/build/three.module.js",
    "three/addons/": "https://unpkg.com/three@0.160.0/examples/jsm/"
  }
}
</script>
<link rel="stylesheet" href="https://unpkg.com/@phosphor-icons/web@2.1.1/src/regular/style.css"/>  <!-- Phosphor Icons (regular) -->
</head>
<body>
<div class="layout">
  <div class="list-pane">
    <div class="list-head">
      <div class="head-top">
        <h2><i class="ph ph-printer"></i> Print &amp; Fabrication Parts</h2>
        <span id="cntPill" class="count-pill">0 Parts</span>
      </div>
      <div class="filter-row">
        <input id="q" class="search" type="search" placeholder="Search ID, name, PETG, 45° diagonal, file…"/>
        <select id="grpSel" class="grp-sel" title="Filter by assembly">
          <option value="all">All groups</option>
          <option value="forklift">Forklift (R46A–R58)</option>
          <option value="body">Body &amp; Tray</option>
          <option value="pod">Swivel Pod ×2</option>
          <option value="hoods">Hoods &amp; Crossings</option>
          <option value="rails">Rails &amp; Racks</option>
          <option value="metal">Metal / Lathe / Cut</option>
        </select>
      </div>
    </div>
    <div id="partsList" class="parts-list"></div>
  </div>

  <div class="view-pane">
    <div class="view-bar">
      <div class="vinfo">
        <div class="vhead"><span id="vId" class="pid">—</span><h3 id="vTitle">Select a component</h3></div>
        <div id="vTags" class="vtags"></div>
        <p id="vMeta">—</p>
        <div id="vPath" class="vpath"></div>
      </div>
      <div class="vtools">
        <div class="seg">
          <button id="tab3d" class="sbtn tab active"><i class="ph ph-cube"></i> 3D</button>
          <button id="tab2d" class="sbtn tab"><i class="ph ph-ruler"></i> 2D drawing</button>
        </div>
        <span id="vBox" class="bbox-pill">Size: —</span>
        <button id="copyAbsBtn" class="sbtn tbtn" title="Copy the full file path"><i class="ph ph-copy"></i> Copy path</button>
        <button id="copyLinkBtn" class="sbtn tbtn" title="Copy a link to exactly this view (part, 3D / 2D, filter, search)"><i class="ph ph-link"></i> Copy link</button>
        <div class="dl-menu">
          <button id="dlMenuBtn" class="sbtn tbtn"><i class="ph ph-download-simple"></i> Download <i class="ph ph-caret-down"></i></button>
          <div id="dlPop" class="dl-pop" hidden>
            <a id="dlBtn" download><i class="ph ph-cube"></i> 3D model <small>.stl</small></a>
            <a id="dlSvgBtn" download><i class="ph ph-file-svg"></i> 2D drawing <small>.svg</small></a>
            <a id="dlDxfBtn" download><i class="ph ph-file"></i> 2D drawing (CAD) <small>.dxf</small></a>
          </div>
        </div>
      </div>
    </div>
    <div class="vstage">
      <div class="corner-tools">
        <button id="wireBtn" class="sbtn" title="Wireframe"><i class="ph ph-cube-transparent"></i></button>
        <button id="rstBtn" class="sbtn" title="Reset view"><i class="ph ph-arrow-counter-clockwise"></i></button>
        <button id="zOutBtn" class="sbtn" style="display:none" title="Zoom out"><i class="ph ph-magnifying-glass-minus"></i></button>
        <button id="zFitBtn" class="sbtn" style="display:none" title="Fit drawing to screen">Fit</button>
        <button id="zInBtn" class="sbtn" style="display:none" title="Zoom in"><i class="ph ph-magnifying-glass-plus"></i></button>
      </div>
      <div id="threeWrap"></div>
      <div id="svgWrap"><img id="svgImg" draggable="false" alt="2D Engineering Drawing (Wheel/Click to Zoom, Drag to Pan)"/></div>
      <div id="noStlNote">
        <strong style="color:#f8fafc">Workshop Machined / Shop-Cut Metal Component</strong>
        <span>No 3D-print STL needed — open the <b><i class="ph ph-ruler"></i> 2D drawing</b> tab or download <code>.svg</code> / <code>.dxf</code> for lathe &amp; cutting dimensions.</span>
      </div>
    </div>
  </div>
</div>

<script type="module">
import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { STLLoader } from 'three/addons/loaders/STLLoader.js';
import { attachPerfOptimizer } from '/web/perf_opt.js';

THREE.Object3D.DEFAULT_UP.set(0, 0, 1);

const wrap = document.getElementById('threeWrap');
const svgWrap = document.getElementById('svgWrap');
const svgImg = document.getElementById('svgImg');
const noStlNote = document.getElementById('noStlNote');
const scene = new THREE.Scene();
scene.background = new THREE.Color(0x0b101b);
const camera = new THREE.PerspectiveCamera(42, 1, 0.5, 4000);
camera.up.set(0, 0, 1);
const renderer = new THREE.WebGLRenderer({ antialias: true, powerPreference: 'high-performance' });
renderer.setPixelRatio(Math.min(window.devicePixelRatio, 1.75));
wrap.appendChild(renderer.domElement);

const controls = new OrbitControls(camera, renderer.domElement);
controls.enableDamping = true;
const perf = attachPerfOptimizer({ renderer, camera, controls });

scene.add(new THREE.AmbientLight(0xffffff, 0.78));
const d1 = new THREE.DirectionalLight(0xffffff, 1.05);
d1.position.set(180, -220, 260);
const d2 = new THREE.DirectionalLight(0x93c5fd, 0.5);
d2.position.set(-200, 140, 140);
scene.add(d1, d2);

const grid = new THREE.GridHelper(256, 16, 0x334155, 0x1e293b);
grid.rotation.x = Math.PI / 2;
scene.add(grid);

const holder = new THREE.Group();
scene.add(holder);
const loader = new STLLoader();
const cache = new Map();
let activePart = null;
let wireOn = false;
let viewMode = '3d';
let svgZoom = 1.0; // 1.0 = Fit, >1.0 = zoomed width relative to fit width
let parts = [];
let curGroup = 'all';

function applySvgZoom(nextZoom, anchorX, anchorY) {
  const prevW = svgImg.clientWidth || 1;
  const prevH = svgImg.clientHeight || 1;
  const rect = svgWrap.getBoundingClientRect();
  const cx = (anchorX !== undefined) ? (anchorX - rect.left) : rect.width * 0.5;
  const cy = (anchorY !== undefined) ? (anchorY - rect.top) : rect.height * 0.5;
  const relX = (svgWrap.scrollLeft + cx) / prevW;
  const relY = (svgWrap.scrollTop + cy) / prevH;

  if (!nextZoom || nextZoom <= 1.02) {
    svgZoom = 1.0;
    svgImg.classList.remove('custom-zoom');
    svgImg.style.width = '';
    svgWrap.scrollLeft = 0;
    svgWrap.scrollTop = 0;
  } else {
    svgZoom = Math.min(5.0, Math.max(1.05, nextZoom));
    const fitW = Math.max(400, svgWrap.clientWidth - 28);
    svgImg.classList.add('custom-zoom');
    svgImg.style.width = Math.round(fitW * svgZoom) + 'px';
    const newW = svgImg.clientWidth;
    const newH = svgImg.clientHeight;
    svgWrap.scrollLeft = Math.max(0, relX * newW - cx);
    svgWrap.scrollTop = Math.max(0, relY * newH - cy);
  }
  document.getElementById('zFitBtn').textContent = svgZoom <= 1.02 ? 'Fit' : `${Math.round(svgZoom * 100)}%`;
}

function resize() {
  const w = Math.max(100, wrap.clientWidth);
  const h = Math.max(100, wrap.clientHeight);
  camera.aspect = w / h;
  camera.updateProjectionMatrix();
  renderer.setSize(w, h);
}
window.addEventListener('resize', resize);
if (window.ResizeObserver) new ResizeObserver(resize).observe(wrap);
resize();

function procIcon(proc) {                 // process -> Phosphor icon
  if (!proc) return 'ph-printer';
  if (proc.includes('LATHE')) return 'ph-cylinder';
  if (proc.includes('CNC')) return 'ph-gear';
  if (proc.includes('CUT')) return 'ph-scissors';
  return 'ph-printer';
}
const esc = (t) => String(t ?? '').replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));

function procClass(proc) {
  if (!proc) return 'proc-fdm';
  if (proc.includes('LATHE')) return 'proc-lathe';
  if (proc.includes('CNC')) return 'proc-cnc';
  if (proc.includes('CUT')) return 'proc-cut';
  return 'proc-fdm';
}

function setMode(mode) {
  if (mode === '2d' && (!activePart || !activePart.svg_url)) mode = '3d';
  viewMode = mode;
  queueMicrotask(() => syncUrl(true));
  document.getElementById('tab3d').classList.toggle('active', mode === '3d');
  document.getElementById('tab2d').classList.toggle('active', mode === '2d');
  const hasStl = !!(activePart && activePart.has_stl);
  wrap.style.display = (mode === '3d' && hasStl) ? 'block' : 'none';
  noStlNote.style.display = (mode === '3d' && !hasStl) ? 'flex' : 'none';
  svgWrap.style.display = mode === '2d' ? 'flex' : 'none';
  document.getElementById('wireBtn').style.display = (mode === '3d' && hasStl) ? 'inline-flex' : 'none';
  document.getElementById('rstBtn').style.display = (mode === '3d' && hasStl) ? 'inline-flex' : 'none';
  document.getElementById('zOutBtn').style.display = (mode === '2d') ? 'inline-flex' : 'none';
  document.getElementById('zFitBtn').style.display = (mode === '2d') ? 'inline-flex' : 'none';
  document.getElementById('zInBtn').style.display = (mode === '2d') ? 'inline-flex' : 'none';
  if (mode === '3d' && hasStl) {
    resize();
  } else if (mode === '2d' && activePart && activePart.svg_url) {
    applySvgZoom(1.0);
    svgImg.src = activePart.svg_url;
  }
}

function fitPart(geom, part) {
  holder.clear();
  geom.computeBoundingBox();
  const bb = geom.boundingBox;
  const sz = new THREE.Vector3();
  const ctr = new THREE.Vector3();
  bb.getSize(sz);
  bb.getCenter(ctr);

  const g2 = geom.clone();
  g2.computeVertexNormals();
  // Sit part centered on build plate at Z = 0
  g2.translate(-ctr.x, -ctr.y, -bb.min.z);
  const mat = new THREE.MeshStandardMaterial({
    color: new THREE.Color(part.color || '#38bdf8'),
    roughness: 0.36,
    metalness: 0.16,
    side: THREE.DoubleSide,
    wireframe: wireOn,
  });
  const mesh = new THREE.Mesh(g2, mat);
  holder.add(mesh);

  document.getElementById('vBox').textContent = `${sz.x.toFixed(1)} × ${sz.y.toFixed(1)} × ${sz.z.toFixed(1)} mm`;
  const dist = Math.max(36, sz.length() * 1.18);
  camera.position.set(dist * 0.72, -dist * 0.72, sz.z * 0.5 + dist * 0.58);
  controls.target.set(0, 0, sz.z * 0.45);
  controls.update();
}

function selectPart(part, forceMode) {
  activePart = part;
  document.querySelectorAll('.prow2').forEach((el) => el.classList.toggle('active', el.dataset.id === part.id));
  document.getElementById('vId').textContent = part.mark;
  document.getElementById('vTitle').textContent = part.name;
  const sizeTxt = part.has_stl ? `${part.size_kb} KB STL` : 'Shop drawing / BOM spec';
  const isDiag = part.bed_cfg && part.bed_cfg.includes('45°');
  document.getElementById('vTags').innerHTML =
    `<span class="swatch" style="background:${part.color}" title="${esc(part.color)}"></span>` +
    `<span class="proc ${procClass(part.process)}"><i class="ph ${procIcon(part.process)}"></i> ${esc(part.process)}</span>` +
    `<span class="qty">Qty ${esc(part.qty)}</span><span class="dim-badge">${sizeTxt}</span>` +
    (part.bed_cfg ? `<span class="bed-pill ${isDiag ? 'diag' : ''}" style="display:inline-block;margin:0"><i class="ph ph-printer"></i> ${esc(part.bed_cfg)}</span>` : '');
  const meta = document.getElementById('vMeta');
  meta.textContent = `${part.material} · ${part.notes}`;
  meta.title = meta.textContent;
  meta.classList.remove('open');
  // repo-relative paths on one line; the full path is in the tooltip (Copy path copies it)
  const svgRel = part.svg_path ? part.svg_path.slice(Math.max(0, part.svg_path.indexOf('docs/'))) : '';
  document.getElementById('vPath').innerHTML = `<span title="${esc(part.abs_path)}"><i class="ph ph-cube"></i>${esc(part.rel_path)}</span>` +
    (svgRel ? `<span title="${esc(part.svg_path)}"><i class="ph ph-ruler"></i>${esc(svgRel)}</span>` : '');

  const tab2d = document.getElementById('tab2d');
  tab2d.classList.toggle('disabled', !part.svg_url);

  const dl = document.getElementById('dlBtn');
  document.getElementById('dlMenuBtn').classList.toggle('disabled', !(part.stl_url || part.svg_url || part.dxf_url));
  if (part.has_stl && part.stl_url) {
    dl.style.display = 'flex';
    dl.href = part.stl_url;
    dl.download = part.rel_path.split('/').pop();
  } else {
    dl.style.display = 'none';
  }

  const dlSvg = document.getElementById('dlSvgBtn');
  dlSvg.style.display = part.svg_url ? 'flex' : 'none';
  if (part.svg_url) { dlSvg.href = part.svg_url; dlSvg.download = `${part.id}.svg`; }

  const dlDxf = document.getElementById('dlDxfBtn');
  dlDxf.style.display = part.dxf_url ? 'flex' : 'none';
  if (part.dxf_url) { dlDxf.href = part.dxf_url; dlDxf.download = `${part.id}.dxf`; }

  if (part.bbox_mm && part.bbox_mm.length === 3) {
    document.getElementById('vBox').textContent = `${part.bbox_mm[0].toFixed(1)} × ${part.bbox_mm[1].toFixed(1)} × ${part.bbox_mm[2].toFixed(1)} mm`;
  } else {
    document.getElementById('vBox').textContent = 'Size: —';
  }

  const targetMode = forceMode || ((!part.has_stl && part.svg_url) ? '2d' : viewMode);
  setMode(targetMode);

  if (part.has_stl && part.stl_url) {
    if (cache.has(part.stl_url)) {
      fitPart(cache.get(part.stl_url), part);
    } else {
      loader.load(part.stl_url, (geom) => {
        cache.set(part.stl_url, geom);
        if (activePart && activePart.stl_url === part.stl_url) fitPart(geom, part);
      });
    }
  } else {
    holder.clear();
  }
}

function copyText(txt, btn) {
  navigator.clipboard?.writeText(txt).then(() => {
    const old = btn.innerHTML;
    btn.innerHTML = '<i class="ph ph-check"></i> Copied';
    setTimeout(() => { btn.innerHTML = old; }, 1100);
  });
}

const expandedBlocks = new Set();
const partById = new Map();

function findPartAny(want) {
  if (!want) return null;
  const u = want.toUpperCase();
  for (const p of partById.values()) {
    if (p.id.toUpperCase() === u || p.mark.toUpperCase() === u) return p;
  }
  return null;
}

function makePartRow(p, isSub) {
  const row = document.createElement('div');
  const hasBlocks = !isSub && p.blocks && p.blocks.length > 0;
  row.className = 'prow2' + (isSub ? ' subrow' : '') + (hasBlocks ? ' has-blocks' : '') + (activePart && activePart.id === p.id ? ' active' : '');
  row.dataset.id = p.id;
  const dimTxt = (p.bbox_mm && p.bbox_mm.length === 3) ? `${p.bbox_mm[0].toFixed(0)}×${p.bbox_mm[1].toFixed(0)}×${p.bbox_mm[2].toFixed(0)}` : `${p.size_kb} KB`;
  row.title = `${p.mark} · ${p.name}\n${p.process} · Qty ${p.qty} · ${p.material}\n${p.notes}`;
  const isOpen = hasBlocks && expandedBlocks.has(p.id);
  const nLego = (p.blocks || []).filter((b) => b.is_block).length;
  const kind = p.split ? ['split pieces', 'ph-squares-four']
    : nLego === (p.blocks || []).length ? ['glue-assembly LEGO blocks', 'ph-puzzle-piece']
    : [nLego ? `parts: ${nLego} LEGO blocks + ${(p.blocks || []).length - nLego} assembly parts` : 'assembly parts', 'ph-stack'];
  const blkBtn = hasBlocks
    ? `<button type="button" class="blk-toggle${isOpen ? ' open' : ''}" title="Toggle ${p.blocks.length} ${kind[0]}"><i class="ph ${kind[1]}"></i> ${p.blocks.length} <i class="ph ph-caret-down caret"></i></button>`
    : '';
  row.innerHTML = `<span class="thumb" data-pid="${esc(p.id)}"><i class="ph ${isSub && p.is_block ? 'ph-puzzle-piece' : procIcon(p.process)}"></i>` +
    `<span class="swatch" style="background:${p.color}"></span></span><span class="pid">${esc(p.mark)}</span>` +
    `<span class="pname2">${esc(p.name)}</span>${blkBtn}<span class="dim2">${dimTxt}</span><span class="qty2">×${esc(p.qty)}</span>` +
    `<i class="ph ${procIcon(p.process)} proc-ic ${procClass(p.process)}" title="${esc(p.process)}"></i>`;
  row.addEventListener('click', () => selectPart(p));
  return row;
}

function renderList() {
  const listEl = document.getElementById('partsList');
  const q = document.getElementById('q').value.trim().toLowerCase();
  const matchTxt = (p) => (`${p.id} ${p.mark} ${p.process} ${p.name} ${p.rel_path} ${p.notes} ${p.material} ${p.bed_cfg || ''}`).toLowerCase();
  const vis = parts.filter((p) => {
    const gOk = curGroup === 'all' || p.group === curGroup;
    if (!gOk) return false;
    if (!q) return true;
    if (matchTxt(p).includes(q)) return true;
    return (p.blocks || []).some((b) => matchTxt(b).includes(q));
  });
  document.getElementById('cntPill').textContent = `${vis.length} / ${parts.length} Parts`;
  listEl.innerHTML = '';
  vis.forEach((p) => {                      // one compact row per part; expandable dropdown for LEGO glue-assembly sub-blocks
    const row = makePartRow(p, false);
    listEl.appendChild(row);
    thumbObserver.observe(row.querySelector('.thumb'));
    if (p.blocks && p.blocks.length > 0) {
      const subMatch = q && p.blocks.some((b) => matchTxt(b).includes(q));
      const open = expandedBlocks.has(p.id) || subMatch;
      const drawer = document.createElement('div');
      drawer.className = 'blk-list';
      drawer.hidden = !open;
      const btn = row.querySelector('.blk-toggle');
      if (open && btn) btn.classList.add('open');
      if (btn) {
        btn.addEventListener('click', (e) => {
          e.stopPropagation();
          const nowOpen = drawer.hidden;
          drawer.hidden = !nowOpen;
          btn.classList.toggle('open', nowOpen);
          if (nowOpen) expandedBlocks.add(p.id);
          else expandedBlocks.delete(p.id);
        });
      }
      p.blocks.forEach((b) => {
        const srow = makePartRow(b, true);
        drawer.appendChild(srow);
        thumbObserver.observe(srow.querySelector('.thumb'));
      });
      listEl.appendChild(drawer);
    }
  });
}

// ---- list thumbnails: each part rendered once into a small picture by one shared off-screen renderer, only when its row
// scrolls into view, then kept in the browser (IndexedDB, keyed by the STL url, whose ?v= changes when the file does)
const THUMB_PX = 96;
const thumbRenderer = new THREE.WebGLRenderer({ antialias: true, alpha: true, preserveDrawingBuffer: true });
thumbRenderer.setPixelRatio(1);
thumbRenderer.setSize(THUMB_PX, THUMB_PX);
const thumbScene = new THREE.Scene();
thumbScene.add(new THREE.AmbientLight(0xffffff, 0.85));
const tl1 = new THREE.DirectionalLight(0xffffff, 1.1); tl1.position.set(180, -220, 260);
const tl2 = new THREE.DirectionalLight(0x93c5fd, 0.45); tl2.position.set(-200, 140, 140);
thumbScene.add(tl1, tl2);
const thumbCam = new THREE.PerspectiveCamera(30, 1, 0.5, 5000);
thumbCam.up.set(0, 0, 1);
const thumbMem = new Map();                       // stl url -> data URL
let thumbDb = null;
const dbReady = new Promise((ok) => {
  try {
    const rq = indexedDB.open('racklift5-thumbs', 1);
    rq.onupgradeneeded = () => rq.result.createObjectStore('t');
    rq.onsuccess = () => { thumbDb = rq.result; ok(); };
    rq.onerror = () => ok();
  } catch (e) { ok(); }
});
const dbGet = (k) => new Promise((ok) => {
  if (!thumbDb) return ok(null);
  const rq = thumbDb.transaction('t').objectStore('t').get(k);
  rq.onsuccess = () => ok(rq.result || null); rq.onerror = () => ok(null);
});
const dbPut = (k, v) => { if (thumbDb) thumbDb.transaction('t', 'readwrite').objectStore('t').put(v, k); };

function renderThumb(geom, color) {
  geom.computeBoundingBox();
  const bb = geom.boundingBox, sz = new THREE.Vector3(), c = new THREE.Vector3();
  bb.getSize(sz); bb.getCenter(c);
  const mesh = new THREE.Mesh(geom, new THREE.MeshStandardMaterial({ color: new THREE.Color(color || '#38bdf8'), roughness: 0.4, metalness: 0.15 }));
  mesh.position.set(-c.x, -c.y, -c.z);
  thumbScene.add(mesh);
  const r = Math.max(1, sz.length() * 0.5), d = r / Math.sin(THREE.MathUtils.degToRad(15)) * 1.05;
  thumbCam.position.set(d * 0.62, -d * 0.62, d * 0.48);
  thumbCam.lookAt(0, 0, 0);
  thumbRenderer.render(thumbScene, thumbCam);
  const url = thumbRenderer.domElement.toDataURL('image/png');
  thumbScene.remove(mesh);
  mesh.material.dispose();
  return url;
}

let thumbChain = Promise.resolve();               // one STL at a time, so scrolling never floods the network
function thumbFor(p) {
  if (!p.stl_url) return Promise.resolve(null);
  if (thumbMem.has(p.stl_url)) return Promise.resolve(thumbMem.get(p.stl_url));
  thumbChain = thumbChain.then(async () => {
    if (thumbMem.has(p.stl_url)) return;
    await dbReady;
    let url = await dbGet(p.stl_url);
    if (!url) {
      const geom = cache.get(p.stl_url) || await loader.loadAsync(p.stl_url);
      cache.set(p.stl_url, geom);
      if (!geom.attributes.normal) geom.computeVertexNormals();
      url = renderThumb(geom, p.color);
      dbPut(p.stl_url, url);
    }
    thumbMem.set(p.stl_url, url);
  }).catch(() => {});
  return thumbChain.then(() => thumbMem.get(p.stl_url) || null);
}

const thumbObserver = new IntersectionObserver((entries) => {
  entries.forEach((en) => {
    if (!en.isIntersecting) return;
    thumbObserver.unobserve(en.target);
    const p = partById.get(en.target.dataset.pid);
    if (!p) return;
    thumbFor(p).then((url) => {
      if (!url || !en.target.isConnected) return;
      const dot = en.target.querySelector('.swatch');
      en.target.innerHTML = `<img alt="" src="${url}">`;
      if (dot) en.target.appendChild(dot);
    });
  });
}, { root: document.getElementById('partsList'), rootMargin: '200px' });

document.getElementById('vMeta').addEventListener('click', (e) => e.currentTarget.classList.toggle('open'));
document.getElementById('grpSel').addEventListener('change', (e) => { curGroup = e.target.value; renderList(); });
const dlPop = document.getElementById('dlPop');
document.getElementById('dlMenuBtn').addEventListener('click', (e) => { e.stopPropagation(); dlPop.hidden = !dlPop.hidden; });
dlPop.addEventListener('click', () => { dlPop.hidden = true; });
document.addEventListener('click', () => { dlPop.hidden = true; });
document.addEventListener('keydown', (e) => { if (e.key === 'Escape') dlPop.hidden = true; });
document.getElementById('q').addEventListener('input', renderList);
document.getElementById('tab3d').addEventListener('click', () => setMode('3d'));
document.getElementById('tab2d').addEventListener('click', () => setMode('2d'));
document.getElementById('zInBtn').addEventListener('click', () => applySvgZoom(svgZoom <= 1.02 ? 1.6 : svgZoom * 1.3));
document.getElementById('zOutBtn').addEventListener('click', () => applySvgZoom(svgZoom / 1.3));
document.getElementById('zFitBtn').addEventListener('click', () => applySvgZoom(1.0));

svgWrap.addEventListener('wheel', (e) => {
  if (viewMode !== '2d') return;
  e.preventDefault();
  const factor = e.deltaY < 0 ? 1.18 : 1 / 1.18;
  applySvgZoom(svgZoom * factor, e.clientX, e.clientY);
}, { passive: false });

let panState = null;
svgWrap.addEventListener('mousedown', (e) => {
  if (viewMode !== '2d' || e.button !== 0) return;
  panState = { x: e.clientX, y: e.clientY, sl: svgWrap.scrollLeft, st: svgWrap.scrollTop, moved: false };
  svgWrap.classList.add('dragging');
});
window.addEventListener('mousemove', (e) => {
  if (!panState) return;
  const dx = e.clientX - panState.x;
  const dy = e.clientY - panState.y;
  if (Math.hypot(dx, dy) > 4) panState.moved = true;
  if (panState.moved) {
    svgWrap.scrollLeft = panState.sl - dx;
    svgWrap.scrollTop = panState.st - dy;
  }
});
window.addEventListener('mouseup', (e) => {
  if (!panState) return;
  const wasClick = !panState.moved;
  panState = null;
  svgWrap.classList.remove('dragging');
  if (wasClick && (e.target === svgImg || e.target === svgWrap)) {
    applySvgZoom(svgZoom <= 1.02 ? 1.85 : 1.0, e.clientX, e.clientY);
  }
});
document.getElementById('copyAbsBtn').addEventListener('click', (e) => {
  if (activePart) copyText(activePart.abs_path, e.target);
});
document.getElementById('wireBtn').addEventListener('click', (e) => {
  wireOn = !wireOn;
  const b = e.currentTarget;
  b.classList.toggle('on', wireOn);
  b.title = wireOn ? 'Solid' : 'Wireframe';
  if (activePart && activePart.stl_url && cache.has(activePart.stl_url)) fitPart(cache.get(activePart.stl_url), activePart);
});
document.getElementById('rstBtn').addEventListener('click', () => {
  if (activePart && activePart.stl_url && cache.has(activePart.stl_url)) fitPart(cache.get(activePart.stl_url), activePart);
});

// ---- shareable URL: #part=R46B&view=2d&group=forklift&q=petg (also mirrored into the dashboard's URL when embedded)
let urlReady = false;
function urlState() {
  const sp = new URLSearchParams();
  if (activePart) sp.set('part', activePart.id);
  if (viewMode === '2d') sp.set('view', '2d');
  if (curGroup !== 'all') sp.set('group', curGroup);
  const q = document.getElementById('q').value.trim();
  if (q) sp.set('q', q);
  return sp.toString();
}
// push = a new history step (part, 3D / 2D, group); typing in search only replaces the current entry.
// Embedded in the dashboard the dashboard keeps the history (one URL, one Back button); on its own this page does.
let applying = false;                                  // restoring a state from history: do not write it back
let lastState = null;
function syncUrl(push = false) {
  if (!urlReady || applying) return;
  const st = urlState();
  if (st === lastState) return;
  lastState = st;
  if (window.parent !== window) { window.parent.postMessage({ type: 'rl5-parts-state', state: st, push }, location.origin); return; }
  history[push ? 'pushState' : 'replaceState'](null, '', location.pathname + (st ? '#' + st : ''));
}
function applyState(st) {                              // set search, group, part and 3D / 2D from a state string
  const sp = new URLSearchParams(st || '');
  applying = true;
  document.getElementById('q').value = sp.get('q') || '';
  curGroup = sp.get('group') || 'all';
  document.getElementById('grpSel').value = curGroup;
  renderList();
  const want = (sp.get('part') || '').toUpperCase();
  const p = findPartAny(want) || parts[0];
  if (p) {
    if (p.parent_id && !expandedBlocks.has(p.parent_id)) { expandedBlocks.add(p.parent_id); renderList(); }
    selectPart(p, sp.get('view') === '2d' ? '2d' : '3d');
    document.querySelector(`.prow2[data-id="${p.id}"]`)?.scrollIntoView({ block: 'center' });
  }
  lastState = urlState();
  applying = false;
}
window.addEventListener('popstate', () => { if (window.parent === window) applyState(location.hash.replace('#', '')); });
function shareLink() {
  const st = urlState();
  return window.parent !== window ? `${location.origin}/#print-parts${st ? '&' + st : ''}` : `${location.origin}${location.pathname}${st ? '#' + st : ''}`;
}
document.getElementById('copyLinkBtn').addEventListener('click', (e) => copyText(shareLink(), e.currentTarget));
let qTimer = null;
document.getElementById('q').addEventListener('input', () => { clearTimeout(qTimer); qTimer = setTimeout(() => syncUrl(false), 300); });
document.getElementById('grpSel').addEventListener('change', () => syncUrl(true));

window.addEventListener('message', (e) => {             // the dashboard restores a state (Back / Forward)
  if (e.origin !== location.origin || !e.data || e.data.type !== 'rl5-apply-state' || !parts.length) return;
  if (e.data.state !== urlState()) applyState(e.data.state);
});
window.addEventListener('message', (e) => {             // the dashboard forwards a click from a 3D view
  if (e.origin !== location.origin || !e.data || e.data.type !== 'rl5-select-part') return;
  const want = String(e.data.id).toUpperCase();
  const p = findPartAny(want);                       // a row, a split piece or a LEGO block
  if (!p) return;
  if (curGroup !== 'all' || document.getElementById('q').value) {           // make sure its row is in the list
    curGroup = 'all'; document.getElementById('grpSel').value = 'all'; document.getElementById('q').value = ''; renderList();
  }
  selectPart(p, '3d');
  document.querySelector(`.prow2[data-id="${p.id}"]`)?.scrollIntoView({ block: 'center' });
});

(async function start() {
  const res = await fetch('/api/print-parts');
  parts = await res.json();
  partById.clear();
  parts.forEach((p) => {
    partById.set(p.id, p);
    (p.blocks || []).forEach((b) => partById.set(b.id, b));
  });
  const sp = new URLSearchParams(location.hash.replace('#', ''));
  if (sp.get('q')) document.getElementById('q').value = sp.get('q');
  if (sp.get('group')) { curGroup = sp.get('group'); document.getElementById('grpSel').value = curGroup; }
  const want = (sp.get('part') || '').toUpperCase();
  const first = findPartAny(want) || parts[0];
  if (first && first.parent_id) expandedBlocks.add(first.parent_id);
  renderList();
  if (first) {
    selectPart(first, sp.get('view') === '2d' ? '2d' : undefined);
    document.querySelector(`.prow2[data-id="${first.id}"]`)?.scrollIntoView({ block: 'center' });
  }
  urlReady = true;
  syncUrl();
})();

function anim() { requestAnimationFrame(anim); controls.update(); renderer.render(scene, camera); }
anim();
</script>
</body>
</html>
"""


DASHBOARD_HTML = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8"/>
<meta name="viewport" content="width=device-width,initial-scale=1"/>
<title>RackLift5 · All-in-One Evolution Timeline Dashboard</title>
<style>
  :root{
    --bg:#090e1a;--panel:#0f172a;--panel2:#131d33;--border:#24324a;--text:#e2e8f0;--muted:#94a3b8;
    --accent:#38bdf8;--green:#10b981;--amber:#f59e0b;
  }
  *{box-sizing:border-box;margin:0;padding:0}
  html,body{height:100%;background:var(--bg);color:var(--text);font:13px/1.4 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif;overflow:hidden}
  .main{display:flex;height:100vh;width:100vw}

  /* Side-only Navigation & Timeline */
  aside{width:328px;background:var(--panel);border-right:1px solid var(--border);display:flex;flex-direction:column;flex-shrink:0;transition:width .2s}
  aside.collapsed{width:0;overflow:hidden;border-right:none}
  .side-top{padding:11px 12px 9px;border-bottom:1px solid var(--border);display:flex;flex-direction:column;gap:8px;flex-shrink:0}
  .brand-row{display:flex;align-items:center;justify-content:space-between;gap:8px}
  .brand{display:flex;align-items:center;gap:10px;min-width:0}
  .logo{width:34px;height:34px;border-radius:9px;display:grid;place-items:center;flex-shrink:0;filter:drop-shadow(0 2px 8px rgba(56,189,248,.22))}
  .logo img,.logo svg{width:34px;height:34px;display:block}
  .brand h1{display:flex;align-items:center;gap:6px;font-size:14px;font-weight:800;letter-spacing:.03em;color:#f8fafc;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
  .brand .vtag{font:700 10px ui-monospace,Menlo,monospace;letter-spacing:.04em;color:#7dd3fc;background:rgba(56,189,248,.14);border:1px solid rgba(56,189,248,.38);padding:1px 5px;border-radius:5px}
  .brand .codename{font:700 10.5px ui-monospace,Menlo,monospace;letter-spacing:.12em;color:#fb923c}
  .brand span{display:block;font-size:10.5px;color:var(--muted);letter-spacing:.01em}

  .tool-row{display:flex;align-items:center;gap:5px;flex-wrap:wrap}
  .abtn{background:#182338;color:#e2e8f0;border:1px solid var(--border);border-radius:6px;padding:4px 7px;font-size:11px;cursor:pointer;text-decoration:none;display:inline-flex;align-items:center;gap:4px}
  .abtn:hover{border-color:var(--accent);color:#fff}
  .abtn.on{background:#312e81;border-color:#818cf8;color:#fff}

  .status-line{display:flex;align-items:center;gap:6px;font-size:10.5px;color:#94a3b8}
  .dot{width:7px;height:7px;border-radius:50%;background:var(--amber);animation:pulse 1.2s infinite;flex-shrink:0}
  .dot.ready{background:var(--green);animation:none}
  @keyframes pulse{0%,100%{opacity:.4}50%{opacity:1}}

  .filters{display:grid;grid-template-columns:1fr 1fr;gap:4px}
  .view-pick{display:flex;flex-direction:column;gap:4px;font-size:10px;letter-spacing:.12em;color:#94a3b8;margin:2px 0 4px}
  .view-pick select{background:#152036;color:#e2e8f0;border:1px solid var(--border);border-radius:6px;padding:7px 8px;font-size:13px;letter-spacing:0;cursor:pointer}
  .view-note{margin:0 0 8px;color:#94a3b8;font-size:11.5px;line-height:1.4}
  .fbtn{background:#152036;color:#cbd5e1;border:1px solid var(--border);border-radius:6px;padding:4px 7px;font-size:10.5px;cursor:pointer;text-align:center;transition:.15s}
  .fbtn:hover{border-color:#475569;color:#fff}
  .fbtn.active{background:#0284c7;border-color:#38bdf8;color:#fff;font-weight:600}

  .timeline{flex:1;overflow-y:auto;padding:10px 10px 20px 18px;position:relative}
  .timeline::before{content:"";position:absolute;left:22px;top:14px;bottom:14px;width:2px;background:#22304a}
  .timeline::-webkit-scrollbar{width:5px}
  .timeline::-webkit-scrollbar-thumb{background:#293752;border-radius:3px}

  .card{position:relative;margin:0 0 9px 14px;padding:9px 10px;border-radius:9px;background:var(--panel2);border:1px solid var(--border);cursor:pointer;transition:.15s}
  .card::before{content:"";position:absolute;left:-15px;top:13px;width:9px;height:9px;border-radius:50%;background:#1e293b;border:2px solid #475569}
  .card.live::before{border-color:#22c55e}
  .card:hover{border-color:#4b648f}
  .card.active{background:#172542;border-color:#38bdf8;box-shadow:0 0 0 1px rgba(56,189,248,.28)}
  .card.active::before{background:#38bdf8;border-color:#e0f2fe}
  .card.hidden{display:none}
  .card-top{display:flex;align-items:center;justify-content:space-between;gap:6px;margin-bottom:3px}
  .card-step{font-family:ui-monospace,SFMono-Regular,Menlo,monospace;font-size:10.5px;color:var(--accent);font-weight:700}
  .tag{font-size:9.5px;padding:1.5px 6px;border-radius:999px;font-weight:600}
  .tag-legacy{background:rgba(148,163,184,.16);color:#cbd5e1;border:1px solid rgba(148,163,184,.35)}
  .tag-reusable{background:rgba(16,185,129,.16);color:#34d399;border:1px solid rgba(16,185,129,.35)}
  .tag-prototype{background:rgba(245,158,11,.16);color:#fbbf24;border:1px solid rgba(245,158,11,.35)}
  .tag-option1{background:rgba(99,102,241,.2);color:#a5b4fc;border:1px solid rgba(129,140,248,.4)}
  .card h3{font-size:12.5px;font-weight:600;color:#f8fafc;margin-bottom:3px}
  .card p{font-size:11px;color:#94a3b8;line-height:1.35;margin-bottom:5px}
  .meta-row{display:flex;align-items:center;justify-content:space-between;font-size:10px;color:#64748b;gap:6px}
  .meta-row code{color:#94a3b8;font-size:10px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}

  .card-extra{display:none;margin-top:7px;padding-top:7px;border-top:1px solid #263754}
  .card.active .card-extra{display:block}
  .card-notes{font-size:10.5px;color:#cbd5e1;line-height:1.35;margin-bottom:6px}
  .dep-wrap{display:flex;flex-wrap:wrap;gap:4px}
  .dep-chip{font-size:10px;padding:2px 6px;border-radius:5px;background:#0f172a;border:1px solid #2b3c5a;color:#cbd5e1;cursor:pointer}
  .dep-chip:hover{border-color:var(--accent);color:#fff}
  .dep-chip b{color:#7dd3fc;font-weight:600}

  /* Full-height 100vh 3D Viewport */
  .stage-area{position:relative;flex:1;min-width:0;height:100vh;background:#070b14;overflow:hidden}
  .stage-frame{position:absolute;inset:0;width:100%;height:100%;border:none;background:#090e1a;visibility:hidden;pointer-events:none;z-index:1}
  .stage-frame.active{visibility:visible;pointer-events:auto;z-index:5}
  .loading-overlay{position:absolute;inset:0;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:10px;background:#090e1a;color:#94a3b8;z-index:10;pointer-events:none;transition:opacity .2s}
  .loading-overlay.gone{opacity:0}
  .spinner{width:28px;height:28px;border:3px solid #1e293b;border-top-color:#38bdf8;border-radius:50%;animation:spin .8s linear infinite}
  @keyframes spin{to{transform:rotate(360deg)}}

  .reopen-tab{position:absolute;left:0;top:50%;transform:translateY(-50%);z-index:20;background:rgba(15,23,42,.92);color:#e2e8f0;
              border:1px solid var(--border);border-left:none;border-radius:0 8px 8px 0;padding:10px 6px;font-size:11px;cursor:pointer;display:none}
  .reopen-tab:hover{border-color:var(--accent);color:#fff}
  aside.collapsed + .stage-area .reopen-tab{display:block}

  /* Top bar: the nav is one slim row above the 3D view, left to right: brand | 3D view | pages | status | hide.
     The caret slides it up out of the way; the tab at the top centre brings it back. */
  .main{flex-direction:column}
  .main > aside{order:1;width:100%;height:auto;max-height:64px;border-right:none;border-bottom:1px solid var(--border);
                overflow:hidden;transition:max-height .22s ease}
  .main > aside.collapsed{width:100%;max-height:0;border-bottom:none}
  .main > .stage-area{order:2;flex:1;height:auto;min-height:0}
  .side-top{flex-direction:row;align-items:center;gap:10px;padding:8px 12px;border-bottom:none}
  .side-top .brand{padding-right:16px;margin-right:4px;border-right:1px solid var(--border)}
  .side-top .brand h1{font-size:14px}
  .view-pick{flex-direction:row;align-items:center;gap:8px;margin:0;white-space:nowrap}
  .view-pick select{min-width:240px;padding:6px 8px}
  .view-note{display:none}
  .ph{font-size:1.15em;vertical-align:-0.15em}
  /* page menu (shadcn-style dropdown): one trigger, grouped items with icon + description, check on the current page */
  .nav-menu{position:relative}
  .nav-trigger{display:flex;align-items:center;gap:8px;min-width:280px;background:#152036;color:#e2e8f0;border:1px solid var(--border);
               border-radius:8px;padding:6px 10px;font-size:13px;cursor:pointer;text-align:left}
  .nav-trigger:hover,.nav-trigger[aria-expanded="true"]{border-color:#475569;background:#1a2740}
  .nav-trigger .nav-label{flex:1;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
  .nav-trigger .ph-caret-up-down{color:#94a3b8}
  .nav-pop{position:fixed;z-index:100;min-width:320px;background:#0f172a;border:1px solid #273449;border-radius:10px;padding:4px;
           box-shadow:0 12px 32px rgba(0,0,0,.45)}
  .nav-pop[hidden]{display:none}
  .nav-group{padding:6px 8px 4px;font-size:10.5px;letter-spacing:.08em;text-transform:uppercase;color:#64748b}
  .nav-sep{height:1px;background:#1e293b;margin:4px -4px}
  .nav-item{display:grid;grid-template-columns:22px 1fr 16px;align-items:center;gap:6px;width:100%;padding:7px 8px;border:none;
            background:none;color:#e2e8f0;border-radius:6px;cursor:pointer;text-align:left;font-size:13px}
  .nav-item:hover,.nav-item:focus-visible{background:rgba(148,163,184,.12);outline:none}
  .nav-item .ph{font-size:17px;color:#94a3b8}
  .nav-item small{display:block;color:#64748b;font-size:11px;margin-top:1px}
  .nav-item .nav-check{visibility:hidden;color:#38bdf8}
  .nav-item.current .nav-check{visibility:visible}
  .nav-item.current > .ph:first-child{color:#38bdf8}
  .side-top .status-line{white-space:nowrap;margin-left:auto}
  .side-top #collapseBtn{padding:6px 8px}
  .reopen-tab{left:50%;top:0;bottom:auto;transform:translateX(-50%);border:1px solid var(--border);border-top:none;
              border-radius:0 0 8px 8px;padding:4px 14px}
  @media (max-width: 1000px){ .side-top .status-line{display:none} .side-top .brand span{display:none} .view-pick select{min-width:170px} }
</style>
<link rel="icon" type="image/svg+xml" href="/web/logo.svg"/>
<link rel="stylesheet" href="https://unpkg.com/@phosphor-icons/web@2.1.1/src/regular/style.css"/>  <!-- Phosphor Icons (regular) -->
</head>
<body>
<div class="main">
  <aside id="aside">
    <div class="side-top">
      <div class="brand" title="ASTIK · RackLift v5 — Data Lab, University of Colombo Physics Dept">
        <div class="logo"><img src="/web/logo.svg" alt="RackLift5 ASTIK logo"/></div>
        <div>
          <h1>RACKLIFT <em class="vtag" style="font-style:normal">v5</em> <em class="codename" style="font-style:normal">ASTIK</em></h1>
          <span id="stageCounter">Data Lab · UOC Physics · current design</span>
        </div>
      </div>

      <a id="popoutLink" hidden></a>
      <div class="nav-menu">
        <button id="navBtn" class="nav-trigger" aria-haspopup="menu" aria-expanded="false" title="Switch page">
          <i id="navIcon" class="ph ph-robot"></i><span id="navLabel" class="nav-label">Robot (current design)</span><i class="ph ph-caret-up-down"></i>
        </button>
        <div id="navPop" class="nav-pop" role="menu" hidden></div>
      </div>

      <div class="status-line" title="Stages load dynamically on demand; hovering a card prefetches its STLs into browser cache">
        <span id="cacheDot" class="dot ready"></span>
        <span id="cacheText">On-demand · 1 WebGL active</span>
      </div>
      <button id="collapseBtn" class="abtn" title="Hide the bar"><i class="ph ph-caret-up"></i></button>
    </div>

    <div id="timeline" class="timeline" hidden></div>
  </aside>

  <section id="canvasStack" class="stage-area">
    <button id="reopenBtn" class="reopen-tab" title="Show the bar"><i class="ph ph-caret-down"></i> RackLift5 Docs</button>
    <div id="loadingOverlay" class="loading-overlay">
      <div class="spinner"></div>
      <span id="loadingText">Loading 3D workspace…</span>
    </div>
  </section>
</div>

<script>
let STAGES = [];
let activeId = null;
let activeFilter = 'all';
let maxLiveFrames = 1; // Dynamic on-demand: 1 active WebGL context by default (toggleable to 3-slot LRU)
const frames = new Map();
const lruOrder = [];
const prefetchedIds = new Set();

const asideEl = document.getElementById('aside');
const timelineEl = document.getElementById('timeline');
const canvasStack = document.getElementById('canvasStack');
const loadingOverlay = document.getElementById('loadingOverlay');
const loadingText = document.getElementById('loadingText');
const cacheDot = document.getElementById('cacheDot');
const cacheText = document.getElementById('cacheText');

function tagClass(cat) {
  if (cat === 'legacy') return 'tag-legacy';
  if (cat === 'reusable') return 'tag-reusable';
  if (cat === 'prototype') return 'tag-prototype';
  return 'tag-option1';
}

function updateLiveIndicators() {
  document.querySelectorAll('.card').forEach((el) => {
    el.classList.toggle('live', frames.has(el.dataset.id));
  });
  cacheText.textContent = `On-demand · ${frames.size} WebGL active · ${prefetchedIds.size}/${STAGES.length} cached`;
}

async function prefetchStageStls(id) {
  if (prefetchedIds.has(id)) return;
  const st = STAGES.find((s) => s.id === id);
  if (!st) return;
  prefetchedIds.add(id);
  const queue = [...st.stl_urls];
  const workers = Array.from({ length: Math.min(6, queue.length || 1) }, async () => {
    while (queue.length) {
      const url = queue.shift();
      try { await fetch(url); } catch (_) {}
    }
  });
  await Promise.all(workers);
  updateLiveIndicators();
}

function touchLru(id) {
  const idx = lruOrder.indexOf(id);
  if (idx >= 0) lruOrder.splice(idx, 1);
  lruOrder.push(id);
  while (lruOrder.length > maxLiveFrames) {
    const evictId = lruOrder.shift();
    if (evictId === activeId) {
      lruOrder.push(evictId);
      break;
    }
    const fr = frames.get(evictId);
    if (fr) {
      fr.src = 'about:blank';
      fr.remove();
      frames.delete(evictId);
    }
  }
  updateLiveIndicators();
}

function ensureFrame(id) {
  if (frames.has(id)) {
    touchLru(id);
    return frames.get(id);
  }
  const fr = document.createElement('iframe');
  fr.className = 'stage-frame';
  fr.dataset.id = id;
  fr.src = '/stage/' + id + '/';
  fr.addEventListener('load', () => {
    if (id === activeId) loadingOverlay.classList.add('gone');
  });
  canvasStack.appendChild(fr);
  frames.set(id, fr);
  prefetchedIds.add(id);
  touchLru(id);
  return fr;
}

// one history step per page switch; Back / Forward (popstate) re-opens the page from the URL
let fromHistory = false;
function setHash(h) {
  if (fromHistory || location.hash === h) return;
  history.pushState(null, '', h);
}

function selectStage(id) {
  const st = STAGES.find((s) => s.id === id);
  if (!st) return;
  updateViewPicker(id);
  activeId = id;
  setHash('#' + id);
  const ppFr = document.getElementById('printPartsFrame');
  if (ppFr) ppFr.classList.remove('active');
  const dgFr = document.getElementById('diagFrame');
  if (dgFr) dgFr.classList.remove('active');
  document.getElementById('buyFrame')?.classList.remove('active');
  document.getElementById('circuitFrame')?.classList.remove('active');
  document.getElementById('pcbFrame')?.classList.remove('active');
  document.getElementById('datasheetsFrame')?.classList.remove('active');

  document.querySelectorAll('.card').forEach((c) => c.classList.toggle('active', c.dataset.id === id));
  const activeCard = document.querySelector(`.card[data-id="${id}"]`);
  if (activeCard) activeCard.scrollIntoView({ block: 'nearest', behavior: 'smooth' });

  document.getElementById('popoutLink').href = `/stage/${id}/`;

  if (!frames.has(id)) {
    loadingText.textContent = `Loading ${st.step} · ${st.title} (${st.stl_count} STLs)…`;
    loadingOverlay.classList.remove('gone');
  } else {
    loadingOverlay.classList.add('gone');
  }

  const targetFr = ensureFrame(id);
  frames.forEach((fr, fid) => {
    fr.classList.toggle('active', fid === id);
  });
  if (targetFr.contentDocument && targetFr.contentDocument.readyState === 'complete') {
    loadingOverlay.classList.add('gone');
  }
}

function applyFilter(filter) {
  activeFilter = filter;
  document.querySelectorAll('.fbtn').forEach((b) => b.classList.toggle('active', b.dataset.filter === filter));
  let shown = 0;
  STAGES.forEach((st) => {
    const match = filter === 'all' || st.category === filter;
    document.querySelector(`.card[data-id="${st.id}"]`)?.classList.toggle('hidden', !match);
    if (match) shown++;
  });
  document.getElementById('stageCounter').textContent = `Official docs · ${shown} views`;
  if (activeId) {
    const cur = STAGES.find((s) => s.id === activeId);
    if (cur && filter !== 'all' && cur.category !== filter) {
      const first = STAGES.find((s) => s.category === filter);
      if (first) selectStage(first.id);
    }
  }
}

// page menu: every page in one dropdown (3D views, then documents); the robot view + its parts tree covers most needs
const PAGES = [];          // {id, label, icon, note, group, open()}
const STAGE_ICONS = { robot: 'ph-robot', pod_detail: 'ph-gear-six', forklift_detail: 'ph-package', facility: 'ph-warehouse' };
const navBtn = document.getElementById('navBtn'), navPop = document.getElementById('navPop');
function buildNav() {
  PAGES.length = 0;
  STAGES.forEach((st) => PAGES.push({ id: st.id, group: '3D views', icon: STAGE_ICONS[st.id] || 'ph-cube',
    label: st.title.replace('RackLift5 Robot (current design)', 'Robot (current design)').replace('Detail: ', ''),
    note: st.badge, open: () => selectStage(st.id) }));
  PAGES.push({ id: 'print-parts', group: 'Documents', icon: 'ph-printer', label: 'Print & Build Parts',
    note: 'every STL, 2D drawing and build note', open: () => openPrintParts() });
  PAGES.push({ id: 'buy-list', group: 'Documents', icon: 'ph-shopping-cart', label: 'Buy list',
    note: 'everything to buy or have made, with pictures', open: () => openBuyList() });
  PAGES.push({ id: 'circuit', group: 'Documents', icon: 'ph-circuitry', label: 'Circuit',
    note: 'block diagram: what each part needs', open: () => openCircuit() });
  PAGES.push({ id: 'pcb', group: 'Documents', icon: 'ph-cpu', label: 'PCB',
    note: 'leg board: 3D, copper, checks, files', open: () => openPcb() });
  PAGES.push({ id: 'datasheets', group: 'Documents', icon: 'ph-books', label: 'Datasheets',
    note: 'why each part, limits, all PDFs', open: () => openDatasheets() });
  PAGES.push({ id: 'diagnostics', group: 'Documents', icon: 'ph-stethoscope', label: 'Diagnostics',
    note: 'self-test, calibration, trouble codes', open: () => openDiagnostics() });
  let html = '', group = '';
  PAGES.forEach((p, i) => {
    if (p.group !== group) { if (group) html += '<div class="nav-sep"></div>'; html += `<div class="nav-group">${p.group}</div>`; group = p.group; }
    html += `<button class="nav-item" role="menuitem" data-i="${i}"><i class="ph ${p.icon}"></i>` +
            `<span>${p.label}<small>${p.note}</small></span><i class="ph ph-check nav-check"></i></button>`;
  });
  navPop.innerHTML = html;
}
function openNav(open) {
  navPop.hidden = !open;
  navBtn.setAttribute('aria-expanded', String(open));
  if (open) {
    const r = navBtn.getBoundingClientRect();
    navPop.style.left = r.left + 'px';
    navPop.style.top = (r.bottom + 6) + 'px';
    navPop.style.minWidth = Math.max(320, r.width) + 'px';
    (navPop.querySelector('.nav-item.current') || navPop.querySelector('.nav-item'))?.focus();
  }
}
navBtn.addEventListener('click', (e) => { e.stopPropagation(); openNav(navPop.hidden); });
navPop.addEventListener('click', (e) => {
  const it = e.target.closest('.nav-item');
  if (!it) return;
  openNav(false);
  PAGES[Number(it.dataset.i)].open();
});
navPop.addEventListener('keydown', (e) => {               // arrow keys move between items, Esc closes
  const items = [...navPop.querySelectorAll('.nav-item')], k = items.indexOf(document.activeElement);
  if (e.key === 'ArrowDown') { e.preventDefault(); items[(k + 1) % items.length].focus(); }
  if (e.key === 'ArrowUp') { e.preventDefault(); items[(k - 1 + items.length) % items.length].focus(); }
});
document.addEventListener('keydown', (e) => { if (e.key === 'Escape') openNav(false); });
document.addEventListener('click', (e) => { if (!navPop.hidden && !navPop.contains(e.target)) openNav(false); });
window.addEventListener('blur', () => openNav(false));    // a click into a 3D view (iframe) closes the menu
function updateViewPicker(id) {
  const p = PAGES.find((x) => x.id === id);
  if (p) {
    document.getElementById('navLabel').textContent = p.label;
    document.getElementById('navIcon').className = 'ph ' + p.icon;
  }
  navPop.querySelectorAll('.nav-item').forEach((el) => el.classList.toggle('current', PAGES[Number(el.dataset.i)].id === id));
}

async function init() {
  const res = await fetch('/api/stages');
  STAGES = await res.json();
  buildNav();

  STAGES.forEach((st) => {
    const card = document.createElement('div');
    card.className = 'card';
    card.dataset.id = st.id;

    const depChips = [
      ...st.uses.map((tid) => ({ lbl: 'Uses', tid })),
      ...st.used_by.map((tid) => ({ lbl: 'Used by', tid })),
    ].map(({ lbl, tid }) => {
      const t = STAGES.find((x) => x.id === tid);
      return t ? `<button class="dep-chip" data-jump="${tid}">${lbl}: <b>${t.step} ${t.title.split(' ')[0]}</b></button>` : '';
    }).join('');

    card.innerHTML = `
      <div class="card-top">
        <span class="card-step">VIEW ${st.step}</span>
        <span class="tag ${tagClass(st.category)}">${st.badge}</span>
      </div>
      <h3>${st.title}</h3>
      <p>${st.summary}</p>
      <div class="meta-row">
        <code>${st.cad_files.join(', ')}</code>
        <span>${st.stl_count} STLs</span>
      </div>
      <div class="card-extra">
        <div class="card-notes">${st.notes}</div>
        ${depChips ? `<div class="dep-wrap">${depChips}</div>` : ''}
      </div>
    `;
    let hoverTimer = null;
    card.addEventListener('mouseenter', () => {
      hoverTimer = setTimeout(() => prefetchStageStls(st.id), 90);
    });
    card.addEventListener('mouseleave', () => {
      if (hoverTimer) { clearTimeout(hoverTimer); hoverTimer = null; }
    });
    card.addEventListener('click', (e) => {
      const jump = e.target.closest('button[data-jump]');
      if (jump) {
        e.stopPropagation();
        selectStage(jump.dataset.jump);
        return;
      }
      selectStage(st.id);
    });
    timelineEl.appendChild(card);
  });

  applyHash(true);
}

// shareable URL: #<page>[&<page state>], e.g. #print-parts&part=R46B&view=2d (the parts page owns its state)
function applyHash(first = false) {
  const [hashId, ...rest] = window.location.hash.replace('#', '').split('&');
  const state = rest.join('&');
  fromHistory = true;                                 // opening a page from the URL must not add a history step
  try {
    if (hashId === 'print-parts') {
      const fr = document.getElementById('printPartsFrame');
      openPrintParts(state);
      if (!first && fr && fr.contentWindow) fr.contentWindow.postMessage({ type: 'rl5-apply-state', state }, location.origin);
    } else if (hashId === 'buy-list') {
      openBuyList();
    } else if (hashId === 'circuit') {
      openCircuit();
    } else if (hashId === 'pcb') {
      openPcb();
    } else if (hashId === 'datasheets') {
      openDatasheets(state);
    } else if (hashId === 'diagnostics') {
      openDiagnostics();
    } else {
      const id = STAGES.some((s) => s.id === hashId) ? hashId : 'robot';
      selectStage(id);
      if (first && hashId !== id) history.replaceState(null, '', '#' + id);
    }
  } finally { fromHistory = false; }
}
window.addEventListener('popstate', () => applyHash());

let lastPartsState = '';                              // the parts page's state, so reopening it from the menu keeps the part
function openPrintParts(state) {
  if (state === undefined) state = lastPartsState;
  setHash('#print-parts' + (state ? '&' + state : ''));
  updateViewPicker('print-parts');
  document.querySelectorAll('.card').forEach((c) => c.classList.remove('active'));
  const dgFr = document.getElementById('diagFrame');
  if (dgFr) dgFr.classList.remove('active');
  document.getElementById('buyFrame')?.classList.remove('active');
  document.getElementById('circuitFrame')?.classList.remove('active');
  document.getElementById('pcbFrame')?.classList.remove('active');
  document.getElementById('datasheetsFrame')?.classList.remove('active');
  document.getElementById('popoutLink').href = '/print-parts/';
  frames.forEach((fr) => fr.classList.remove('active'));
  let ppFr = document.getElementById('printPartsFrame');
  if (!ppFr) {
    loadingText.textContent = 'Loading 3D Print Parts Inventory…';
    loadingOverlay.classList.remove('gone');
    ppFr = document.createElement('iframe');
    ppFr.id = 'printPartsFrame';
    ppFr.className = 'stage-frame';
    ppFr.src = '/print-parts/' + (state ? '#' + state : '');
    ppFr.addEventListener('load', () => loadingOverlay.classList.add('gone'));
    canvasStack.appendChild(ppFr);
  } else {
    loadingOverlay.classList.add('gone');
  }
  ppFr.classList.add('active');
}

// a 3D view asks to show a part in the catalog (click on a part)
window.addEventListener('message', (e) => {
  if (e.origin !== location.origin || !e.data || e.data.type !== 'rl5-open-part') return;
  const fr = document.getElementById('printPartsFrame');
  openPrintParts('part=' + encodeURIComponent(e.data.id));
  if (fr && fr.contentWindow) fr.contentWindow.postMessage({ type: 'rl5-select-part', id: e.data.id }, location.origin);
});
// the parts page reports its state (part, 2D / 3D, group, search) so the dashboard URL can be shared as is
window.addEventListener('message', (e) => {
  if (e.origin !== location.origin || !e.data || e.data.type !== 'rl5-parts-state') return;
  lastPartsState = e.data.state || '';
  if (!location.hash.startsWith('#print-parts')) return;
  const h = '#print-parts' + (e.data.state ? '&' + e.data.state : '');
  if (h !== location.hash) history[e.data.push ? 'pushState' : 'replaceState'](null, '', h);
});

// BUY LIST page (sim/view_buy_list.py): docs/SHOPPING_LIST.md as picture cards
function openBuyList() {
  setHash('#buy-list');
  updateViewPicker('buy-list');
  document.getElementById('popoutLink').href = '/buy-list/';
  frames.forEach((fr) => fr.classList.remove('active'));
  for (const id of ['printPartsFrame', 'diagFrame', 'circuitFrame', 'pcbFrame', 'datasheetsFrame']) document.getElementById(id)?.classList.remove('active');
  let fr = document.getElementById('buyFrame');
  if (!fr) {
    fr = document.createElement('iframe');
    fr.id = 'buyFrame';
    fr.className = 'stage-frame';
    fr.src = '/buy-list/';
    canvasStack.appendChild(fr);
  }
  loadingOverlay.classList.add('gone');
  fr.classList.add('active');
}

// CIRCUIT page (sim/view_circuit.py): block diagram from docs/hardware/circuit.json
function openCircuit() {
  setHash('#circuit');
  updateViewPicker('circuit');
  document.querySelectorAll('.card').forEach((c) => c.classList.remove('active'));
  document.getElementById('popoutLink').href = '/circuit/';
  frames.forEach((fr) => fr.classList.remove('active'));
  for (const id of ['printPartsFrame', 'diagFrame', 'buyFrame', 'pcbFrame', 'datasheetsFrame']) document.getElementById(id)?.classList.remove('active');
  let fr = document.getElementById('circuitFrame');
  if (!fr) {
    fr = document.createElement('iframe');
    fr.id = 'circuitFrame';
    fr.className = 'stage-frame';
    fr.src = '/circuit/';
    canvasStack.appendChild(fr);
  }
  loadingOverlay.classList.add('gone');
  fr.classList.add('active');
}

// PCB page (sim/view_pcb.py): boards made by pcb/make_pcb.py (sim/build/pcb/)
function openPcb() {
  setHash('#pcb');
  updateViewPicker('pcb');
  document.querySelectorAll('.card').forEach((c) => c.classList.remove('active'));
  document.getElementById('popoutLink').href = '/pcb/';
  frames.forEach((fr) => fr.classList.remove('active'));
  for (const id of ['printPartsFrame', 'diagFrame', 'buyFrame', 'circuitFrame', 'datasheetsFrame']) document.getElementById(id)?.classList.remove('active');
  let fr = document.getElementById('pcbFrame');
  if (!fr) {
    fr = document.createElement('iframe');
    fr.id = 'pcbFrame';
    fr.className = 'stage-frame';
    fr.src = '/pcb/';
    canvasStack.appendChild(fr);
  }
  loadingOverlay.classList.add('gone');
  fr.classList.add('active');
}

// DATASHEETS page (sim/view_datasheets.py): PDFs + why each part; #datasheets&C_6VC opens one part
function openDatasheets(state) {
  setHash('#datasheets' + (state ? '&' + state : ''));
  updateViewPicker('datasheets');
  document.querySelectorAll('.card').forEach((c) => c.classList.remove('active'));
  document.getElementById('popoutLink').href = '/datasheets/' + (state ? '#' + state : '');
  frames.forEach((fr) => fr.classList.remove('active'));
  for (const id of ['printPartsFrame', 'diagFrame', 'buyFrame', 'circuitFrame', 'pcbFrame']) document.getElementById(id)?.classList.remove('active');
  let fr = document.getElementById('datasheetsFrame');
  if (!fr) {
    fr = document.createElement('iframe');
    fr.id = 'datasheetsFrame';
    fr.className = 'stage-frame';
    fr.src = '/datasheets/' + (state ? '#' + state : '');
    canvasStack.appendChild(fr);
  } else if (state) fr.contentWindow.location.hash = state;
  loadingOverlay.classList.add('gone');
  fr.classList.add('active');
}

// DIAGNOSTICS page (sim/view_diagnostics.py): the robot's report, polled live
function openDiagnostics() {
  setHash('#diagnostics');
  updateViewPicker('diagnostics');
  document.querySelectorAll('.card').forEach((c) => c.classList.remove('active'));
  document.getElementById('popoutLink').href = '/diagnostics/';
  frames.forEach((fr) => fr.classList.remove('active'));
  const ppFr = document.getElementById('printPartsFrame');
  if (ppFr) ppFr.classList.remove('active');
  document.getElementById('buyFrame')?.classList.remove('active');
  document.getElementById('circuitFrame')?.classList.remove('active');
  document.getElementById('pcbFrame')?.classList.remove('active');
  document.getElementById('datasheetsFrame')?.classList.remove('active');
  let dgFr = document.getElementById('diagFrame');
  if (!dgFr) {
    dgFr = document.createElement('iframe');
    dgFr.id = 'diagFrame';
    dgFr.className = 'stage-frame';
    dgFr.src = '/diagnostics/';
    canvasStack.appendChild(dgFr);
  }
  loadingOverlay.classList.add('gone');
  dgFr.classList.add('active');
}

document.querySelectorAll('.fbtn').forEach((btn) => {
  btn.addEventListener('click', () => applyFilter(btn.dataset.filter));
});


document.getElementById('collapseBtn').addEventListener('click', () => asideEl.classList.add('collapsed'));
document.getElementById('reopenBtn').addEventListener('click', () => asideEl.classList.remove('collapsed'));


init();
</script>
</body>
</html>
"""


WATCH_JS = """<script>
/* auto-refresh (gentle): every 4 s ask the server if any model file changed. If it did, reload only the ACTIVE
   stage frame (never the whole dashboard, never while a frame is still loading). Add ?norefresh=1 to turn it off. */
(function () {
  if (/[?&]norefresh=1/.test(location.search)) return;
  let fp = null;
  async function tick() {
    try {
      const r = await fetch('/api/fingerprint', { cache: 'no-store' });
      const j = await r.json();
      if (fp === null) fp = j.fp;
      else if (j.fp !== fp) {
        fp = j.fp;
        const fr = document.querySelector('iframe.stage-frame.active');
        if (fr && fr.contentDocument && fr.contentDocument.readyState === 'complete') fr.contentWindow.location.reload();
      }
    } catch (e) { /* server restarting */ }
    setTimeout(tick, 4000);
  }
  setTimeout(tick, 4000);
})();
</script>
"""


def _with_watcher(html: str) -> str:
    return html.replace("</body>", WATCH_JS + "</body>", 1) if "</body>" in html else html + WATCH_JS


def _watch_dirs() -> list:
    """Folders whose STL files the dashboard shows: every stage mount + all component models."""
    dirs = {os.path.join(ROOT, "models", "components"), os.path.join(ROOT, "models")}
    for s_ in STAGES:
        for folder in s_["mounts"].values():
            dirs.add(folder)
    return sorted(d for d in dirs if os.path.isdir(d))


_FP_CACHE = {"t": 0.0, "fp": ""}


def model_fingerprint() -> str:
    now = time.time()
    if now - _FP_CACHE["t"] < 3.0 and _FP_CACHE["fp"]:
        return _FP_CACHE["fp"]
    _FP_CACHE["fp"] = _model_fingerprint(); _FP_CACHE["t"] = now
    return _FP_CACHE["fp"]


def _model_fingerprint() -> str:
    """Hash of (path, modified time, size) of every .stl/.json under the watched folders. Pure os.stat polling -
    works the same on macOS, Windows and Linux (no inotify / FSEvents / watchdog needed)."""
    import hashlib
    h = hashlib.md5()
    seen = set()
    for d in _watch_dirs():
        for dp, _dn, fns in os.walk(d):
            for fn in sorted(fns):
                if not fn.lower().endswith((".stl", ".json")):
                    continue
                path = os.path.join(dp, fn)
                if path in seen:
                    continue
                seen.add(path)
                try:
                    st = os.stat(path)
                except OSError:
                    continue
                h.update(f"{path}|{st.st_mtime_ns}|{st.st_size}".encode())
    return h.hexdigest()


def make_handler(manifest: list, print_parts: list, print_by_rel: dict, svg_by_name: dict, dxf_by_name: dict):
    manifest_bytes = json.dumps(manifest).encode("utf-8")
    print_bytes = json.dumps(print_parts).encode("utf-8")
    print_html_bytes = _with_watcher(PRINT_PARTS_HTML).encode("utf-8")
    dash_html_bytes = _with_watcher(DASHBOARD_HTML).encode("utf-8")
    state = {"fp": model_fingerprint()}
    lock = threading.Lock()

    def refresh_if_changed() -> str:
        """Rebuild the file lists (stages, print parts, cached viewer pages) when a model file changed."""
        nonlocal manifest_bytes, print_bytes
        global _BOOT_TAG
        fp = model_fingerprint()
        with lock:
            if fp != state["fp"]:
                _BOOT_TAG = int(time.time())                       # new ?v= tag -> browsers refetch the STLs
                _VIEWER_HTML_CACHE.clear()
                new_manifest = collect_stage_manifest()
                new_parts, new_by_rel, new_svg, new_dxf = collect_print_parts()
                manifest_bytes = json.dumps(new_manifest).encode("utf-8")
                print_bytes = json.dumps(new_parts).encode("utf-8")
                for dst, src in ((print_by_rel, new_by_rel), (svg_by_name, new_svg), (dxf_by_name, new_dxf)):
                    dst.clear(); dst.update(src)
                state["fp"] = fp
        return state["fp"]

    class DashboardHandler(http.server.BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            pass

        def finish(self):
            try:
                super().finish()
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                pass

        def _send_bytes(self, body: bytes, ctype: str, cache_control: str):
            try:
                self.send_response(200)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", cache_control)
                self.end_headers()
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                pass

        def do_GET(self):
            path = urllib.parse.urlparse(self.path).path

            if path == "/" or path == "/index.html":
                return self._send_bytes(dash_html_bytes, "text/html; charset=utf-8", "no-cache")

            if path == "/favicon.ico":
                ico_path = os.path.join(HERE, "web", "logo.svg")
                if os.path.isfile(ico_path):
                    return self._send_bytes(open(ico_path, "rb").read(), "image/svg+xml", "no-cache")
                return self.send_error(404)

            if path == "/api/fingerprint":
                return self._send_bytes(json.dumps({"fp": refresh_if_changed()}).encode("utf-8"),
                                        "application/json; charset=utf-8", "no-store")

            if path == "/api/stages":
                return self._send_bytes(manifest_bytes, "application/json; charset=utf-8", "no-cache")

            if path == "/print-parts" or path == "/print-parts/":
                return self._send_bytes(print_html_bytes, "text/html; charset=utf-8", "no-cache")

            if path == "/buy-list" or path == "/buy-list/":
                return self._send_bytes(BUY_HTML.encode("utf-8"), "text/html; charset=utf-8", "no-cache")

            if path == "/api/buy-list":
                return self._send_bytes(read_buy_items(), "application/json; charset=utf-8", "no-store")

            if path.startswith("/buy-stl/"):
                fpath = buy_stl_path(urllib.parse.unquote(path[len("/buy-stl/"):]))
                if not fpath:
                    self.send_error(404, "Model not found")
                    return
                with open(fpath, "rb") as f:
                    return self._send_bytes(f.read(), "application/octet-stream", "no-cache")

            if path == "/circuit" or path == "/circuit/":
                return self._send_bytes(CIRCUIT_HTML.encode("utf-8"), "text/html; charset=utf-8", "no-cache")

            if path == "/api/circuit":
                return self._send_bytes(read_circuit(), "application/json; charset=utf-8", "no-store")

            if path == "/datasheets" or path == "/datasheets/":
                return self._send_bytes(DATASHEETS_HTML.encode("utf-8"), "text/html; charset=utf-8", "no-cache")

            if path == "/api/datasheets":
                return self._send_bytes(read_datasheets(), "application/json; charset=utf-8", "no-store")

            if path.startswith("/datasheet-files/"):
                found = datasheet_file(urllib.parse.unquote(path[len("/datasheet-files/"):]))
                if not found:
                    self.send_error(404, "File not found")
                    return
                with open(found[0], "rb") as f:
                    return self._send_bytes(f.read(), found[1], "no-cache")

            if path == "/pcb" or path == "/pcb/":
                return self._send_bytes(PCB_HTML.encode("utf-8"), "text/html; charset=utf-8", "no-cache")

            if path == "/api/pcb":
                return self._send_bytes(read_boards(), "application/json; charset=utf-8", "no-store")

            if path.startswith("/pcb-files/"):
                fpath = board_file(urllib.parse.unquote(path[len("/pcb-files/"):]))
                if not fpath:
                    self.send_error(404, "File not found")
                    return
                ctype = {".svg": "image/svg+xml", ".pdf": "application/pdf", ".glb": "model/gltf-binary",
                         ".zip": "application/zip"}.get(os.path.splitext(fpath)[1], "application/octet-stream")
                with open(fpath, "rb") as f:
                    return self._send_bytes(f.read(), ctype, "no-cache")

            if path == "/diagnostics" or path == "/diagnostics/":
                return self._send_bytes(DIAG_HTML.encode("utf-8"), "text/html; charset=utf-8", "no-cache")

            if path == "/api/diag":
                body, _found = read_report()
                return self._send_bytes(body, "application/json; charset=utf-8", "no-store")

            if path == "/api/print-parts":
                return self._send_bytes(print_bytes, "application/json; charset=utf-8", "no-cache")

            if path.startswith("/print-stl/"):
                rel = urllib.parse.unquote(path[len("/print-stl/"):])
                fpath = print_by_rel.get(rel)
                if not fpath or not os.path.isfile(fpath):
                    self.send_error(404, "Print STL not found")
                    return
                with open(fpath, "rb") as f:
                    data = f.read()
                return self._send_bytes(data, "application/octet-stream", "no-store")

            if path.startswith("/docs-drawing/"):
                fname = urllib.parse.unquote(path[len("/docs-drawing/"):])
                fpath = svg_by_name.get(fname)
                if not fpath or not os.path.isfile(fpath):
                    self.send_error(404, "Drawing SVG not found")
                    return
                with open(fpath, "rb") as f:
                    data = f.read()
                return self._send_bytes(data, "image/svg+xml; charset=utf-8", "no-cache")

            if path.startswith("/docs-dxf/"):
                fname = urllib.parse.unquote(path[len("/docs-dxf/"):])
                fpath = dxf_by_name.get(fname)
                if not fpath or not os.path.isfile(fpath):
                    self.send_error(404, "Drawing DXF not found")
                    return
                with open(fpath, "rb") as f:
                    data = f.read()
                return self._send_bytes(data, "application/dxf", "no-cache")

            if path.startswith("/web/"):                 # shared JS / SVG assets for the viewers (sim/web/*.js, *.svg)
                fname = os.path.basename(urllib.parse.unquote(path))
                fpath = os.path.join(HERE, "web", fname)
                if not fname.endswith((".js", ".svg")) or not os.path.isfile(fpath):
                    self.send_error(404, "Component not found")
                    return
                with open(fpath, "rb") as f:
                    data = f.read()
                ctype = "image/svg+xml" if fname.endswith(".svg") else "text/javascript; charset=utf-8"
                return self._send_bytes(data, ctype, "no-cache")
            if path.startswith("/stage/"):
                rest = path[len("/stage/"):]
                parts = rest.split("/", 1)
                sid = parts[0]
                sub = parts[1] if len(parts) > 1 else ""
                stage = STAGE_BY_ID.get(sid)
                if not stage:
                    self.send_error(404, "Unknown stage")
                    return

                if sub == "" or sub == "index.html":
                    html = load_stage_html(stage)
                    return self._send_bytes(html.encode("utf-8"), "text/html; charset=utf-8", "no-cache")

                # Match mounted STL directories (/meshes/, /meshes_pod/, /meshes_env/, /meshes_body/, /meshes_full/)
                sub_slash = "/" + sub
                for mount_prefix, folder in stage["mounts"].items():
                    if sub_slash.startswith(mount_prefix):
                        rel = sub_slash[len(mount_prefix):]
                        safe_dir = os.path.realpath(folder)
                        fpath = os.path.realpath(os.path.join(safe_dir, rel))
                        if not fpath.startswith(safe_dir + os.sep) or not os.path.isfile(fpath):
                            self.send_error(404, "Mesh not found")
                            return
                        with open(fpath, "rb") as f:
                            data = f.read()
                        return self._send_bytes(data, "application/octet-stream", "no-store")

            self.send_error(404)

    return DashboardHandler


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description="RackLift5 All-in-One Evolution Timeline Dashboard")
    parser.add_argument("--port", type=int, default=8860, help="Starting TCP port to bind (default 8860)")
    parser.add_argument("--no-open", action="store_true", help="Do not open browser automatically")
    args = parser.parse_args()

    manifest = collect_stage_manifest()
    print_parts, print_by_rel, svg_by_name, dxf_by_name = collect_print_parts()
    handler_cls = make_handler(manifest, print_parts, print_by_rel, svg_by_name, dxf_by_name)
    socketserver.ThreadingTCPServer.allow_reuse_address = True
    srv = None
    bound_port = args.port
    for port in range(args.port, args.port + 20):
        try:
            srv = http.server.ThreadingHTTPServer(("127.0.0.1", port), handler_cls)
            bound_port = port
            break
        except OSError:
            continue
    if srv is None:
        raise RuntimeError(f"No free port in {args.port}..{args.port + 19}")

    url = f"http://127.0.0.1:{bound_port}/"
    total_stls = sum(m["stl_count"] for m in manifest)
    print(f"RackLift5 All-in-One Timeline Dashboard ({len(manifest)} stages, {total_stls} STLs) -> {url}")
    if not args.no_open:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")


if __name__ == "__main__":
    main()
