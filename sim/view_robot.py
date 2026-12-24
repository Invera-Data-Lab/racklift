"""RackLift5 robot view - the whole current robot in one scene (official docs, dashboard view "robot").

Dual Option 1 swivel legs (H1 upper, H2 lower, mirrored) with the deadbolt trigger cams, column + leg hoods, body
collar + battery pod, load-cell tray, the embedded CNC4759-A two-stage forklift, and the rack: 2020 rails + in-slot
racks, 4 crossing turntables with the Center-Presence deadbolt, mounts and the 2-bay shelf racks.

Hovering a part shows its tree label next to the cursor (sim/web/hover_label.js); a click opens it in Print & Build Parts.
The exploded view is a step-by-step disassembly in service order (sim/web/disassembly.js, DISASSEMBLY below; ?explode=N).
Every part is listed in a parts tree (sim/web/part_tree.js) grouped as Robot > Legs > H1 > ... and Rack > Crossings
> ...; each group can be shown solid, ghosted, hidden or isolated. The auto cycle (pick at bay 0, swivel, place at
bay 1) and the sliders drive the same kinematics as the builders' collision checks.

Meshes: sim/build/meshes_t_slot_option1 (pod + crossing, cad/build_option1_crossing.py) and
sim/build/meshes_forklift_robot_full (cad/build_forklift_robot_full.py).

Usage (normally embedded by the dashboard):
  pixi run python sim/view_robot.py
"""

import http.server
import os
import socketserver
import threading
import webbrowser

HERE = os.path.dirname(os.path.abspath(__file__))
POD_MESH_DIR = os.path.join(HERE, "build", "meshes_t_slot_option1")
FULL_MESH_DIR = os.path.join(HERE, "build", "meshes_forklift_robot_full")
WEB_DIR = os.path.join(HERE, "web")
LIGHT_DIR = os.path.join(HERE, "build", "light")

