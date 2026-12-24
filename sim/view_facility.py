"""RackLift5 facility preview - the planned full system: long continuous rack lines, stacked in tiers, many robots at once.

A preview of the planned deployment, not something built yet. Our current 2-bay rack module (rails, in-slot racks,
crossing turntables with the Center-Presence deadbolt, standoffs, shelf frames) is joined end to end at the bay pitch
into one continuous line per row (each module's horizontal rails are trimmed where they meet the next, so the line has
one seamless rail), and lines are stacked in tiers. One robot works each line (row x tier): it can reach every bay of its
line, with the same leg swivel, crossing turntable and deadbolt behaviour as the robot view.
The whole system is one connected grid:
  - tiers stack tight (pitch = vertical rail top - the next tier's lower crossing piece bottom, from the meshes) and by
    default every bay's vertical rail runs on into the tier above (the "tier links" slider can thin them out)
  - row links (off by default) only mark where rows could be joined, at the line ends: the robot cannot turn onto a
    cross rail (its legs swivel only between vertical and horizontal), so how a robot changes rows is still to be designed
Robots stay on their own line for now: moving between lines is the switching design that comes next.
Selling point shown on screen: the grid can go as high as the building allows on a small floor, robots reach every slot,
including the ones above human reach (a plane at ~2 m), and the panel counts slots per m2 of floor and slots out of reach.

Built from robot_rig.json + the GLB models through sim/web/rig_scene.js (the same data and transform chain as the C++
sim), so it always shows the current parts. Served by the dashboard only (view "facility", mount /meshes_build/ ->
sim/build/). Needs `pixi run light-models` + `pixi run rig`. URL options: ?full=1 (full-detail meshes),
?rows=N&bays=N&tiers=N&robots=N&tierlinks=N&rowlinks=N (layout).
"""

HTML = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8"/>
<title>RackLift5 · Facility preview (planned)</title>
<style>
  html, body { margin: 0; height: 100%; background: #0b101b; color: #dce4f0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; overflow: hidden; }
  #wrap { position: fixed; inset: 0; }
  #panel { position: fixed; top: 14px; left: 14px; width: 330px; background: rgba(18,24,34,.92); backdrop-filter: blur(10px);
           border: 1px solid rgba(255,255,255,.12); border-radius: 12px; padding: 14px; font-size: 12px; box-shadow: 0 12px 32px rgba(0,0,0,.45); }
  h1 { font-size: 14.5px; margin: 0 0 2px; font-weight: 650; }
  .sub { font-size: 11px; color: #94a3b8; margin-bottom: 8px; line-height: 1.4; }
  .tag { display: inline-block; font-size: 10px; padding: 1px 7px; border-radius: 999px; background: rgba(232,163,23,.15); color: #fcd38d;
         border: 1px solid rgba(232,163,23,.4); margin-bottom: 8px; }
  .sec { margin-top: 10px; padding-top: 9px; border-top: 1px solid rgba(255,255,255,.10); }
  .sec-title { font-size: 10.5px; text-transform: uppercase; letter-spacing: .06em; color: #94a3b8; margin-bottom: 6px; font-weight: 600; }
  .ph { font-size: 14px; vertical-align: -2px; }
  .sl { display: grid; grid-template-columns: 16px 88px minmax(0,1fr) 34px; gap: 6px; align-items: center; margin: 6px 0; }
  .sl .ph { color: #94a3b8; } .sl label { font-size: 11px; color: #cbd5e1; } .sl span { text-align: right; font-variant-numeric: tabular-nums; }
  input[type=range] { width: 100%; accent-color: #3b82f6; }
  .tools { display: flex; gap: 4px; flex-wrap: wrap; }
  button { background: #232b3a; color: #dce4f0; border: 1px solid rgba(255,255,255,.14); border-radius: 6px; padding: 5px 8px; font-size: 11px;
           cursor: pointer; display: inline-flex; align-items: center; gap: 5px; }
  button:hover { background: #2f3a4f; } button.active { background: #2563eb; border-color: #3b82f6; color: #fff; }
  .stats { display: grid; grid-template-columns: repeat(3, 1fr); gap: 4px; }
  .stats div { background: #151c28; border: 1px solid rgba(255,255,255,.08); border-radius: 6px; padding: 5px 7px; }
  .stats b { display: block; font-size: 15px; } .stats small { color: #94a3b8; font-size: 10px; }
  #robots { margin-top: 6px; display: flex; flex-direction: column; gap: 3px; max-height: 170px; overflow-y: auto; }
  #robots div { display: flex; gap: 6px; align-items: center; font-size: 11px; color: #cbd5e1; cursor: pointer; padding: 2px 4px; border-radius: 4px; }
  #robots div:hover { background: rgba(255,255,255,.05); }
  #robots i.dot { width: 8px; height: 8px; border-radius: 50%; display: inline-block; flex-shrink: 0; }
  #loading { position: fixed; inset: 0; display: grid; place-items: center; color: #94a3b8; pointer-events: none; }
</style>
<script type="importmap">
{ "imports": { "three": "https://unpkg.com/three@0.160.0/build/three.module.js", "three/addons/": "https://unpkg.com/three@0.160.0/examples/jsm/" } }
</script>
<link rel="stylesheet" href="https://unpkg.com/@phosphor-icons/web@2.1.1/src/regular/style.css"/>
</head>
<body>
<div id="wrap"></div>
<div id="loading">Loading the rack modules and robots…</div>
<div id="panel">
  <h1>RackLift5 · Facility preview</h1>
  <div class="tag"><i class="ph ph-compass-tool"></i> planned layout · not built yet</div>
  <div class="sub">Our 2-bay rack module joined into one grid: long lines, tiers stacked tight with every vertical rail running on
    into the tier above. One robot per line; how a robot changes rows is designed next.</div>

  <div class="sec">
    <div class="sec-title">Layout</div>
    <div class="sl"><i class="ph ph-rows"></i><label for="rowsSl">Rows</label><input id="rowsSl" type="range" min="1" max="5" step="1" value="3"/><span id="rowsV">3</span></div>
    <div class="sl"><i class="ph ph-columns"></i><label for="racksSl">Bays per row</label><input id="racksSl" type="range" min="2" max="16" step="2" value="6"/><span id="racksV">6</span></div>
    <div class="sl"><i class="ph ph-stack"></i><label for="tiersSl">Tiers (height)</label><input id="tiersSl" type="range" min="1" max="8" step="1" value="2"/><span id="tiersV">2</span></div>
    <div class="sl" title="Bays per line where the vertical rail runs on into the tier above"><i class="ph ph-arrows-vertical"></i><label for="tierLinkSl">Tier links</label><input id="tierLinkSl" type="range" min="0" max="16" step="1" value="16"/><span id="tierLinkV">all</span></div>
    <div class="sl" title="Where rows could be joined, at the line ends (marker only: the row-change mechanism is still to be designed)"><i class="ph ph-arrows-left-right"></i><label for="rowLinkSl">Row links</label><input id="rowLinkSl" type="range" min="0" max="2" step="1" value="0"/><span id="rowLinkV">0</span></div>
    <div class="sl"><i class="ph ph-robot"></i><label for="robotsSl">Robots</label><input id="robotsSl" type="range" min="0" max="15" step="1" value="6"/><span id="robotsV">6</span></div>
  </div>

  <div class="sec">
    <div class="sec-title">Run</div>
    <div class="tools">
      <button id="playBtn" class="active" title="Play / pause"><i class="ph ph-pause"></i> Pause</button>
      <button id="camBtn" title="Overview camera"><i class="ph ph-arrow-counter-clockwise"></i> Overview</button>
    </div>
    <div class="sl"><i class="ph ph-gauge"></i><label for="spdSl">Speed</label><input id="spdSl" type="range" min="0.25" max="4" step="0.25" value="1"/><span id="spdV">1×</span></div>
    <div class="stats">
      <div><b id="stRacks">0</b><small>bays</small></div>
      <div><b id="stSlots">0</b><small>shelf slots</small></div>
      <div><b id="stMoves">0</b><small>loads moved</small></div>
      <div><b id="stTier">0</b><small>tier links</small></div>
      <div><b id="stRow">0</b><small>row links</small></div>
      <div><button id="mkBtn" class="active" style="width:100%;justify-content:center" title="Highlight the connectors"><i class="ph ph-eye"></i> Links</button></div>
    </div>
    <div class="sec-title" style="margin-top:9px">Height on a small floor</div>
    <div class="stats">
      <div><b id="stH">0</b><small>height (m)</small></div>
      <div><b id="stFloor">0</b><small>floor (m²)</small></div>
      <div><b id="stDens">0</b><small>slots / m² floor</small></div>
      <div style="grid-column: span 3"><b id="stHigh">0</b><small id="stHighT">slots above human reach (≈ 2 m): robots only</small></div>
    </div>
    <div id="robots"></div>
  </div>
</div>

<script type="module">
import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { loadRig, RackModule, RobotInstance, loadMesh, LOAD_REST_DZ } from '/web/rig_scene.js';
import { HoverLabel } from '/web/hover_label.js';
import { attachPerfOptimizer } from '/web/perf_opt.js';

const Q = new URLSearchParams(location.search);
const ROW_PITCH = 1000;            // mm between rows: shelf frames 180 + robot 340 deep + aisle
const FRAME_TOP = 1000;            // mm: top of the 2-bay shelf frames (a vertical rail that is no tier link stops here)
const HUMAN_REACH = 2000;          // mm: highest shelf a person reaches without a ladder (rule of thumb)
const ROBOT_COLORS = ['#38bdf8', '#f472b6', '#a3e635', '#fbbf24', '#c084fc', '#2dd4bf', '#fb7185', '#facc15', '#60a5fa'];

const wrap = document.getElementById('wrap');
const scene = new THREE.Scene();
scene.background = new THREE.Color(0x0b101b);
const camera = new THREE.PerspectiveCamera(42, innerWidth / innerHeight, 5, 30000);
const renderer = new THREE.WebGLRenderer({ antialias: true, powerPreference: 'high-performance' });
renderer.setPixelRatio(Math.min(devicePixelRatio, 1.75));
renderer.setSize(innerWidth, innerHeight);
wrap.appendChild(renderer.domElement);
const controls = new OrbitControls(camera, renderer.domElement);
controls.enableDamping = true;
const perf = attachPerfOptimizer({ renderer, camera, controls });
scene.add(new THREE.HemisphereLight(0xdbeafe, 0x1e293b, 1.35));
const key = new THREE.DirectionalLight(0xffffff, 1.5); key.position.set(3500, 7500, 5200); scene.add(key);
const root = new THREE.Group(); root.rotation.x = -Math.PI / 2; scene.add(root);      // rack frame (z up) -> y-up scene
let grid = null;

const assets = await loadRig('/meshes_build/', { light: !Q.has('full') });
const C = assets.C;
document.getElementById('loading').remove();
const shelves = C.shelves_z, bays = C.bays;

// ---------------------------------------------------------------- facility state
let lines = [], robots = [], moved = 0, playing = true, speed = 1;
const facility = new THREE.Group(); root.add(facility);
renderer.localClippingEnabled = true;
const MODULE_PITCH = 2 * C.bay_pitch;                     // modules join end to end: bays stay on one pitch
const bboxOf = (k) => { const g = assets.geoms.get(k); if (!g) return null; g.computeBoundingBox(); return g.boundingBox; };
// tiers stack tight: the lower tier's vertical rail top meets the upper tier's lower crossing piece (half length along it)
const RAIL_TOP = bboxOf('rails_vert')?.max.z ?? 1080, CROSS_HALF = bboxOf('xp_rail')?.max.x ?? 84.3;
const TIER_H = RAIL_TOP - (C.rail_z_lower - CROSS_HALF);
const RAIL_MAT = new THREE.MeshStandardMaterial({ color: 0x94a3b8, metalness: 0.7, roughness: 0.42 });
const RACK_MAT = new THREE.MeshStandardMaterial({ color: 0xf59e0b, roughness: 0.42 });
const MARK_MAT = new THREE.MeshBasicMaterial({ color: 0x22d3ee, transparent: true, opacity: 0.22, depthWrite: false });
let markers = [], showMarkers = true;
const linkBays = (nBays, k) => [...new Set(Array.from({ length: Math.min(k, nBays) }, (_, i) => Math.round((i + 0.5) * nBays / Math.min(k, nBays) - 0.5)))];

// non-link bays of a lower tier: cut the vertical rail + rack at the frame top (world: rack z -> y, the line moves x only)
function cutVertical(mod, worldY, ranges) {
  for (const [xa, xb] of ranges) {
    const planes = [new THREE.Plane(new THREE.Vector3(0, -1, 0), worldY), new THREE.Plane(new THREE.Vector3(-1, 0, 0), xa),
                    new THREE.Plane(new THREE.Vector3(1, 0, 0), -xb)];
    mod.group.traverse((o) => {
      if (!o.isMesh) return;
      const k = o.parent.userData.partKey;
      if (k !== 'rails_vert' && k !== 'racks_vert') return;
      if (!o.material.userData.cuts) { o.material = o.material.clone(); o.material.userData.cuts = 0; }
      if (o.material.userData.cuts++) return;               // one region per mesh: ranges are merged by the caller
      o.material.clippingPlanes = planes;
      o.material.clipIntersection = true;
    });
  }
}

// row links: a 2020 rail + rack strip along y at one line end, both rail levels, junction discs where it meets each row
function rowLink(parent, x, tierZ, rows, where) {
  const g = new THREE.Group();
  const len = (rows - 1) * ROW_PITCH + 40, y0 = -50 - 20;
  for (const rz of [C.rail_z_lower, C.rail_z_upper]) {
    const rail = new THREE.Mesh(new THREE.BoxGeometry(20, len, 20), RAIL_MAT);
    rail.position.set(x, y0 + len / 2, tierZ + rz);
    const rack = new THREE.Mesh(new THREE.BoxGeometry(5, len, 6), RACK_MAT);
    rack.position.set(x + 10, y0 + len / 2, tierZ + rz);
    g.add(rail, rack);
  }
  g.traverse((o) => { if (o.isMesh) o.userData.partKey = where + '|Row link marker (mechanism not designed yet)'; });
  parent.add(g);
  return g;
}

function seeded(n) { let s = n * 2654435761 % 4294967296 || 1; return () => (s = (s * 1664525 + 1013904223) % 4294967296) / 4294967296; }

// a module's horizontal rails + in-slot racks overhang its bays (approach tails); inside a line, trim them where the next
// module starts, so the line shows one seamless rail
function trimRails(mod, xa, xb) {
  const planes = [];
  if (xa !== null) planes.push(new THREE.Plane(new THREE.Vector3(1, 0, 0), -xa));
  if (xb !== null) planes.push(new THREE.Plane(new THREE.Vector3(-1, 0, 0), xb));
  if (!planes.length) return;
  mod.group.traverse((o) => {
    if (!o.isMesh) return;
    const k = o.parent.userData.partKey;
    if (k === 'rails_horiz' || k === 'racks_horiz') { o.material = o.material.clone(); o.material.clippingPlanes = planes; }
  });
}

function build(rows, nBays, tiers, nRobots, tierLinks, rowLinks) {
  facility.clear();
  lines = []; robots = []; moved = 0; markers = [];
  const tierBays = linkBays(nBays, tierLinks);
  const nMods = nBays / 2, rnd = seeded(7 + rows * 13 + nBays * 3 + tiers);
  for (let t = 0; t < tiers; t++)
    for (let r = 0; r < rows; r++) {
      const line = { row: r, tier: t, group: new THREE.Group(), mods: [], slots: [], cross: [], robot: null };
      line.group.position.set(0, r * ROW_PITCH, t * TIER_H);
      facility.add(line.group);
      for (let m = 0; m < nMods; m++) {
        const mod = new RackModule(assets, line.group);
        mod.group.position.set(m * MODULE_PITCH, 0, 0);
        line.mods.push(mod);
        // world x of the cuts (lines only move in y / z and the root does not move x)
        trimRails(mod, m > 0 ? m * MODULE_PITCH - C.bay_pitch / 2 : null, m < nMods - 1 ? m * MODULE_PITCH + 1.5 * C.bay_pitch : null);
        if (t < tiers - 1) {                              // a tier above: only link bays keep their vertical rail running on
          const cut = [0, 1].filter((b) => !tierBays.includes(m * 2 + b));
          if (cut.length) {
            const x0 = m * MODULE_PITCH + C.bay_pitch * cut[0] - C.bay_pitch / 2, x1 = m * MODULE_PITCH + C.bay_pitch * cut[cut.length - 1] + C.bay_pitch / 2;
            if (cut.length === 1 || cut[1] - cut[0] === 1) cutVertical(mod, t * TIER_H + FRAME_TOP, [[x0, x1]]);
          }
        }
      }
      if (t < tiers - 1)                                  // highlight each tier link where it enters the tier above
        for (const b of tierBays) {
          const mk = new THREE.Mesh(new THREE.BoxGeometry(110, 90, TIER_H - FRAME_TOP + 260), MARK_MAT);
          mk.position.set(C.bay_pitch * b, -50, FRAME_TOP + (TIER_H - FRAME_TOP + 260) / 2 - 60);
          line.group.add(mk); markers.push(mk);
        }
      for (let b = 0; b < nBays; b++) {
        line.cross.push(90);
        line.slots.push(shelves.map((sz) => {
          if (rnd() > 0.45) return null;
          const l = loadMesh(assets, line.group);
          l.position.set(C.bay_pitch * b, C.fork_reach, sz + LOAD_REST_DZ);
          return l;
        }));
      }
      tag(line.group, `Tier ${t + 1} · row ${r + 1}`);
      lines.push(line);
    }
  const n = Math.min(nRobots, lines.length);
  for (let i = 0; i < n; i++) {                           // one robot per line, spread over rows and tiers
    const line = lines[Math.floor((i + 0.5) * lines.length / n)];
    const inst = new RobotInstance(assets, line.group);
    const start = (i * 5 + 1) % nBays;                    // different start bays, so the robots spread along the lines
    const bot = { id: i + 1, inst, line, pose: { x: C.bay_pitch * start, z: 0, swivel: 0, fork: 0 }, queue: [], carry: null,
                  color: ROBOT_COLORS[i % ROBOT_COLORS.length], task: 'starting', rnd: seeded(100 + i) };
    line.cross[start] = 0;                                // its own bay's crossings point up, the rest along the rail
    line.robot = bot;
    tag(inst.group, `Robot ${i + 1}`);
    robots.push(bot);
  }
  for (const line of lines) line.cross.forEach((d, b) => setCross(line, b, d, true));
  // row links at the line ends (left end first for 2, right end for 1), every tier
  const lastRail = (nMods - 1) * MODULE_PITCH + (bboxOf('rails_horiz')?.max.x ?? 708);
  const ends = rows > 1 ? (rowLinks >= 2 ? [(bboxOf('rails_horiz')?.min.x ?? -180) - 14, lastRail + 14] : rowLinks === 1 ? [lastRail + 14] : []) : [];
  for (let t = 0; t < tiers; t++)
    for (const x of ends) {
      const g = rowLink(facility, x, t * TIER_H, rows, `Tier ${t + 1}`);
      const box = new THREE.Box3(); g.updateMatrixWorld(true);
      g.children.forEach((c) => { c.geometry.computeBoundingBox(); box.union(c.geometry.boundingBox.clone().translate(c.position)); });
      const mk = new THREE.Mesh(new THREE.BoxGeometry(box.max.x - box.min.x + 70, box.max.y - box.min.y + 70, box.max.z - box.min.z + 70), MARK_MAT);
      box.getCenter(mk.position); facility.add(mk); markers.push(mk);
    }
  markers.forEach((m) => { m.visible = showMarkers; m.raycast = () => {}; });
  // height on a small floor: footprint, density and the slots no person can reach without a ladder
  const xMin = (bboxOf('rails_horiz')?.min.x ?? -180) - (ends.length === 2 ? 60 : 0), xMax = lastRail + (ends.length ? 60 : 0);
  const yMin = -360, yMax = (rows - 1) * ROW_PITCH + 190;                 // robot in front of row 1 .. back of the last frames
  const floorM2 = (xMax - xMin) * (yMax - yMin) / 1e6, heightM = ((tiers - 1) * TIER_H + RAIL_TOP) / 1000;
  const loadBase = (bboxOf('ref_load')?.min.z ?? 183.6);                   // the load's underside at robot z = 0
  let high = 0;
  for (let t = 0; t < tiers; t++) for (const sz of shelves) if (t * TIER_H + sz + loadBase > HUMAN_REACH) high += rows * nBays;
  const slots = lines.length * nBays * shelves.length;
  document.getElementById('stH').textContent = heightM.toFixed(1);
  document.getElementById('stFloor').textContent = floorM2.toFixed(1);
  document.getElementById('stDens').textContent = (slots / floorM2).toFixed(1);
  document.getElementById('stHigh').textContent = `${high} / ${slots} (${Math.round(100 * high / Math.max(1, slots))} %)`;
  const plane = new THREE.Mesh(new THREE.PlaneGeometry(xMax - xMin + 600, yMax - yMin + 600),
    new THREE.MeshBasicMaterial({ color: 0xf59e0b, transparent: true, opacity: 0.07, side: THREE.DoubleSide, depthWrite: false }));
  plane.position.set((xMin + xMax) / 2, (yMin + yMax) / 2, HUMAN_REACH);
  plane.userData.partKey = 'everything above it: robots only|Human reach ≈ 2 m (no ladder)';   // named on hover
  const edge = new THREE.LineSegments(new THREE.EdgesGeometry(plane.geometry), new THREE.LineBasicMaterial({ color: 0xf59e0b, transparent: true, opacity: 0.6 }));
  edge.position.copy(plane.position); edge.raycast = () => {};
  facility.add(plane, edge);

  document.getElementById('stTier').textContent = tiers > 1 ? `${tierBays.length}×${(tiers - 1) * rows}` : '0';
  document.getElementById('stRow').textContent = ends.length * tiers;
  if (grid) scene.remove(grid);
  const w = nMods * MODULE_PITCH + 1500, d = rows * ROW_PITCH + 1500;
  grid = new THREE.GridHelper(Math.max(w, d), Math.round(Math.max(w, d) / 100), 0x334155, 0x1e293b);
  grid.position.set((nBays - 1) * C.bay_pitch / 2, 0, -((rows - 1) * ROW_PITCH) / 2 - 100);
  scene.add(grid);
  document.getElementById('stRacks').textContent = lines.length * nBays;
  document.getElementById('stSlots').textContent = lines.length * nBays * shelves.length;
  renderRobotList();
  overview();
}
function setCross(line, bay, deg, locked) { line.mods[Math.floor(bay / 2)].setCrossing(bay % 2, deg, locked); }

const LABEL = new Map(assets.rig.parts.map((p) => [p.key, p.label || p.key]));
function tag(group, where) {                              // hover label: part name + which rack / robot
  group.traverse((o) => { if (o.userData.partKey && !o.userData.partKey.includes('|')) o.userData.partKey = where + '|' + o.userData.partKey; });
}

// ---------------------------------------------------------------- robot tasks: pick a load, place it in a free slot
const SPEED = { x: 140, z: 110, swivel: 90, fork: 160 };  // mm/s, deg/s
function planTask(bot) {
  const R = bot.line, full = [], free = [];
  R.slots.forEach((col, b) => col.forEach((l, s) => (l ? full : free).push([b, s])));
  if (!full.length || !free.length) { bot.queue.push({ wait: 2 }); return; }
  const [pb, ps] = full[Math.floor(bot.rnd() * full.length)];
  const [db, ds] = free[Math.floor(bot.rnd() * free.length)];
  bot.task = `bay ${pb} shelf ${ps + 1} → bay ${db} shelf ${ds + 1}`;
  goTo(bot, pb, shelves[ps]);
  bot.queue.push({ axis: 'fork', to: C.fork_reach }, { axis: 'z', to: shelves[ps] + C.pick_lift, rel: false },
                 { attach: [pb, ps] }, { axis: 'fork', to: 0 });
  goTo(bot, db, shelves[ds] + C.pick_lift, true);
  bot.queue.push({ axis: 'fork', to: C.fork_reach }, { axis: 'z', to: shelves[ds] }, { detach: [db, ds] }, { axis: 'fork', to: 0 },
                 { wait: 0.6 });
}
function goTo(bot, bay, z, fromPlan) {                    // descend, swivel, travel, swivel back, climb (as the controller)
  const curBay = () => bot.queue.reduce((b, a) => a.axis === 'x' ? Math.round(a.to / C.bay_pitch) : b, Math.round(bot.pose.x / C.bay_pitch));
  if (curBay() !== bay) {
    bot.queue.push({ axis: 'z', to: 0 }, { axis: 'swivel', to: 90 }, { axis: 'x', to: C.bay_pitch * bay }, { axis: 'swivel', to: 0 });
  }
  bot.queue.push({ axis: 'z', to: z });
}
function tickRobot(bot, dt) {
  if (!bot.queue.length) planTask(bot);
  const a = bot.queue[0];
  if (a.wait !== undefined) { a.wait -= dt; if (a.wait <= 0) bot.queue.shift(); }
  else if (a.attach) {
    const [b, s] = a.attach; bot.carry = bot.line.slots[b][s]; bot.line.slots[b][s] = null; bot.queue.shift();
  } else if (a.detach) {
    const [b, s] = a.detach; bot.line.slots[b][s] = bot.carry;
    bot.carry.position.set(C.bay_pitch * b, C.fork_reach, shelves[s] + LOAD_REST_DZ);
    bot.carry = null; moved++; bot.queue.shift();
  } else {
    const v = bot.pose[a.axis], step = SPEED[a.axis] * dt, d = a.to - v;
    bot.pose[a.axis] = Math.abs(d) <= step ? a.to : v + Math.sign(d) * step;
    if (bot.pose[a.axis] === a.to) bot.queue.shift();
  }
  const P = bot.pose;
  bot.inst.setPose(P);
  if (bot.carry) bot.carry.position.set(P.x, P.fork, P.z + LOAD_REST_DZ - C.pick_lift);
  // crossings: a bay's turntable turns with the legs while the robot is parked on it; the deadbolt is open only then
  const L = bot.line, near = Math.round(P.x / C.bay_pitch);
  for (const b of [near - 1, near, near + 1]) {           // only the bays next to the robot can change
    if (b < 0 || b >= L.cross.length) continue;
    const parked = Math.abs(P.x - C.bay_pitch * b) < 0.5 && P.z < 0.5;
    if (parked) L.cross[b] = P.swivel;
    setCross(L, b, L.cross[b], !parked);
  }
}

function renderRobotList() {
  const el = document.getElementById('robots');
  el.innerHTML = robots.map((b) => `<div data-i="${b.id - 1}" title="Fly to robot ${b.id}"><i class="dot" style="background:${b.color}"></i>` +
    `<b>R${b.id}</b><span>tier ${b.line.tier + 1} · row ${b.line.row + 1}</span><span class="tk" style="margin-left:auto;color:#94a3b8"></span></div>`).join('');
  el.querySelectorAll('div').forEach((d) => d.addEventListener('click', () => focusRobot(robots[Number(d.dataset.i)])));
}
function focusRobot(bot) {
  const p = new THREE.Vector3(); bot.inst.group.getWorldPosition(p);
  controls.target.copy(p).add(new THREE.Vector3(150, 250, 0));
  camera.position.copy(controls.target).add(new THREE.Vector3(900, 600, 1100));
}
function overview() {
  const rows = Number(rowsSl.value), nBays = Number(racksSl.value), tiers = Number(tiersSl.value);
  const cx = (nBays - 1) * C.bay_pitch / 2, cz = -((rows - 1) * ROW_PITCH) / 2;
  const span = Math.max(nBays * C.bay_pitch, rows * ROW_PITCH, tiers * TIER_H);
  controls.target.set(cx, tiers * TIER_H / 2, cz);
  camera.position.set(cx + span * 0.8, tiers * TIER_H * 0.6 + span * 0.45 + 500, cz + span * 1.0 + 1000);
}

// ---------------------------------------------------------------- UI
const rowsSl = document.getElementById('rowsSl'), racksSl = document.getElementById('racksSl'), robotsSl = document.getElementById('robotsSl');
const tiersSl = document.getElementById('tiersSl');
const tierLinkSl = document.getElementById('tierLinkSl'), rowLinkSl = document.getElementById('rowLinkSl');
if (Q.get('tierlinks')) tierLinkSl.value = Q.get('tierlinks');
if (Q.get('rowlinks')) rowLinkSl.value = Q.get('rowlinks');
if (Q.get('rows')) rowsSl.value = Q.get('rows');
if (Q.get('bays')) racksSl.value = Q.get('bays');
if (Q.get('tiers')) tiersSl.value = Q.get('tiers');
if (Q.get('robots')) robotsSl.value = Q.get('robots');
const SLIDERS = [[rowsSl, 'rowsV'], [racksSl, 'racksV'], [tiersSl, 'tiersV'], [robotsSl, 'robotsV'], [tierLinkSl, 'tierLinkV'], [rowLinkSl, 'rowLinkV']];
const relayout = () => {
  for (const [s, v] of SLIDERS) document.getElementById(v).textContent = s.value;
  if (Number(tierLinkSl.value) >= Number(racksSl.value)) document.getElementById('tierLinkV').textContent = 'all';
  build(Number(rowsSl.value), Number(racksSl.value), Number(tiersSl.value), Number(robotsSl.value), Number(tierLinkSl.value), Number(rowLinkSl.value));
};
document.getElementById('mkBtn').addEventListener('click', (e) => {
  showMarkers = !showMarkers;
  e.currentTarget.classList.toggle('active', showMarkers);
  markers.forEach((m) => { m.visible = showMarkers; });
});
SLIDERS.forEach(([s]) => s.addEventListener('change', relayout));
SLIDERS.forEach(([s]) => s.addEventListener('input', () => {
  document.getElementById(s.id.replace('Sl', 'V')).textContent = s.value; }));
document.getElementById('spdSl').addEventListener('input', (e) => { speed = Number(e.target.value); document.getElementById('spdV').textContent = speed + '×'; });
document.getElementById('playBtn').addEventListener('click', (e) => {
  playing = !playing;
  e.currentTarget.classList.toggle('active', playing);
  e.currentTarget.innerHTML = playing ? '<i class="ph ph-pause"></i> Pause' : '<i class="ph ph-play"></i> Play';
});
document.getElementById('camBtn').addEventListener('click', overview);
new HoverLabel(renderer.domElement, camera, scene, (k) => {
  const [where, part] = k.split('|');
  return part ? { name: LABEL.get(part) || part, path: where } : null;
});
addEventListener('resize', () => { camera.aspect = innerWidth / innerHeight; camera.updateProjectionMatrix(); renderer.setSize(innerWidth, innerHeight); });

relayout();
const clock = new THREE.Clock();
let listT = 0, lastRenderMs = 0, dirty = true;
['click', 'change', 'input', 'resize', 'rl-hover-dirty'].forEach((ev) => window.addEventListener(ev, () => { dirty = true; }, true));
renderer.setAnimationLoop(() => {
  if (document.hidden) { clock.getDelta(); return; }
  const now = performance.now();
  const minInterval = window.__rlInteracting ? 14 : 33;
  if (now - lastRenderMs < minInterval) return;
  const dt = Math.min(0.05, clock.getDelta());
  if (playing) for (const b of robots) tickRobot(b, dt * speed);
  if ((listT += dt) > 0.4) {
    listT = 0;
    document.getElementById('stMoves').textContent = moved;
    document.querySelectorAll('#robots .tk').forEach((el, i) => { el.textContent = robots[i] ? robots[i].task : ''; });
  }
  const ctrlMoved = controls.update();
  if (playing || ctrlMoved || dirty || perf.consumeDirty() || window.__rlInteracting) {
    dirty = false; lastRenderMs = now;
    renderer.render(scene, camera);
  }
});
</script>
</body>
</html>
"""