HTML = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8"/>
<meta name="viewport" content="width=device-width,initial-scale=1"/>
<title>RackLift5 — Robot</title>
<style>
  * { box-sizing: border-box; }
  body { margin: 0; overflow: hidden; font-family: system-ui, -apple-system, sans-serif; background: #10151f; color: #e6ebf2; }
  #canvas-wrap { position: fixed; inset: 0; }
  #panel {
    position: fixed; top: 14px; left: 14px; width: 372px; max-height: calc(100vh - 28px);
    overflow-y: auto; background: rgba(18, 24, 34, 0.92); backdrop-filter: blur(10px);
    border: 1px solid rgba(255,255,255,0.12); border-radius: 12px; padding: 14px;
    box-shadow: 0 12px 32px rgba(0,0,0,0.45); font-size: 12px;
  }
  h1 { font-size: 14.5px; margin: 0 0 2px; font-weight: 650; }
  .sub { font-size: 11px; color: #94a3b8; margin-bottom: 10px; }
  .sec { margin-top: 10px; padding-top: 9px; border-top: 1px solid rgba(255,255,255,0.10); }
  .sec-title { font-size: 10.5px; text-transform: uppercase; letter-spacing: 0.06em; color: #94a3b8; margin-bottom: 6px; font-weight: 600; }
  .row { display: flex; align-items: center; justify-content: space-between; margin: 5px 0; gap: 6px; }
  .btn-group { display: flex; gap: 4px; flex-wrap: wrap; }
  button {
    background: #232b3a; color: #dce4f0; border: 1px solid rgba(255,255,255,0.14);
    border-radius: 6px; padding: 4px 7px; font-size: 11px; cursor: pointer; transition: 0.12s;
  }
  button:hover { background: #2f3a4f; }
  button.active { background: #2563eb; border-color: #3b82f6; color: #fff; }
  button.ok.active { background: #16a34a; border-color: #22c55e; }
  input[type=range] { width: 100%; accent-color: #3b82f6; cursor: pointer; }
  .dot { display: inline-block; width: 8px; height: 8px; border-radius: 50%; margin-right: 5px; }
  /* layers: label on the left, buttons in three fixed columns (Solid/Show | Ghost | Hide) so every row lines up */
  .layers .row { display: grid; grid-template-columns: minmax(0, 1fr) 50px 50px 50px; column-gap: 5px; align-items: center; margin: 7px 0; }
  .layers .row .btn-group { display: contents; }
  .layers .row button { width: 100%; padding: 4px 0; text-align: center; }
  .layers .row .btn-group button:last-child { grid-column: 4; }   /* Hide always in the last column; Show-only rows leave Ghost empty */
  .layers .row > span { line-height: 1.3; padding-right: 4px; }
  /* compact controls: icon buttons with tooltips, one line per slider (icon | label | slider | value) */
  .ph { font-size: 14px; vertical-align: -2px; }
  .tools { display: flex; gap: 4px; align-items: center; flex-wrap: wrap; }
  .tools button { display: inline-flex; align-items: center; gap: 5px; padding: 5px 8px; }
  .tools .grow { flex: 1; justify-content: center; }
  .tools .sep { width: 1px; align-self: stretch; background: rgba(255,255,255,0.12); margin: 0 2px; }
  .seg { display: inline-flex; border: 1px solid rgba(255,255,255,0.14); border-radius: 6px; overflow: hidden; }
  .seg button { border: none; border-radius: 0; padding: 5px 8px; display: inline-flex; align-items: center; justify-content: center; gap: 5px; }
  .seg button + button { border-left: 1px solid rgba(255,255,255,0.10); }
  .seg .lbl { display: inline-flex; align-items: center; gap: 4px; padding: 0 7px; color: #94a3b8; font-size: 11px; background: #1b2230; }
  .sl { display: grid; grid-template-columns: 16px 52px minmax(0, 1fr) 74px; gap: 6px; align-items: center; margin: 6px 0; }
  .sl .ph { color: #94a3b8; }
  .exp-step { font-size: 11px; color: #cbd5e1; background: #151c28; border: 1px solid rgba(255,255,255,0.08); border-radius: 6px;
              padding: 6px 8px; margin: 2px 0 6px; min-height: 30px; line-height: 1.4; }
  .exp-step b { color: #f8fafc; } .exp-step small { color: #94a3b8; display: block; }
  .sl label { color: #cbd5e1; font-size: 11px; white-space: nowrap; }
  .sl span:last-child { text-align: right; font-variant-numeric: tabular-nums; color: #e2e8f0; font-size: 11px; white-space: nowrap; }
</style>
<link rel="stylesheet" href="https://unpkg.com/@phosphor-icons/web@2.1.1/src/regular/style.css"/>  <!-- Phosphor Icons (regular) -->
<script type="importmap">
{
  "imports": {
    "three": "https://unpkg.com/three@0.160.0/build/three.module.js",
    "three/addons/": "https://unpkg.com/three@0.160.0/examples/jsm/"
  }
}
</script>
</head>
<body>
<div id="canvas-wrap"></div>

<div id="panel">
  <h1>RackLift5 · Robot</h1>
  <div class="sub">The whole current robot in its rack. Use the parts tree to focus on any assembly.</div>

  <div class="sec">
    <div class="sec-title">1. Robot &amp; Forklift Cycle</div>
    <div id="phase-lbl" style="font-size:11px;color:#38bdf8;font-weight:600;margin-bottom:6px;min-height:15px">Auto Loop · Initializing…</div>
    <div class="tools">
      <button id="m-auto" class="active ok grow" onclick="setMode('auto')" title="Auto full loop: pick, travel, place, repeat"><i class="ph ph-repeat"></i> Auto</button>
      <button id="m-vert" class="grow" onclick="setMode('vert')" title="0° vertical home"><i class="ph ph-house"></i> 0°</button>
      <button id="m-horiz" class="grow" onclick="setMode('horiz')" title="90° horizontal travel"><i class="ph ph-arrows-left-right"></i> 90°</button>
      <button id="m-reach" class="grow" onclick="setMode('reach')" title="Fork out to +240 mm"><i class="ph ph-arrow-line-right"></i> Fork</button>
    </div>
    <div class="tools" style="margin-top:5px">
      <div class="seg" style="flex:1">
        <span class="lbl" title="Climb to a shelf"><i class="ph ph-stack"></i> Shelf</span>
        <button style="flex:1" onclick="goShelf(0)" title="Shelf 1 (dZ 0)">1</button>
        <button style="flex:1" onclick="goShelf(173)" title="Shelf 2 (dZ +173 mm)">2</button>
        <button style="flex:1" onclick="goShelf(346)" title="Shelf 3 (dZ +346 mm)">3</button>
        <button style="flex:1" onclick="goShelf(519)" title="Shelf 4 (dZ +519 mm)">4</button>
      </div>
    </div>
    <div class="sl" title="Bay travel X: 0 .. 358.14 mm"><i class="ph ph-arrows-horizontal"></i><label for="x-sl">Travel X</label>
      <input id="x-sl" type="range" min="0" max="358.14" step="1" value="0" oninput="setPose('x', Number(this.value))"/><span id="x-val">0.0 mm</span></div>
    <div class="sl" title="Climb / leg Z-lift dZ: 0 .. 535 mm"><i class="ph ph-arrows-vertical"></i><label for="z-sl">Climb Z</label>
      <input id="z-sl" type="range" min="0" max="535" step="1" value="0" oninput="setPose('z', Number(this.value))"/><span id="z-val">0.0 mm</span></div>
    <div class="sl" title="Legs swivel: 0° .. 90° (L lower / U upper)"><i class="ph ph-arrows-clockwise"></i><label for="sw-sl">Swivel</label>
      <input id="sw-sl" type="range" min="0" max="90" step="1" value="0" oninput="setPose('sw', Number(this.value))"/><span id="sw-val">L 0° / U 0°</span></div>
    <div class="sl" title="Forklift tines Y: 0 .. 240 mm"><i class="ph ph-arrow-line-right"></i><label for="arm-sl">Fork Y</label>
      <input id="arm-sl" type="range" min="0" max="240" step="1" value="0" oninput="setPose('arm', Number(this.value))"/><span id="arm-val">0.0 mm</span></div>
    <div class="sl" title="Animation speed: 0 (pause) .. 3×"><i class="ph ph-gauge"></i><label for="spd-sl">Speed</label>
      <input id="spd-sl" type="range" min="0" max="3" step="0.1" value="1" oninput="setSpeed(Number(this.value))"/><span id="spd-val">1.0×</span></div>
  </div>

  <div class="sec">
    <div class="sec-title">2. Disassembly (service order · backwards = assembly)</div>
    <div class="sl" title="Drag through the disassembly steps"><i class="ph ph-arrows-out-cardinal"></i><label for="exp-sl">Step</label>
      <input id="exp-sl" type="range" min="0" max="1" step="0.01" value="0" oninput="setExplode(Number(this.value))"/><span id="exp-val">0 / 0</span></div>
    <div id="exp-step" class="exp-step">Assembled</div>
    <div class="tools">
      <div class="seg" style="flex:1">
        <button id="e-0" class="active" style="flex:1" onclick="explodeTo(0)" title="Assembled"><i class="ph ph-cube"></i></button>
        <button style="flex:1" onclick="explodeStep(-1)" title="Previous step (assemble one part)"><i class="ph ph-caret-left"></i></button>
        <button id="e-play" style="flex:1" onclick="explodePlay()" title="Play the disassembly step by step"><i class="ph ph-play"></i></button>
        <button style="flex:1" onclick="explodeStep(1)" title="Next step (remove one part)"><i class="ph ph-caret-right"></i></button>
        <button id="e-100" style="flex:1" onclick="explodeTo(dis.length)" title="Fully apart"><i class="ph ph-arrows-out"></i></button>
      </div>
    </div>
  </div>

  <div class="sec">
    <div class="sec-title">3. Parts</div>
    <div id="part-tree"></div>
  </div>

  <div class="sec">
    <div class="tools">
      <button onclick="resetCam()" title="Reset view"><i class="ph ph-arrow-counter-clockwise"></i></button>
      <button onclick="focusForklift()" title="Zoom to the forklift"><i class="ph ph-package"></i> Forklift</button>
      <button onclick="focusLegs()" title="Zoom to the legs"><i class="ph ph-robot"></i> Legs</button>
      <span class="sep"></span>
      <div class="seg" style="margin-left:auto">
        <button id="q-full" onclick="setDetail(false)" title="Full detail: 100 % of the CAD triangles"><i class="ph ph-cube"></i> Full</button>
        <button id="q-light" onclick="setDetail(true)" title="Light models: simplified meshes, each within 2 % of its volume"><i class="ph ph-feather"></i> Light</button>
      </div>
    </div>
  </div>
</div>

<script type="module">
import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { STLLoader } from 'three/addons/loaders/STLLoader.js';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { mergeGeometries } from 'three/addons/utils/BufferGeometryUtils.js';
import { PartTree } from '/web/part_tree.js';
import { HoverLabel, labelsFromTree } from '/web/hover_label.js';
import { Disassembly } from '/web/disassembly.js';
import { attachPerfOptimizer } from '/web/perf_opt.js';

const BAY_P = 76 * Math.PI * 1.5; // 358.14 mm
const JZ_LO = 90.0;
const JZ_UP = JZ_LO + 51 * Math.PI * 1.5; // 330.33 mm

const wrap = document.getElementById('canvas-wrap');
const scene = new THREE.Scene();
scene.background = new THREE.Color(0x10151f);

const camera = new THREE.PerspectiveCamera(42, window.innerWidth / window.innerHeight, 1, 6000);
camera.position.set(520, 440, 680);

const renderer = new THREE.WebGLRenderer({ antialias: true, powerPreference: 'high-performance' });
renderer.setPixelRatio(Math.min(window.devicePixelRatio, 1.75));
renderer.setSize(window.innerWidth, window.innerHeight);
wrap.appendChild(renderer.domElement);

const controls = new OrbitControls(camera, renderer.domElement);
controls.enableDamping = true;
controls.target.set(180, 250, -40);
controls.update();

const MICRO_RE = /(fastener|screw|_hw$|hardware|tnuts|m5_bolts|m8_hardware)/i;
const perf = attachPerfOptimizer({
  renderer, camera, controls,
  lod: {
    midDist: 560,
    farDist: 920,
    getMicroObjects: () => {
      const out = [];
      for (const [k, arr] of Object.entries(HOLDERS)) {
        if (MICRO_RE.test(k)) for (const o of arr) out.push(o);
      }
      return out;
    },
  },
});

scene.add(new THREE.HemisphereLight(0xdbeafe, 0x1e293b, 1.35));
const key = new THREE.DirectionalLight(0xffffff, 1.5);
key.position.set(350, 750, 520);
scene.add(key);

const grid = new THREE.GridHelper(1800, 36, 0x334155, 0x1e293b);
grid.position.set(220, 0, -50);
scene.add(grid);

const worldRoot = new THREE.Group();
worldRoot.rotation.x = -Math.PI / 2;
scene.add(worldRoot);

const loader = new STLLoader();
// Light mode (?light=1): the low-poly GLBs from `pixi run light-models` (sim/build/light/<folder>/<part>.glb)
const LIGHT = new URLSearchParams(location.search).has('light');
const gltfLoader = new GLTFLoader();
const LIGHT_DIRS = { '/meshes_pod/': 'meshes_t_slot_option1', '/meshes_full/': 'meshes_forklift_robot_full' };
function loadGeom(url, onLoad) {        // url = '/meshes_pod/<part>.stl' etc.; full STL or its light GLB
  if (!LIGHT) { loader.load(url, onLoad); return; }
  const pre = Object.keys(LIGHT_DIRS).find(p => url.startsWith(p));
  const glb = '/light/' + LIGHT_DIRS[pre] + '/' + url.slice(pre.length).split('?')[0].replace(/[.]stl$/, '.glb');
  gltfLoader.load(glb, (gl) => {
    const geoms = [];
    gl.scene.updateMatrixWorld(true);
    gl.scene.traverse(o => { if (o.isMesh) { const g = o.geometry.clone(); g.applyMatrix4(o.matrixWorld); g.deleteAttribute('uv'); geoms.push(g); } });
    const g = geoms.length > 1 ? mergeGeometries(geoms) : geoms[0];
    if (!g.getAttribute('normal')) g.computeVertexNormals();   // export_light.py stores hard-edge normals
    onLoad(g);
  });
}
const mat = (hex, extra={}) => new THREE.MeshStandardMaterial({ color: hex, roughness: 0.42, ...extra });

const mats = {
  body_mount: mat(0x33b873), bearing_bot: mat(0xd8dee6, { metalness: 0.85, roughness: 0.25 }),
  bearing_top: mat(0xd8dee6, { metalness: 0.85, roughness: 0.25 }), bearing_pinion: mat(0xd8dee6, { metalness: 0.85, roughness: 0.25 }),
  m8_hardware: mat(0x64748b, { metalness: 0.80, roughness: 0.30 }), servo_body: mat(0xc41e24, { metalness: 0.50, roughness: 0.35 }),
  servo_spline: mat(0xd4ad52, { metalness: 0.85, roughness: 0.25 }), alum_horn: mat(0xe04040, { metalness: 0.75, roughness: 0.30 }),
  gear_20t: mat(0xf59e0b), gear_40t: mat(0xd97706), carriage_pod: mat(0x2e8ee6), motor_housing: mat(0xb4bcc8, { metalness: 0.65, roughness: 0.35 }),
  motor_shaft: mat(0xd8dee6, { metalness: 0.85, roughness: 0.20 }), pinion: mat(0xeb7a24), retainer: mat(0x333942),
  gantry_plate: mat(0x22262d, { metalness: 0.50 }), v_wheels: mat(0x3c414a), pinion_cover: mat(0x8fd0ff), motor_cap: mat(0x1b4a99),
  screw_pinion: mat(0x9aa5b4, { metalness: 0.90 }), screws_pcover: mat(0x9aa5b4, { metalness: 0.90 }), screws_cap: mat(0x9aa5b4, { metalness: 0.90 }),
  fasteners_turn: mat(0x9aa5b4, { metalness: 0.90 }), fasteners_fixed: mat(0x9aa5b4, { metalness: 0.90 }), fasteners_gear: mat(0x9aa5b4, { metalness: 0.90 }),
  xp_rail: mat(0xe2e8f0, { metalness: 0.70 }), xp_rack: mat(0xf59e0b), xp_rotor: mat(0xa8b2c0, { metalness: 0.70 }),
  xp_pivot_608zz: mat(0xd8dee6, { metalness: 0.85 }), xp_pivot_m8_stack: mat(0x64748b, { metalness: 0.80 }),
  xp_rotor_screws: mat(0x64748b, { metalness: 0.80 }), xp_tnuts: mat(0x9aa5b4, { metalness: 0.90 }), xp_stop_pin: mat(0x64748b, { metalness: 0.80 }),
  column_bar: mat(0xcbd5e1, { metalness: 0.70, transparent: true, opacity: 0.45, depthWrite: false }), anti_crush: mat(0xf59e0b),
  rails_vert: mat(0x94a3b8, { metalness: 0.70 }), rails_horiz: mat(0x94a3b8, { metalness: 0.70 }),
  racks_vert: mat(0xd97706), racks_horiz: mat(0xd97706), crossings_fixed: mat(0x7c8a9c, { metalness: 0.60 }),
  rack_bays: mat(0x64748b, { transparent: true, opacity: 0.22, depthWrite: false }),
  rack_mounts_cross: mat(0xfb7185, { metalness: 0.55 }), rack_mounts_vert: mat(0xf43f5e, { metalness: 0.55 }),
  rack_mounts_horiz: mat(0xfda4af, { metalness: 0.55 }), rack_mount_hw: mat(0xcbd5e1, { metalness: 0.90 }),
  sensors_pod_fixed: mat(0x2f6f4f), sensors_pod_turn: mat(0x06b6d4), sensors_hardware: mat(0xcbd5e1, { metalness: 0.90 }),   // fixed = the P09 sensor PCB (board green)
  leg_hood_upper: mat(0xa855f7, { transparent: true, opacity: 0.38, depthWrite: false }),
  leg_hood_lower: mat(0x9333ea, { transparent: true, opacity: 0.38, depthWrite: false }),
  crossing_magnets: mat(0xe11d48, { metalness: 0.70 }),
  body_collar: mat(0x1f7a4d), body_fasteners: mat(0x334155, { metalness: 0.80 }),
  tray_boom: mat(0x2563eb, { metalness: 0.25 }), live_wishbone: mat(0x1d4ed8), load_cell: mat(0xe2e8f0, { metalness: 0.80 }),
  battery_pod: mat(0x66bb6a), battery_lid: mat(0x388e3c), battery_pack: mat(0x334155),
  pcb_body_mount: mat(0x33b873), pcb_body_cover: mat(0x22c55e, { transparent: true, opacity: 0.45, depthWrite: false }), pcb_body_board: mat(0x15803d, { metalness: 0.15 }),
  pcb_body_heatsinks: mat(0x94a3b8, { metalness: 0.72, roughness: 0.30 }), pcb_body_blower: mat(0x1e293b, { metalness: 0.2, roughness: 0.5 }),
  pcb_leg_up_mount: mat(0x2e8ee6), pcb_leg_up_cover: mat(0x3b82f6, { transparent: true, opacity: 0.45, depthWrite: false }), pcb_leg_up_board: mat(0x1e40af, { metalness: 0.15 }),
  pcb_leg_lo_mount: mat(0x2e8ee6), pcb_leg_lo_cover: mat(0x3b82f6, { transparent: true, opacity: 0.45, depthWrite: false }), pcb_leg_lo_board: mat(0x1e40af, { metalness: 0.15 }),
  wire_harness: mat(0xf97316, { roughness: 0.42, metalness: 0.05 }),
  compartment_deck: mat(0x26a69a), fork_rear_cradle: mat(0x0d9488), fork_under_tie: mat(0x2e7d32), fork_top_cover: mat(0x0e7490),
  fork_cover_fasteners: mat(0x334155, { metalness: 0.78 }),
  fork_bay_cover: mat(0x0284c7), fork_bay_cover_fasteners: mat(0x334155, { metalness: 0.78 }), fork_limit_switches: mat(0x16a34a),
  fork_hold_rails: mat(0x6366f1), fork_hold_fasteners: mat(0x334155, { metalness: 0.80 }),
  fork_base_rails: mat(0x00897b, { metalness: 0.25 }),
  fork_mid_stage: mat(0x43a047, { metalness: 0.25 }),
  fork_pinion_left: mat(0xeab308, { metalness: 0.25 }), fork_pinion_right: mat(0xca8a04, { metalness: 0.25 }),
  fork_t8_nut: mat(0xd97706, { metalness: 0.82, roughness: 0.22 }),
  fork_mid_fasteners: mat(0x334155, { metalness: 0.78 }), fork_tines: mat(0xf97316, { metalness: 0.30 }),
  fork_drive: mat(0xe2e8f0, { metalness: 0.68 }), ref_load: mat(0xeab308, { transparent: true, opacity: 0.36, depthWrite: false }),
};

const geomCache = {};
const CACHE_BUST = '?v=' + Date.now();
// every holder is registered as HOLDERS["<scope>/<part>"] (scope = H1 / H2 / X_b0_lo ... / "" for single parts)
const HOLDERS = {};
let scope = '';
function addMesh(url, parent, material) {
  const h = new THREE.Group();
  parent.add(h);
  const name = url.split('/').pop().replace('.stl', '');
  (HOLDERS[(scope ? scope + '/' : '') + name] ??= []).push(h);
  const bUrl = url + CACHE_BUST;
  const put = (g) => { h.add(new THREE.Mesh(g, material)); PartTree.refresh(h); window.dispatchEvent(new Event('rl-hover-dirty')); };
  if (geomCache[bUrl]) { put(geomCache[bUrl]); return h; }
  loadGeom(bUrl, (g) => { geomCache[bUrl] = g; put(g); });
  return h;
}

const railsGroup = new THREE.Group(), crossFixedGroup = new THREE.Group(), racksRefGroup = new THREE.Group();
const rackMountsGroup = new THREE.Group(), sensorsEnvGroup = new THREE.Group();
worldRoot.add(railsGroup, crossFixedGroup, racksRefGroup, rackMountsGroup, sensorsEnvGroup);

addMesh('/meshes_full/rails_vert.stl', railsGroup, mats.rails_vert);
addMesh('/meshes_full/racks_vert.stl', railsGroup, mats.racks_vert);
addMesh('/meshes_full/rails_horiz.stl', railsGroup, mats.rails_horiz);
addMesh('/meshes_full/racks_horiz.stl', railsGroup, mats.racks_horiz);
addMesh('/meshes_full/crossings_fixed.stl', crossFixedGroup, mats.crossings_fixed);
addMesh('/meshes_full/rack_bays.stl', racksRefGroup, mats.rack_bays);
addMesh('/meshes_full/rack_mounts_cross.stl', rackMountsGroup, mats.rack_mounts_cross);
addMesh('/meshes_full/rack_mounts_vert.stl', rackMountsGroup, mats.rack_mounts_vert);
addMesh('/meshes_full/rack_mounts_horiz.stl', rackMountsGroup, mats.rack_mounts_horiz);
addMesh('/meshes_full/rack_mount_hw.stl', rackMountsGroup, mats.rack_mount_hw);
addMesh('/meshes_full/crossing_magnets.stl', sensorsEnvGroup, mats.crossing_magnets);

function applyPodToHub(grp) {
  grp.matrixAutoUpdate = false;
  grp.matrix.set(0, -1, 0, 0, 0, 0, -1, -62.475, 1, 0, 0, 0, 0, 0, 0, 1);
}

const crossTurnGroup = new THREE.Group();
worldRoot.add(crossTurnGroup);
// Center-Presence deadbolt (crossing lock, v7.1) - same colours as stage 10 (view_t_slot_option1.py)
const cpMats = {
  cp_bracket:  new THREE.MeshStandardMaterial({ color: 0x06b6d4, roughness: 0.35 }),
  cp_tnuts:    new THREE.MeshStandardMaterial({ color: 0xf43f5e, metalness: 0.55, roughness: 0.3 }),
  cp_m5_bolts: new THREE.MeshStandardMaterial({ color: 0xe2e8f0, metalness: 0.9, roughness: 0.2 }),
  cp_piv_pin:  new THREE.MeshStandardMaterial({ color: 0xf8fafc, metalness: 0.92, roughness: 0.16 }),
  cp_pin:      new THREE.MeshStandardMaterial({ color: 0xf8fafc, metalness: 0.92, roughness: 0.16 }),
  cp_spring:   new THREE.MeshStandardMaterial({ color: 0xcbd5e1, metalness: 0.88, roughness: 0.22 }),
  cp_rocker:   new THREE.MeshStandardMaterial({ color: 0x22c55e, roughness: 0.3 }),
  cp_roller:   new THREE.MeshStandardMaterial({ color: 0xf8fafc, metalness: 0.94, roughness: 0.14 }),
  cp_pod_cam:  new THREE.MeshStandardMaterial({ color: 0xf59e0b, roughness: 0.3 }),
};
const crossLocks = {};   // key "b0_lo" ... -> { locked: [holders], unlocked: [holders] }
function setCrossLock(key, locked) {
  const L = crossLocks[key]; if (!L) return;
  L.locked.forEach(h => { h.visible = locked; });
  L.unlocked.forEach(h => { h.visible = !locked; });
}
const crossingTurns = {};
for (const [bIdx, bx] of [[0, 0], [1, BAY_P]]) {
  for (const [tag, zc] of [['lo', JZ_LO], ['up', JZ_UP]]) {
    const outer = new THREE.Group(); outer.position.set(bx, 0, zc); crossTurnGroup.add(outer);
    const podMap = new THREE.Group(); applyPodToHub(podMap); outer.add(podMap);
    const rot = new THREE.Group(); podMap.add(rot);
    scope = `X_b${bIdx}_${tag}`;
    const db = new THREE.Group(); rot.add(db);
    (HOLDERS[scope + '/deadbolt'] ??= []).push(db);
    for (const k of ['xp_rail', 'xp_rack', 'xp_rotor', 'xp_pivot_608zz', 'xp_pivot_m8_stack', 'xp_rotor_screws', 'xp_stop_pin', 'xp_tnuts']) {
      addMesh('/meshes_pod/' + k + '.stl', rot, mats[k]);
    }
    // deadbolt on the turning piece: pin DOWN (locked) unless a pod is parked on this crossing (its cam lifts the pin)
    for (const k of ['cp_bracket', 'cp_tnuts', 'cp_m5_bolts', 'cp_piv_pin', 'cp_spring']) addMesh('/meshes_pod/' + k + '.stl', db, cpMats[k]);
    const lk = { locked: [], unlocked: [] };
    for (const k of ['cp_pin', 'cp_rocker', 'cp_roller']) {
      lk.locked.push(addMesh('/meshes_pod/' + k + '_locked.stl', db, cpMats[k]));
      lk.unlocked.push(addMesh('/meshes_pod/' + k + '.stl', db, cpMats[k]));
    }
    crossLocks[`b${bIdx}_${tag}`] = lk;
    crossingTurns[`b${bIdx}_${tag}`] = rot;
  }
}
scope = '';

const robotGroup = new THREE.Group();
worldRoot.add(robotGroup);
const colGroup = addMesh('/meshes_full/column_bar.stl', robotGroup, mats.column_bar);
const plugGroup = addMesh('/meshes_full/anti_crush_inserts.stl', robotGroup, mats.anti_crush);

const legMeshes = [], sensorPodHolders = [];
const hoodUpperHolder = addMesh('/meshes_full/leg_hood_upper.stl', robotGroup, mats.leg_hood_upper);
const hoodLowerHolder = addMesh('/meshes_full/leg_hood_lower.stl', robotGroup, mats.leg_hood_lower);

function createHubLeg(zc, mirror) {
  const hubPos = new THREE.Group(); hubPos.position.set(0, 0, zc); if (mirror) hubPos.rotation.y = Math.PI;
  robotGroup.add(hubPos);
  const podMap = new THREE.Group(); applyPodToHub(podMap); hubPos.add(podMap);
  const fixedG = new THREE.Group(), servoPivot = new THREE.Group(); servoPivot.position.set(-37.5, 0, 0);
  const carriagePivot = new THREE.Group(), climbPivot = new THREE.Group(); climbPivot.position.set(52.5, 0, 5.325);
  carriagePivot.add(climbPivot); podMap.add(fixedG, servoPivot, carriagePivot);
  for (const k of ['body_mount', 'bearing_bot', 'bearing_top', 'm8_hardware', 'servo_body', 'fasteners_fixed']) addMesh('/meshes_pod/' + k + '.stl', fixedG, mats[k]);
  for (const k of ['gear_20t', 'alum_horn', 'servo_spline', 'fasteners_gear']) addMesh('/meshes_pod/' + k + '.stl', servoPivot, mats[k]);
  for (const k of ['carriage_pod', 'gear_40t', 'motor_cap', 'pinion_cover', 'bearing_pinion', 'motor_housing', 'gantry_plate', 'v_wheels', 'fasteners_turn', 'screws_cap']) addMesh('/meshes_pod/' + k + '.stl', carriagePivot, mats[k]);
  for (const k of ['motor_shaft', 'pinion', 'retainer', 'screw_pinion']) addMesh('/meshes_pod/' + k + '.stl', climbPivot, mats[k]);
  sensorPodHolders.push(addMesh('/meshes_full/sensors_pod_fixed.stl', fixedG, mats.sensors_pod_fixed));
  // deadbolt trigger cam, one per pod (turns with the carriage). H2 is mounted turned 180 deg about its swivel axis, so
  // its cam sits on the other side of the pod to reach the (unturned) lower crossings' rocker roller.
  const podCam = addMesh('/meshes_pod/cp_pod_cam.stl', carriagePivot, cpMats.cp_pod_cam);
  if (mirror) podCam.rotation.z = Math.PI;
  sensorPodHolders.push(addMesh('/meshes_full/sensors_pod_turn.stl', carriagePivot, mats.sensors_pod_turn));
  sensorPodHolders.push(addMesh('/meshes_full/sensors_hardware.stl', carriagePivot, mats.sensors_hardware));
  legMeshes.push(hubPos);
  return { hubPos, carriagePivot, servoPivot, climbPivot, zc };
}

scope = 'H2'; const lowerHub = createHubLeg(JZ_LO, true);
scope = 'H1'; const upperHub = createHubLeg(JZ_UP, false);
scope = '';

const collarGroup = new THREE.Group(), trayGroup = new THREE.Group(), forkGroup = new THREE.Group(), batGroup = new THREE.Group();
robotGroup.add(collarGroup, trayGroup, forkGroup, batGroup);

const bodyMeshes = {};
const regBody = (name, parent, material) => { const h = addMesh('/meshes_full/' + name + '.stl', parent, material); bodyMeshes[name] = h; return h; };

regBody('body_collar', collarGroup, mats.body_collar);
regBody('body_fasteners', collarGroup, mats.body_fasteners);
regBody('tray_boom', trayGroup, mats.tray_boom);
regBody('live_wishbone', trayGroup, mats.live_wishbone);
regBody('load_cell', trayGroup, mats.load_cell);
regBody('compartment_deck', forkGroup, mats.compartment_deck);
const fRearCradleMesh = regBody('fork_rear_cradle', forkGroup, mats.fork_rear_cradle);
const fTieMesh = regBody('fork_under_tie', forkGroup, mats.fork_under_tie);
const fCoverMesh = regBody('fork_top_cover', forkGroup, mats.fork_top_cover);
const fCoverHwMesh = regBody('fork_cover_fasteners', forkGroup, mats.fork_cover_fasteners);
const fBayCovMesh = regBody('fork_bay_cover', forkGroup, mats.fork_bay_cover);
const fBayCovHwMesh = regBody('fork_bay_cover_fasteners', forkGroup, mats.fork_bay_cover_fasteners);
const fSwMesh = regBody('fork_limit_switches', forkGroup, mats.fork_limit_switches);
const fHoldMesh = regBody('fork_hold_rails', forkGroup, mats.fork_hold_rails);
const fHoldHwMesh = regBody('fork_hold_fasteners', forkGroup, mats.fork_hold_fasteners);
regBody('fork_base_rails', forkGroup, mats.fork_base_rails);
regBody('fork_drive', forkGroup, mats.fork_drive);
const fMidMesh = regBody('fork_mid_stage', forkGroup, mats.fork_mid_stage);
const fPinLMesh = new THREE.Group();
const fPinRMesh = new THREE.Group();
forkGroup.add(fPinLMesh, fPinRMesh);
HOLDERS['fork_pinion_left'] = [fPinLMesh]; HOLDERS['fork_pinion_right'] = [fPinRMesh];
loadGeom('/meshes_full/fork_pinion_left.stl', (g) => { g.translate(-148.5, 202.0, 0); fPinLMesh.add(new THREE.Mesh(g, mats.fork_pinion_left)); PartTree.refresh(fPinLMesh); });
loadGeom('/meshes_full/fork_pinion_right.stl', (g) => { g.translate(-211.5, 202.0, 0); fPinRMesh.add(new THREE.Mesh(g, mats.fork_pinion_right)); PartTree.refresh(fPinRMesh); });
const fNutMesh = regBody('fork_t8_nut', forkGroup, mats.fork_t8_nut);
const fFastMesh = regBody('fork_mid_fasteners', forkGroup, mats.fork_mid_fasteners);
const fTinesMesh = regBody('fork_tines', forkGroup, mats.fork_tines);
const refLoadMesh = regBody('ref_load', worldRoot, mats.ref_load);
regBody('battery_pod', batGroup, mats.battery_pod);
regBody('battery_lid', batGroup, mats.battery_lid);
regBody('battery_pack', batGroup, mats.battery_pack);
regBody('pcb_body_mount', collarGroup, mats.pcb_body_mount);
regBody('pcb_body_cover', collarGroup, mats.pcb_body_cover);
regBody('pcb_body_heatsinks', collarGroup, mats.pcb_body_heatsinks);
regBody('pcb_body_blower', collarGroup, mats.pcb_body_blower);
regBody('pcb_leg_up_mount', collarGroup, mats.pcb_leg_up_mount);
regBody('pcb_leg_up_cover', collarGroup, mats.pcb_leg_up_cover);
regBody('pcb_leg_lo_mount', collarGroup, mats.pcb_leg_lo_mount);
regBody('pcb_leg_lo_cover', collarGroup, mats.pcb_leg_lo_cover);
regBody('wire_harness', collarGroup, mats.wire_harness);
const addPcbGlb = (key, glbUrl, pos, rotZ) => {
  const g = new THREE.Group();
  g.position.set(pos[0], pos[1], pos[2]);
  g.rotation.z = rotZ;
  g.scale.setScalar(1000);
  collarGroup.add(g);
  HOLDERS[key] = [g];
  bodyMeshes[key] = g;
  gltfLoader.load(glbUrl, (gltf) => { g.add(gltf.scene); PartTree.refresh(g); window.dispatchEvent(new Event('rl-hover-dirty')); });
};
addPcbGlb('pcb_body_board', '/pcb-files/body_board/body_board_light.glb', [53.5, -198.0, 129.0], Math.PI);
addPcbGlb('pcb_leg_up_board', '/pcb-files/leg_hub/leg_hub_light.glb', [27.0, -183.8, 282.0], Math.PI);
addPcbGlb('pcb_leg_lo_board', '/pcb-files/leg_hub/leg_hub_light.glb', [27.0, -183.8, 46.0], Math.PI);

let mode = 'auto', poseX = 0, poseZ = 0, swL = 0, swU = 0, forkMm = 0;
let tx = 0, tz = 0, tsw = 0, tFork = 0;
let animSpeed = 1.0, carryingLoad = false, loadBayX = 0.0, loadShelfZ = 0.0;
if (new URLSearchParams(location.search).has('still')) { mode = 'manual'; animSpeed = 0; }   // ?still=1: hold at home
const BAYS = [0.0, BAY_P];
const crossAng = { b0_lo: 0, b0_up: 0, b1_lo: 90, b1_up: 90 };
const SPD = { x: 185, z: 175, sw: 95, fork: 210 };
const nearestBay = (x) => BAYS.reduce((a, b) => Math.abs(b - x) < Math.abs(a - x) ? b : a);
const approach = (v, goal, maxStep) => {
  const d = goal - v;
  const step = Math.sign(d) * Math.min(Math.abs(d), maxStep, Math.max(Math.abs(d) * 0.30, maxStep * 0.18));
  return Math.abs(d) < 1e-3 ? goal : v + step;
};

function stepPlanner(dt) {
  const eps = 0.05;
  const sx = SPD.x * dt, sz = SPD.z * dt, ss = SPD.sw * dt, sf = SPD.fork * dt;
  const atBayT = BAYS.some(b => Math.abs(tx - b) < 0.5);
  const xMove = Math.abs(poseX - tx) > eps;

  // Always retract forks before swiveling, climbing long vertical distances away from shelf, or horizontal rail travel
  if (xMove && forkMm > eps) { forkMm = approach(forkMm, 0, sf); return; }
  if (Math.abs(poseX - tx) < eps && Math.abs(poseZ - tz) > 20 && forkMm > eps) {
    forkMm = approach(forkMm, 0, sf);
    return;
  }

  // Vertical climb / leg Z-lift / fork motion (only at bay, legs aligned vertical 0 deg)
  if (!xMove && (Math.abs(poseZ - tz) > eps || Math.abs(forkMm - tFork) > eps)) {
    if (swL > eps) swL = approach(swL, 0, ss);
    else if (swU > eps) swU = approach(swU, 0, ss);
    else {
      poseZ = approach(poseZ, atBayT ? tz : 0, sz);
      forkMm = approach(forkMm, atBayT ? tFork : 0, sf);
    }
    return;
  }

  // Horizontal bay-to-bay rail travel (legs must first lower to crossing dZ=0, then swivel 90 deg)
  if (xMove) {
    if (poseZ > eps) poseZ = approach(poseZ, 0, sz);
    else if (swL < 90 - eps) swL = approach(swL, 90, ss);
    else if (swU < 90 - eps) swU = approach(swU, 90, ss);
    else poseX = approach(poseX, tx, sx);
    return;
  }

  const wantSw = poseZ > eps ? 0 : (atBayT ? tsw : 90);
  if (Math.abs(swL - wantSw) > eps) swL = approach(swL, wantSw, ss);
  else if (Math.abs(swU - wantSw) > eps) swU = approach(swU, wantSw, ss);
}
const reached = () => (
  Math.abs(poseX - tx) < 0.1 && Math.abs(poseZ - tz) < 0.1 &&
  Math.abs(swL - tsw) < 0.1 && Math.abs(swU - tsw) < 0.1 && Math.abs(forkMm - tFork) < 0.1
);

//   [x, z, sw, fork, carry, activeShelfZ, restBayX, restShelfZ, label, dwellSec]
// Picks from Bay 0 Bottom (Shelf 1, dZ=0) -> horizontal rail travel Bay 0->Bay 1 -> climbs UP vertical racks to Shelf 3 (dZ=346) -> places ->
// picks from Bay 1 Shelf 3 -> climbs DOWN vertical racks -> horizontal travel Bay 1->Bay 0 -> places back on Bay 0 Bottom!
const SHELF3_Z = 346.0;
const AUTO = [
  [0,     0,            0,   0,   false, 0,        0,     0,        'Bay 0 · Shelf 1 Ready',                0.45],
  [0,     0,            0,   240, false, 0,        0,     0,        '1. Extend Forks under Load (+240 mm)', 0.30],
  [0,     10,           0,   240, true,  0,        0,     0,        '2. Leg Climbers Lift +10 mm',          0.25],
  [0,     10,           0,   0,   true,  0,        0,     0,        '3. Retract Load onto R46 Tray',        0.25],
  [0,     0,            0,   0,   true,  0,        0,     0,        '4. Lower to Crossings (dZ = 0)',       0.20],
  [BAY_P, 0,            0,   0,   true,  0,        0,     0,        '5. Swivel 90° & Travel Bay 0 → Bay 1',  0.30],
  [BAY_P, SHELF3_Z + 10,0,   0,   true,  SHELF3_Z, 0,     0,        '6. Climb Vertical Racks → Shelf 3',    0.35],
  [BAY_P, SHELF3_Z + 10,0,   240, true,  SHELF3_Z, 0,     0,        '7. Extend Forks over Shelf 3',         0.25],
  [BAY_P, SHELF3_Z,     0,   240, true,  SHELF3_Z, BAY_P, SHELF3_Z, '8. Lower Load onto Bay 1 Shelf 3',     0.25],
  [BAY_P, SHELF3_Z,     0,   0,   false, SHELF3_Z, BAY_P, SHELF3_Z, '9. Retract Empty from Shelf 3',        0.75],
  [BAY_P, SHELF3_Z,     0,   240, false, SHELF3_Z, BAY_P, SHELF3_Z, '10. Re-Extend Forks under Shelf 3',    0.25],
  [BAY_P, SHELF3_Z + 10,0,   240, true,  SHELF3_Z, BAY_P, SHELF3_Z, '11. Lift +10 mm off Shelf 3',          0.25],
  [BAY_P, SHELF3_Z + 10,0,   0,   true,  SHELF3_Z, BAY_P, SHELF3_Z, '12. Retract Load onto Tray',           0.25],
  [BAY_P, 0,            0,   0,   true,  0,        BAY_P, SHELF3_Z, '13. Climb Down Vertical Racks → dZ=0', 0.30],
  [0,     0,            0,   0,   true,  0,        BAY_P, SHELF3_Z, '14. Swivel 90° & Return Bay 1 → 0',    0.30],
  [0,     10,           0,   0,   true,  0,        0,     0,        '15. Lift +10 mm for Shelf 1 Clearance', 0.15],
  [0,     10,           0,   240, true,  0,        0,     0,        '16. Extend Forks over Bay 0 Shelf 1',  0.25],
  [0,     0,            0,   240, true,  0,        0,     0,        '17. Lower Load onto Bay 0 Shelf 1',    0.25],
  [0,     0,            0,   0,   false, 0,        0,     0,        '18. Retract Empty — Cycle Complete',   0.60],
];
let wp = 0, dwell = 0, activeShelfZ = 0.0;

const setActive = (m) => ['auto', 'vert', 'horiz', 'reach'].forEach(id => {
  const el = document.getElementById('m-' + id);
  if (el) el.classList.toggle('active', id === m);
});

window.setMode = (m) => {
  mode = m === 'auto' ? 'auto' : 'manual';
  setActive(m);
  if (m === 'auto') {
    wp = 0; dwell = 0;
    poseX = 0; poseZ = 0; swL = 0; swU = 0; forkMm = 0;
    carryingLoad = false; loadBayX = 0; loadShelfZ = 0;
    crossAng.b0_lo = 0; crossAng.b0_up = 0; crossAng.b1_lo = 90; crossAng.b1_up = 90;
  }
  if (m === 'vert') { tx = nearestBay(poseX); tz = 0; tsw = 0; tFork = 0; document.getElementById('phase-lbl').textContent = 'Manual · 0° Vertical Home'; }
  if (m === 'horiz') { tz = 0; tsw = 90; tFork = 0; document.getElementById('phase-lbl').textContent = 'Manual · 90° Horizontal Travel Ready'; }
  if (m === 'reach') { tx = nearestBay(poseX); tz = poseZ > 20 ? poseZ : 10; tsw = 0; tFork = 240; document.getElementById('phase-lbl').textContent = 'Manual · +240 mm Fork Reach'; }
};

window.goShelf = (shelfZ) => {
  mode = 'manual'; setActive('');
  tx = nearestBay(poseX); tz = shelfZ; tsw = 0;
  document.getElementById('phase-lbl').textContent = `Manual · Climbing to Shelf dZ = +${shelfZ} mm`;
};

window.setPose = (axis, val) => {
  mode = 'manual'; setActive('');
  document.getElementById('phase-lbl').textContent = 'Manual Control';
  if (axis === 'x') { tx = val; tz = 0; tsw = 90; }
  if (axis === 'z') { tx = nearestBay(poseX); tz = val; tsw = 0; }
  if (axis === 'sw') { tx = nearestBay(poseX); tz = 0; tsw = val; }
  if (axis === 'arm') { tFork = val; }
};

window.setSpeed = (v) => { animSpeed = v; document.getElementById('spd-val').textContent = v.toFixed(1) + '×'; };

// ---- disassembly: the order the robot really comes apart (service order); backwards it is the assembly order.
// Directions are each part's real removal path, in its parent's frame: robot frame for the body and forklift (x along
// the rail, +y towards the rack = fork reach, z up), pod frame for the legs (+z = swivel axis towards P04 / the column,
// +y = motor side, -y = pinion side; H2 is the same leg turned over, so its directions mirror by themselves).
const H = (k) => HOLDERS[k] || [];
const both = (k) => [...H('H1/' + k), ...H('H2/' + k)];
const Z = [0, 0, 1], NZ = [0, 0, -1], Y = [0, 1, 0], NY = [0, -1, 0], X = [1, 0, 0], NX = [-1, 0, 0];
const SCREWS = [0, 0.45], PART = [0.3, 1];          // fasteners leave first, then the part
const CROSSINGS = ['X_b0_lo', 'X_b0_up', 'X_b1_lo', 'X_b1_up'];
const allX = (k) => CROSSINGS.flatMap((sc) => H(sc + '/' + k));      // one part on all 4 crossings (turntable frame)
const DISASSEMBLY = [
  { title: 'Load (skid) off the forklift tray', detail: 'lift the load off', moves: [{ objs: [refLoadMesh], dir: Z }] },
  { title: 'Robot off the rack, onto the bench', detail: 'park on bay 0 crossings, take the robot off the rails (the steps below are bench work)', moves: [
    { objs: [robotGroup], dir: NY }] },
  { title: 'R58 centre-bay shroud', detail: 'undo 4x M2 x 14 top corner + 2x M3 x 10 front screws, lift off', moves: [
    { objs: [fBayCovHwMesh], dir: Z, at: SCREWS }, { objs: [fBayCovMesh], dir: Z, at: PART }] },
  { title: 'R56 top motor + fork-tail cover', detail: 'undo 8x M3 x 10 (6 into R46B, 2 into the R46A stop wall), lift off', moves: [
    { objs: [fCoverHwMesh], dir: Z, at: SCREWS }, { objs: [fCoverMesh], dir: Z, at: PART }] },
  { title: 'R57 hold-down guide rails', detail: 'undo 5x M2 x 14 per side, lift off (frees the R50 MGN wings)', moves: [
    { objs: [fHoldHwMesh], dir: Z, at: SCREWS }, { objs: [fHoldMesh], dir: Z, at: PART }] },
  { title: 'R51 / R52 stage-2 fork tines', detail: 'slide forward off the front end of the rails', moves: [
    { objs: [fTinesMesh], dir: Y }] },
  { title: 'R50 stage-1 carriage + T8 nut + R54 / R55 pinions', detail: 'wind the T8 nut off the lead screw, slide the carriage forward', moves: [
    { objs: [fMidMesh, fNutMesh, fFastMesh, fPinLMesh, fPinRMesh], dir: Y }] },
  { title: 'Fork limit switches (KW4-3Z-3)', detail: 'unscrew, lift out', moves: [{ objs: [fSwMesh], dir: Z }] },
  { title: 'NEMA 17 + T8 lead screw + KP08', detail: 'lift the drive out of R46B', moves: [{ objs: H('fork_drive'), dir: Z }] },
  { title: 'R47 / R48 base guide rails', detail: 'undo the 2x M2 x 14 + 4x M2 x 4 anchors per rail, lift off R46A', moves: [
    { objs: H('fork_base_rails'), dir: Z }] },
  { title: 'R53 under-tray tie plate', detail: 'undo 4x M3 x 14 + 2x M5 KP08 bolts, drop it out underneath', moves: [
    { objs: [fTieMesh], dir: NZ }] },
  { title: 'R46B rear motor cradle', detail: 'undo the 2x M3 x 14 wall bolts, pull back off the 2 shear tenons', moves: [
    { objs: [fRearCradleMesh], dir: NY }] },
  { title: 'R46A forklift deck (tray)', detail: 'undo 4x M4 x 14 into the live wishbone, lift off', moves: [
    { objs: H('compartment_deck'), dir: Z }] },
  { title: 'R45 live wishbone', detail: 'undo 2x M4 x 16 into the load cell live end, lift off', moves: [
    { objs: H('live_wishbone'), dir: Z }] },
  { title: 'TAL220 load cell', detail: 'undo 2x M5 x 20 into the R41 boom, lift off', moves: [
    { objs: H('load_cell'), dir: Z }] },
  { title: 'PCB vented protective lids (Zone A/C/D)', detail: 'undo the 4x M3 corner lid screws per enclosure, pull the vented covers forward (-y)', moves: [
    { objs: [...H('pcb_body_cover'), ...H('pcb_leg_up_cover'), ...H('pcb_leg_lo_cover')], dir: NY }] },
  { title: 'Body board REV O + H1/H2 leg_hub PCBs', detail: 'unplug the 14-pin JST-XH umbilicals, undo M3 standoff screws, lift PCBs forward (-y)', moves: [
    { objs: [...H('pcb_body_board'), ...H('pcb_leg_up_board'), ...H('pcb_leg_lo_board')], dir: NY }] },
  { title: 'Body PCB heatsinks & 5015 blower fan', detail: 'undo 2x M4 blower mounting bolts on -X and pull the 4 aluminium heatsinks + 5015 blower forward (-y)', moves: [
    { objs: [...H('pcb_body_heatsinks'), ...H('pcb_body_blower')], dir: NY }] },
  { title: '3D-printed PCB enclosures + wire guides (Zone A/C/D)', detail: 'pull the 3 fitted PCB casings off R40, P10-UP and P10-LO (-y)', moves: [
    { objs: [...H('pcb_body_mount'), ...H('pcb_leg_up_mount'), ...H('pcb_leg_lo_mount')], dir: NY }] },
  { title: 'R43 battery lid + battery pack', detail: 'lift the lid, take the pack out', moves: [
    { objs: H('battery_lid'), dir: Z, at: [0, 0.6] }, { objs: H('battery_pack'), dir: Z, at: [0.35, 1] }] },
  { title: 'R41 tray boom + R42 battery pod', detail: 'undo the collar-wing M4 bolts, slide both off sideways', moves: [
    { objs: H('body_fasteners'), dir: NY, at: SCREWS },
    { objs: H('tray_boom'), dir: X, at: PART }, { objs: H('battery_pod'), dir: NX, at: PART }] },
  { title: 'P10-UP / P10-LO leg hoods', detail: 'undo 2x M3 x 14 per hood (into the P04 cheeks), pull off', moves: [
    { objs: [hoodUpperHolder], dir: Z }, { objs: [hoodLowerHolder], dir: NZ }] },
  { title: 'Climb drive, both legs: P03 cover, 623ZZ, retainer, P06 pinion', detail: 'undo the 3x M3 cover screws and the M3 in the shaft tip, pull everything off the shaft (-y)', moves: [
    { objs: both('pinion_cover'), dir: NY, at: [0, 0.6] }, { objs: both('bearing_pinion'), dir: NY, at: [0.1, 0.7] },
    { objs: both('screw_pinion'), dir: NY, at: [0.1, 0.7] }, { objs: both('retainer'), dir: NY, at: [0.25, 0.85] },
    { objs: both('pinion'), dir: NY, at: [0.4, 1] }] },
  { title: 'Climb motor, both legs: P02 cap + 4632-370', detail: 'undo 4x M3 x 12 PT + the 3 clamp bolts, P02 off, slide the motor out (+y)', moves: [
    { objs: both('screws_cap'), dir: Y, at: SCREWS }, { objs: both('motor_cap'), dir: Y, at: [0.25, 0.8] },
    { objs: [...both('motor_housing'), ...both('motor_shaft')], dir: Y, at: [0.5, 1] }] },
  { title: 'Swivel axle, both legs: M4 end screws + axle + spacers', detail: 'undo both M4 x 10, push the axle out of the top', moves: [
    { objs: both('m8_hardware'), dir: Z }] },
  { title: 'Carriage, both legs: P01 + MT0134 plate + V-wheels + cam + P08', detail: 'the turning carriage comes away from P04 (off the 608ZZ pair)', moves: [
    { objs: ['carriage_pod', 'gear_40t', 'gantry_plate', 'v_wheels', 'fasteners_turn', 'cp_pod_cam', 'sensors_pod_turn', 'sensors_hardware', 'motor_housing',
             'motor_cap', 'screws_cap', 'motor_shaft', 'pinion', 'retainer', 'screw_pinion', 'bearing_pinion', 'pinion_cover']
             .flatMap((k) => both(k)).filter((h) => h.parent && h.parent !== lowerHub.climbPivot && h.parent !== upperHub.climbPivot)
             .concat([lowerHub.climbPivot, upperHub.climbPivot]), dir: NZ }] },
  { title: 'Swivel servo, both legs: P05 20T gear, horn, TD-8125MG', detail: 'undo the horn screws and the spline screw, gear off, 4x M3 x 14 PT, servo out', moves: [
    { objs: [...both('gear_20t'), ...both('alum_horn'), ...both('servo_spline'), ...both('fasteners_gear')], dir: NZ, at: [0, 0.6] },
    { objs: both('servo_body'), dir: NZ, at: [0.4, 1] }] },
  { title: 'P04 body mounts off the column (both legs)', detail: 'undo 4x M4 x 35 per leg through the column, take P04 + 608ZZ pair + the P09 sensor PCB away', moves: [
    { objs: [...both('body_mount'), ...both('bearing_bot'), ...both('bearing_top'), ...both('fasteners_fixed'), ...both('sensors_pod_fixed')], dir: NZ }] },
  { title: 'R40 body collar', detail: 'with the upper leg off, slide the collar up off the column', moves: [
    { objs: H('body_collar'), dir: Z }] },
  // ---- rack. Crossing turntable frame: x along the turning rail piece, +z = pivot axis towards the robot side
  { title: 'Crossing turntables off their pivots (all 4)', detail: 'undo the M8 nyloc + washer + disc spring at the back of the bracket, pull the turntable off; the 608ZZ pair stays in the M11 housing', moves: [
    { objs: ['xp_rail', 'xp_rack', 'xp_rotor', 'xp_rotor_screws', 'xp_stop_pin', 'xp_tnuts', 'xp_pivot_m8_stack', 'deadbolt'].flatMap(allX), dir: Z }] },
  { title: 'Center-Presence deadbolts off the rail pieces', detail: 'undo 2x M5 (XP-LBK into the rail T-slot), slide the deadbolt assembly (guide, rocker, pin, spring) out along the slot', moves: [
    { objs: allX('deadbolt'), dir: X }] },
  { title: 'Rotor discs, stop pins + T-nuts off the rail pieces', detail: 'undo 2x M5 x 10 rotor screws and the M5 stop pin; the M8 bolt + spacers come out with the rotor', moves: [
    { objs: ['xp_rotor', 'xp_rotor_screws', 'xp_stop_pin', 'xp_tnuts', 'xp_pivot_m8_stack'].flatMap(allX), dir: NZ }] },
  { title: 'In-slot rack segments out of the turning rail pieces', detail: 'slide each XP-RCK out of its rail slot', moves: [
    { objs: allX('xp_rack'), dir: NX }] },
  { title: '608ZZ pivot pairs out of the M11 housings', detail: 'press the preloaded pair out towards the front', moves: [
    { objs: allX('xp_pivot_608zz'), dir: Z }] },
  // ---- rack, world frame: x along the horizontal rails, +y into the rack (towards the shelf frames), z up
  { title: 'In-slot racks out of the 2020 rails', detail: 'slide the horizontal racks (RK-H*) out along x and the vertical racks (RK-V*) out of the top', moves: [
    { objs: H('racks_horiz'), dir: X }, { objs: H('racks_vert'), dir: Z }] },
  { title: 'Rails + fixed crossing brackets off the standoffs', detail: 'undo the M5 T-slot bolts and M6 bracket bolts, take the rails and the FX-BKT brackets (with their magnets) off forwards', moves: [
    { objs: H('rack_mount_hw'), dir: NY, at: SCREWS },
    { objs: [...H('rails_horiz'), ...H('rails_vert')], dir: NY, at: PART },
    { objs: [...H('crossings_fixed'), ...H('crossing_magnets')], dir: NY, at: PART }] },
  { title: 'Standoffs off the rack posts', detail: 'crossing standoff brackets, vertical tie-arms and horizontal standoffs come off forwards; the 2-bay shelf frames are left', moves: [
    { objs: [...H('rack_mounts_cross'), ...H('rack_mounts_vert'), ...H('rack_mounts_horiz')], dir: NY }] },
];
// zones: the robot's bench steps stack among themselves, the rack's among themselves; the first two steps against all
const RACK_FROM = DISASSEMBLY.findIndex((st) => st.title.startsWith('Crossing turntables'));
DISASSEMBLY.forEach((st, i) => { if (i >= 2) st.zone = i >= RACK_FROM ? 'rack' : 'robot'; });
const dis = new Disassembly(DISASSEMBLY);
const expSl = document.getElementById('exp-sl');
expSl.max = String(dis.length);
let explodeAnim = null;
window.setExplode = (t) => {
  dis.set(t);
  expSl.value = dis.t;
  const n = dis.length, done = Math.floor(dis.t + 1e-6);
  document.getElementById('exp-val').textContent = `${Math.min(n, Math.ceil(dis.t - 1e-6))} / ${n}`;
  const box = document.getElementById('exp-step');
  if (dis.t < 0.01) box.innerHTML = '<b>Assembled</b><small>step forward to take the robot apart in service order; step back to assemble</small>';
  else { const { index, step } = dis.step(); box.innerHTML = `<b>${index + 1}. ${step.title}</b><small>${step.detail}</small>`; }
  document.getElementById('e-0').classList.toggle('active', dis.t < 0.01);
  document.getElementById('e-100').classList.toggle('active', done >= n);
};
window.explodeTo = (target) => {                 // animate to a step (1 step = 0.6 s)
  cancelAnimationFrame(explodeAnim);
  const t0 = dis.t, t1 = Math.max(0, Math.min(dis.length, target)), dur = Math.max(250, Math.abs(t1 - t0) * 600), start = performance.now();
  const tick = (now) => {
    const f = Math.min(1, (now - start) / dur);
    setExplode(t0 + (t1 - t0) * f);
    if (f < 1) explodeAnim = requestAnimationFrame(tick);
  };
  explodeAnim = requestAnimationFrame(tick);
};
window.explodeStep = (d) => explodeTo(d > 0 ? Math.floor(dis.t + 1e-6) + 1 : Math.ceil(dis.t - 1e-6) - 1);
window.explodePlay = () => explodeTo(dis.t >= dis.length - 1e-6 ? 0 : dis.length);
setExplode(Number(new URLSearchParams(location.search).get('explode')) || 0);   // ?explode=N opens at step N (docs, links)
const layoutTimer = setInterval(() => {            // lay the steps out from the part sizes once every mesh has loaded
  if (!dis.ready()) return;
  clearInterval(layoutTimer);
  dis.layout();
  setExplode(dis.t);
}, 500);

// ---- parts tree: labels use the part IDs of the dashboard catalog (PRINT_PARTS_CATALOG)
const podSpec = (sc, label) => ({ label, color: '#2e8ee6', children: [
  { label: 'Turning carriage', color: '#2e8ee6', children: [
    { label: 'P01 carriage pod + arm', color: '#2e8ee6', parts: [sc + '/carriage_pod'] },
    { label: 'P11 40T swivel gear', color: '#d97706', parts: [sc + '/gear_40t'] },
    { label: 'P02 motor cap', color: '#1b4a99', parts: [sc + '/motor_cap'] },
    { label: 'P03 pinion cover', color: '#8fd0ff', parts: [sc + '/pinion_cover'] },
    { label: 'XP-LCM deadbolt trigger cam', color: '#f59e0b', parts: [sc + '/cp_pod_cam'] },
    { label: 'MT0134 gantry plate + V-wheels', color: '#22262d', parts: [sc + '/gantry_plate', sc + '/v_wheels'] },
    { label: 'Climb motor (4632-370)', color: '#b4bcc8', parts: [sc + '/motor_housing', sc + '/bearing_pinion'] },
    { label: 'Fasteners', color: '#9aa5b4', parts: [sc + '/fasteners_turn', sc + '/screws_cap'] },
    { label: 'P08 + P08 sensor PCB (2x 49E)', color: '#06b6d4', parts: [sc + '/sensors_pod_turn', sc + '/sensors_hardware'] },
  ] },
  { label: 'Climb drive: P06 pinion + shaft', color: '#eb7a24', parts: [sc + '/motor_shaft', sc + '/pinion', sc + '/retainer', sc + '/screw_pinion'] },
  { label: 'P04 body mount (fixed)', color: '#33b873', parts: [sc + '/body_mount', sc + '/bearing_bot', sc + '/bearing_top', sc + '/m8_hardware', sc + '/fasteners_fixed', sc + '/sensors_pod_fixed'] },
  { label: 'Swivel servo: TD-8125MG + P05 20T', color: '#c41e24', parts: [sc + '/servo_body', sc + '/gear_20t', sc + '/alum_horn', sc + '/servo_spline', sc + '/fasteners_gear'] },
] });
const crossSpec = (key, label) => ({ label, color: '#7c8a9c', children: [
  { label: 'Turntable: rail piece, rack, rotor, pivot', color: '#a8b2c0', parts: ['xp_rail', 'xp_rack', 'xp_rotor', 'xp_pivot_608zz', 'xp_pivot_m8_stack', 'xp_rotor_screws', 'xp_stop_pin', 'xp_tnuts'].map(k => key + '/' + k) },
  { label: 'Center-Presence deadbolt (XP-LBK, XP-LRC, pin, spring)', color: '#22c55e', parts: [key + '/deadbolt'] },
] });
const TREE = { label: 'Everything', open: true, children: [
  { label: 'Robot', color: '#2e8ee6', open: true, children: [
    { label: 'Swivel legs', color: '#2e8ee6', children: [podSpec('H1', 'H1 upper leg'), podSpec('H2', 'H2 lower leg (mirrored)')] },
    { label: 'Column + leg hoods', color: '#a855f7', children: [
      { label: 'M-COL column + anti-crush plugs', color: '#cbd5e1', parts: ['column_bar', 'anti_crush_inserts'] },
      { label: 'P10-UP / P10-LO leg hoods', color: '#a855f7', parts: ['leg_hood_upper', 'leg_hood_lower'] },
    ] },
    { label: 'Body', color: '#1f7a4d', children: [
      { label: 'B01 body collar', color: '#1f7a4d', parts: ['body_collar', 'body_fasteners'] },
      { label: 'B03 battery pod + pack', color: '#66bb6a', parts: ['battery_pod', 'battery_lid', 'battery_pack'] },
      { label: 'Load-cell boom + wishbone (TAL220)', color: '#2563eb', parts: ['tray_boom', 'live_wishbone', 'load_cell'] },
    ] },
    { label: 'Electronics (PCBs + mounts + vented lids)', color: '#15803d', children: [
      { label: 'Body board + cooling shroud + wire guides (Zone A)', color: '#15803d', parts: ['pcb_body_mount', 'pcb_body_board'] },
      { label: 'Body cooling (4x heatsinks + 5015 blower fan)', color: '#94a3b8', parts: ['pcb_body_heatsinks', 'pcb_body_blower'] },
      { label: 'Body vented protective cover (Zone A)', color: '#22c55e', parts: ['pcb_body_cover'] },
      { label: 'H1 leg_hub + shroud + guide (Zone D)', color: '#1e40af', parts: ['pcb_leg_up_mount', 'pcb_leg_up_board'] },
      { label: 'H1 vented protective cover (Zone D)', color: '#3b82f6', parts: ['pcb_leg_up_cover'] },
      { label: 'H2 leg_hub + shroud + guide (Zone C)', color: '#1e40af', parts: ['pcb_leg_lo_mount', 'pcb_leg_lo_board'] },
      { label: 'H2 vented protective cover (Zone C)', color: '#3b82f6', parts: ['pcb_leg_lo_cover'] },
      { label: 'Wire harness (non-printed reference)', color: '#f97316', parts: ['wire_harness'] },
    ] },
    { label: 'Forklift (Objects Compartment)', color: '#f97316', children: [
      { label: 'R46A/B deck, R47 cradle, R48 tie', color: '#26a69a', parts: ['compartment_deck', 'fork_rear_cradle', 'fork_under_tie'] },
      { label: 'Base MGN rails + drive (NEMA17, T8)', color: '#00897b', parts: ['fork_base_rails', 'fork_drive'] },
      { label: 'Stage 1 carriage + T8 nut', color: '#43a047', parts: ['fork_mid_stage', 'fork_t8_nut', 'fork_mid_fasteners'] },
      { label: 'R51/R52 1:2 rack pinions', color: '#eab308', parts: ['fork_pinion_left', 'fork_pinion_right'] },
      { label: 'Stage 2 fork tines', color: '#f97316', parts: ['fork_tines'] },
      { label: 'R57 hold-down rails', color: '#6366f1', parts: ['fork_hold_rails', 'fork_hold_fasteners'] },
      { label: 'R56 top motor + tail cover', color: '#0e7490', parts: ['fork_top_cover', 'fork_cover_fasteners'] },
      { label: 'R58 shroud + front L-shield', color: '#0284c7', parts: ['fork_bay_cover', 'fork_bay_cover_fasteners'] },
      { label: 'Limit switches (KW4-3Z-3)', color: '#16a34a', parts: ['fork_limit_switches'] },
    ] },
  ] },
  { label: 'Rack', color: '#94a3b8', open: true, children: [
    { label: '2020 rails + in-slot racks (RK-*)', color: '#94a3b8', parts: ['rails_vert', 'racks_vert', 'rails_horiz', 'racks_horiz'] },
    { label: 'Crossings', color: '#7c8a9c', children: [
      { label: 'Fixed brackets + pivot housings', color: '#7c8a9c', parts: ['crossings_fixed'] },
      crossSpec('X_b0_lo', 'Bay 0 lower crossing'), crossSpec('X_b0_up', 'Bay 0 upper crossing'),
      crossSpec('X_b1_lo', 'Bay 1 lower crossing'), crossSpec('X_b1_up', 'Bay 1 upper crossing'),
      { label: 'Alignment magnets', color: '#e11d48', parts: ['crossing_magnets'] },
    ] },
    { label: 'Rail + crossing mounts', color: '#fb7185', children: [
      { label: 'Crossing plate standoff brackets (L / R)', color: '#fb7185', parts: ['rack_mounts_cross'] },
      { label: 'Vertical rail bridge + tie-arms', color: '#f43f5e', parts: ['rack_mounts_vert'] },
      { label: 'Horizontal rail standoffs', color: '#fda4af', parts: ['rack_mounts_horiz'] },
      { label: 'Mount bolts, nuts + T-nuts (M6 / M5)', color: '#cbd5e1', parts: ['rack_mount_hw'] },
    ] },
    { label: '2-bay shelf racks', color: '#64748b', state: 'ghost', parts: ['rack_bays'] },
    { label: 'Load (skid)', color: '#eab308', parts: ['ref_load'] },
  ] },
] };
const tree = new PartTree(document.getElementById('part-tree'), (key) => HOLDERS[key]);
tree.build(TREE);
const unlisted = Object.keys(HOLDERS).filter(k => !JSON.stringify(TREE).includes('"' + k + '"') && !/\/(cp_|deadbolt)/.test(k));
if (unlisted.length) console.warn('parts not in the tree:', unlisted);
// hover a part: its tree label next to the cursor (sim/web/hover_label.js)
for (const [key, holders] of Object.entries(HOLDERS)) holders.forEach((h) => { h.userData.partKey = key; });
const PART_LABELS = labelsFromTree(TREE);
// viewer part -> its rows in the dashboard's Print & Build Parts catalog (PRINT_PARTS_CATALOG ids); click opens the first
const PART_CATALOG = {
  carriage_pod: ['P01'], gear_40t: ['P11'], motor_cap: ['P02'], pinion_cover: ['P03'], body_mount: ['P04'], gear_20t: ['P05'],
  pinion: ['P06'], retainer: ['RET'], sensors_pod_turn: ['P08'],   // sensors_pod_fixed = the P09 sensor PCB (P09 retired): no printed part
  cp_pod_cam: ['XP-LCM'],
  leg_hood_upper: ['P10-UP'], leg_hood_lower: ['P10-LO'], column_bar: ['M-COL'], anti_crush_inserts: ['P07', 'P07B'],
  body_collar: ['R40'], tray_boom: ['R41'], battery_pod: ['R42'], battery_lid: ['R43'], live_wishbone: ['R45'],
  pcb_body_mount: ['R60'], pcb_body_cover: ['R61'],
  pcb_leg_up_mount: ['P12-UP'], pcb_leg_up_cover: ['P13-UP'],
  pcb_leg_lo_mount: ['P12-LO'], pcb_leg_lo_cover: ['P13-LO'],
  compartment_deck: ['R46A'], fork_rear_cradle: ['R46B'], fork_under_tie: ['R53'], fork_base_rails: ['R47', 'R48'],
  fork_mid_stage: ['R50'], fork_tines: ['R51', 'R52'], fork_pinion_left: ['R54'], fork_pinion_right: ['R55'],
  fork_top_cover: ['R56'], fork_hold_rails: ['R57'], fork_bay_cover: ['R58'], fork_drive: ['M-T8', 'M-ROD'],
  crossings_fixed: ['FX-BKT', 'M11'], xp_rail: ['XP-RAIL'], xp_rack: ['XP-RCK'], xp_rotor: ['XP-ROT'],
  xp_pivot_m8_stack: ['M13', 'M14', 'M15'], xp_stop_pin: ['M16'], cp_bracket: ['XP-LBK'], cp_rocker: ['XP-LRC'],
  cp_rocker_locked: ['XP-LRC'], cp_pin: ['M17'], cp_pin_locked: ['M17'],
  racks_vert: ['RK-VUP-1', 'RK-VUP-2', 'RK-VUP-3', 'RK-VMB'], racks_horiz: ['RK-HL', 'RK-HB', 'RK-HR-1', 'RK-HR-2'],
  rails_vert: ['M-VUP', 'M-VMB'], rails_horiz: ['M-HL', 'M-HB', 'M-HR'],
};
function openInCatalog(id) {                      // inside the dashboard: ask it to switch pages; on its own: go to the dashboard
  if (window.parent !== window) window.parent.postMessage({ type: 'rl5-open-part', id }, location.origin);
  else location.href = '/#print-parts&part=' + encodeURIComponent(id);
}
const catalogLink = (key) => {
  const ids = PART_CATALOG[key.split('/').pop()];
  return ids ? { text: `open ${ids.join(', ')} in Print & Build Parts`, go: () => openInCatalog(ids[0]) } : null;
};
new HoverLabel(renderer.domElement, camera, scene, (key) => PART_LABELS[key], catalogLink);

window.setDetail = (light) => { if (light !== LIGHT) location.search = light ? '?light=1' : ''; };
document.getElementById(LIGHT ? 'q-light' : 'q-full').classList.add('active');
window.resetCam = () => { camera.position.set(520, 440, 680); controls.target.set(180, 250, -40); controls.update(); };
window.focusForklift = () => { camera.position.set(poseX + 340, 280 + poseZ, 300); controls.target.set(poseX + 180, 185 + poseZ, 150); controls.update(); };
window.focusLegs = () => { camera.position.set(poseX - 180, 210 + poseZ, 320); controls.target.set(poseX, 180 + poseZ, 80); controls.update(); };

let last = performance.now(), lastRenderMs = 0, lastHudMs = 0, camDirty = true;
const markDirty = () => { camDirty = true; };
controls.addEventListener('change', markDirty);
['click', 'change', 'input', 'resize', 'rl-hover-dirty'].forEach((ev) => window.addEventListener(ev, markDirty, true));
const elPhase = document.getElementById('phase-lbl');
const elXSl = document.getElementById('x-sl'), elZSl = document.getElementById('z-sl');
const elSwSl = document.getElementById('sw-sl'), elArmSl = document.getElementById('arm-sl');
const elXVal = document.getElementById('x-val'), elZVal = document.getElementById('z-val');
const elSwVal = document.getElementById('sw-val'), elArmVal = document.getElementById('arm-val');
let lastPhaseTxt = '', lastPoseSig = '';

function animate(now) {
  requestAnimationFrame(animate);
  now = now || performance.now();
  // Zero GPU/CPU burn when tab or iframe is hidden
  if (document.hidden) { last = now; return; }
  // Cap steady auto-demo to 30 FPS (full speed during user orbit/drag!) to keep laptops cool
  const minInterval = window.__rlInteracting ? 14 : 33;
  if (now - lastRenderMs < minInterval) return;

  const dt = Math.min(0.08, (now - last) / 1000) * animSpeed;
  last = now;

  if (mode === 'auto' && animSpeed > 0) {
    const [gx, gz, gsw, gfork, carry, shelfClampZ, dropX, dropZ, lbl, holdSec] = AUTO[wp];
    tx = gx; tz = gz; tsw = gsw; tFork = gfork;
    carryingLoad = carry; activeShelfZ = shelfClampZ;
    if (lbl !== lastPhaseTxt) { elPhase.textContent = lbl; lastPhaseTxt = lbl; }
    stepPlanner(dt);
    if (reached()) {
      dwell += dt;
      if (dwell > holdSec) {
        dwell = 0;
        loadBayX = dropX;
        loadShelfZ = dropZ;
        wp = (wp + 1) % AUTO.length;
      }
    }
  } else {
    stepPlanner(dt > 0 ? dt : 0.016);
  }

  const poseSig = `${poseX.toFixed(2)},${poseZ.toFixed(2)},${swL.toFixed(2)},${swU.toFixed(2)},${forkMm.toFixed(2)},${carryingLoad ? 1 : 0},${loadBayX},${loadShelfZ},${dis.t.toFixed(3)}`;
  const moved = poseSig !== lastPoseSig;
  if (moved) {
    lastPoseSig = poseSig;
    robotGroup.position.set(poseX, 0, poseZ);
    lowerHub.carriagePivot.rotation.z = swL * Math.PI / 180;
    upperHub.carriagePivot.rotation.z = swU * Math.PI / 180;
    lowerHub.servoPivot.rotation.z = -2.0 * swL * Math.PI / 180;
    upperHub.servoPivot.rotation.z = -2.0 * swU * Math.PI / 180;

    BAYS.forEach((bx, i) => { if (Math.abs(poseX - bx) < 0.5 && poseZ < 0.05) { crossAng[`b${i}_lo`] = swL; crossAng[`b${i}_up`] = swU; } });
    for (const [k, g] of Object.entries(crossingTurns)) g.rotation.z = crossAng[k] * Math.PI / 180;
    BAYS.forEach((bx, i) => {             // deadbolt: unlocked only where the robot is parked on the crossings
      const parked = Math.abs(poseX - bx) < 0.5 && poseZ < 0.05;
      setCrossLock(`b${i}_lo`, !parked); setCrossLock(`b${i}_up`, !parked);
    });

    const climbAng = (poseZ + poseX) / 10.5;
    upperHub.climbPivot.rotation.y = -climbAng;
    lowerHub.climbPivot.rotation.y = climbAng;

    fMidMesh.position.set(0, 0.5 * forkMm, 0);
    fPinLMesh.position.set(148.5, -202.0 + 0.5 * forkMm, 0);
    fPinLMesh.rotation.z = -(0.5 * forkMm) / 8.0;
    fPinRMesh.position.set(211.5, -202.0 + 0.5 * forkMm, 0);
    fPinRMesh.rotation.z = (0.5 * forkMm) / 8.0;
    fNutMesh.position.set(0, 0.5 * forkMm, 0);
    fFastMesh.position.set(0, 0.5 * forkMm, 0);
    fTinesMesh.position.set(0, forkMm, 0);

    if (carryingLoad) {
      const clampZ = (mode === 'auto') ? activeShelfZ : loadShelfZ;
      const shelfLz = Math.max(clampZ - 3.6, poseZ - 5.3);
      const tTray = Math.max(0, Math.min(1, (220.0 - forkMm) / 220.0));
      const lz = shelfLz * (1.0 - tTray) + poseZ * tTray;
      refLoadMesh.position.set(poseX, forkMm, lz);
    } else {
      refLoadMesh.position.set(loadBayX, 240, loadShelfZ - 3.6);
    }

    // Throttle HUD DOM updates to ~8 Hz (125 ms) instead of every WebGL frame
    if (now - lastHudMs >= 125) {
      lastHudMs = now;
      if (mode === 'auto') {
        elXSl.value = poseX; elZSl.value = poseZ; elSwSl.value = (swL + swU) / 2; elArmSl.value = forkMm;
      }
      elXVal.textContent = poseX.toFixed(1) + ' mm';
      elZVal.textContent = poseZ.toFixed(1) + ' mm';
      elSwVal.textContent = `L ${swL.toFixed(0)}° / U ${swU.toFixed(0)}°`;
      elArmVal.textContent = forkMm.toFixed(1) + ' mm';
    }
  }

  const ctrlMoved = controls.update();
  if (moved || ctrlMoved || camDirty || window.__rlInteracting) {
    camDirty = false;
    lastRenderMs = now;
    renderer.render(scene, camera);
  }
}
animate();

window.addEventListener('resize', () => {
  camera.aspect = window.innerWidth / window.innerHeight;
  camera.updateProjectionMatrix();
  renderer.setSize(window.innerWidth, window.innerHeight);
});
</script>
</body>
</html>
"""


class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        if self.path == "/" or self.path.startswith("/?"):
            body = HTML.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return

        if self.path.startswith("/web/"):                       # shared JS components (sim/web/)
            fpath = os.path.join(WEB_DIR, os.path.basename(self.path.split("?", 1)[0]))
            if os.path.isfile(fpath):
                with open(fpath, "rb") as f:
                    data = f.read()
                self.send_response(200)
                self.send_header("Content-Type", "text/javascript; charset=utf-8")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
                return

        if self.path.startswith("/light/"):                     # low-poly GLBs (cad/export_light.py)
            rel = self.path.split("?", 1)[0][len("/light/"):]
            fpath = os.path.realpath(os.path.join(LIGHT_DIR, rel))
            if fpath.startswith(os.path.realpath(LIGHT_DIR) + os.sep) and os.path.isfile(fpath):
                with open(fpath, "rb") as f:
                    data = f.read()
                self.send_response(200)
                self.send_header("Content-Type", "model/gltf-binary")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
                return

        if self.path.startswith("/meshes_pod/") or self.path.startswith("/meshes_full/"):
            base = POD_MESH_DIR if self.path.startswith("/meshes_pod/") else FULL_MESH_DIR
            fname = os.path.basename(self.path.split("?", 1)[0])
            fpath = os.path.join(base, fname)
            if os.path.isfile(fpath):
                with open(fpath, "rb") as f:
                    data = f.read()
                self.send_response(200)
                self.send_header("Content-Type", "application/octet-stream")
                self.send_header("Content-Length", str(len(data)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(data)
                return

        self.send_error(404)


def main():
    socketserver.TCPServer.allow_reuse_address = True
    for port in range(8896, 8912):
        try:
            srv = http.server.ThreadingHTTPServer(("127.0.0.1", port), Handler)
            break
        except OSError:
            continue
    else:
        raise RuntimeError("No free port in 8896..8911")

    url = f"http://127.0.0.1:{port}/"
    print(f"RackLift5 robot view -> {url}")
    threading.Timer(0.4, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        srv.shutdown()


if __name__ == "__main__":
    main()
