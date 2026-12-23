"""Dashboard PCB page: every board made by pcb/make_pcb.py, as a 3D model, board images, checks and files.

What it is: one HTML page (PCB_HTML) served by sim/view_dashboard.py at /pcb/, plus read_boards() behind /api/pcb and
board_file() behind /pcb-files/<board>/<file>. It reads sim/build/pcb/<board>/summary.json and the exports next to it
(run `pixi run pcb-leg` to make them): <board>.glb (3D with parts), top.svg (component side), copper.svg (bottom copper
seen from below), toner_B.Cu.pdf, <board>.kicad_pcb, <board>_gerbers.zip.
The page: a 3D view (orbit, zoom), the component side and the copper side, the board's checks (KiCad DRC, wire links,
air wires), its connectors with their pin order (what each cable must follow), the parts list and the downloads.
How to use: `from view_pcb import PCB_HTML, read_boards, board_file`.
"""
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
PCB_DIR = os.path.join(HERE, "build", "pcb")
ROOT = os.path.dirname(HERE)


def _photos() -> dict:
    """picture URL for a GOES_TO image key: "circuit:KEY" (that Circuit page part's picture) or a Buy list ID."""
    out = {}
    try:
        from view_circuit import CIRCUIT_JSON, _attach_images
        data = _attach_images(json.load(open(CIRCUIT_JSON, encoding="utf-8")))
        out.update({f"circuit:{k}": p.get("img") for k, p in data["parts"].items() if p.get("img")})
    except Exception:
        pass
    try:
        imgs = json.load(open(os.path.join(ROOT, "docs", "buy_list_images.json"), encoding="utf-8"))
        out.update({k: v.get("img") for k, v in imgs.items() if isinstance(v, dict) and v.get("img")})
    except (OSError, ValueError):
        pass
    return out


RETIRED_BOARDS = {"leg_board"}


def read_boards() -> bytes:
    boards = []
    photos = _photos()
    if os.path.isdir(PCB_DIR):
        for name in sorted(os.listdir(PCB_DIR)):
            if name in RETIRED_BOARDS:
                continue
            f = os.path.join(PCB_DIR, name, "summary.json")
            if os.path.isfile(f):
                try:
                    b = json.load(open(f, encoding="utf-8"))
                    for g in b.get("goes_to", {}).values():
                        g["photo"] = photos.get(g.get("img"))
                    boards.append(b)
                except ValueError:
                    pass
    return json.dumps({"boards": boards}).encode()


def board_file(rel: str):
    """safe path of an exported board file under sim/build/pcb/, or None."""
    p = os.path.realpath(os.path.join(PCB_DIR, rel))
    ok = p.startswith(os.path.realpath(PCB_DIR) + os.sep) and os.path.isfile(p) and "/work/" not in p
    return p if ok else None


PCB_HTML = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"/><title>RackLift5 - PCB</title>
<meta name="referrer" content="no-referrer">
<script type="importmap">
{ "imports": { "three": "https://unpkg.com/three@0.160.0/build/three.module.js", "three/addons/": "https://unpkg.com/three@0.160.0/examples/jsm/" } }
</script>
<link rel="stylesheet" href="https://unpkg.com/@phosphor-icons/web@2.1.1/src/regular/style.css"/>
<style>
  :root { --bg:#0b101b; --panel:#131b29; --edge:#24324a; --text:#e2e8f0; --muted:#94a3b8; --dim:#64748b; }
  * { box-sizing: border-box; } body { margin: 0; background: var(--bg); color: var(--text); font: 13px/1.45 -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; }
  header { position: sticky; top: 0; z-index: 5; display: flex; flex-wrap: wrap; gap: 8px 14px; align-items: center; padding: 12px 18px; background: #0f1625; border-bottom: 1px solid var(--edge); }
  header h1 { font-size: 15px; margin: 0; white-space: nowrap; } .sub { color: var(--muted); font-size: 12px; }
  select, .tab { background: #0b1222; border: 1px solid var(--edge); border-radius: 7px; color: var(--text); padding: 6px 10px; font-size: 12.5px; cursor: pointer; }
  .tabs { display: flex; gap: 6px; margin-left: auto; align-items: center; } .tab.on { background: #1e3a5f; border-color: #2f5a8a; }
  .ddwrap { position: relative; }
  .ddmenu { display: none; position: absolute; right: 0; top: calc(100% + 6px); z-index: 20; min-width: 245px;
    background: #0f172a; border: 1px solid #334155; border-radius: 10px; padding: 10px 12px;
    box-shadow: 0 12px 32px rgba(0,0,0,.55); font-size: 12.5px; }
  .ddmenu.open { display: flex; flex-direction: column; gap: 7px; }
  .ddmenu .ddh { font-size: 10.5px; text-transform: uppercase; letter-spacing: .08em; color: var(--dim); margin-top: 2px; }
  .ddmenu label { display: flex; align-items: center; gap: 8px; cursor: pointer; user-select: none; color: var(--text); }
  .ddmenu .dot { width: 9px; height: 9px; border-radius: 50%; flex-shrink: 0; }
  .ddmenu .sep { height: 1px; background: #1e293b; margin: 2px 0; }
  .ddmenu .presets { display: flex; gap: 5px; }
  .ddmenu .presets button { flex: 1; background: #1e293b; border: 1px solid #334155; color: #cbd5e1; border-radius: 6px; padding: 4px 6px; font-size: 11.5px; cursor: pointer; }
  .ddmenu .presets button:hover { background: #26354d; color: #fff; }
  .wrap { display: grid; grid-template-columns: minmax(0, 1fr) 380px; gap: 14px; padding: 14px 18px; }
  .view { position: relative; background: #0d1422; border: 1px solid var(--edge); border-radius: 10px; height: calc(100vh - 110px); min-height: 480px; overflow: hidden; }
  .view canvas { display: block; } .view .pane { position: absolute; inset: 0; display: none; } .view .pane.on { display: block; }
  .view .img { background: #f8fafc; align-items: center; justify-content: center; } .view .img.on { display: flex; }
  .layer-stack { position: relative; width: 96%; height: 96%; transition: transform .15s ease; }
  .layer-stack.mirrored { transform: scaleX(-1); }
  .layer-stack img { position: absolute; inset: 0; width: 100%; height: 100%; object-fit: contain; pointer-events: none; }
  .layer-stack.xray img { mix-blend-mode: multiply; opacity: 0.72; }
  .layer-stack:not(.xray) img { mix-blend-mode: multiply; opacity: 1; }
  .view .hint { position: absolute; left: 10px; bottom: 8px; font-size: 11.5px; color: var(--dim); background: rgba(11,18,34,.8); padding: 2px 7px; border-radius: 5px; }
  .side { display: flex; flex-direction: column; gap: 12px; overflow: auto; height: calc(100vh - 110px); }
  .card { background: var(--panel); border: 1px solid var(--edge); border-radius: 10px; padding: 11px 13px; }
  .card h2 { font-size: 11.5px; letter-spacing: .07em; text-transform: uppercase; color: var(--muted); margin: 0 0 8px; }
  .stats { display: grid; grid-template-columns: 1fr 1fr; gap: 6px 12px; } .stats b { display: block; font-size: 17px; }
  .stats span { color: var(--muted); font-size: 11.5px; } .ok { color: #34d399; } .warn { color: #fbbf24; } .bad { color: #f87171; }
  table { width: 100%; border-collapse: collapse; font-size: 12px; } td { padding: 4px 4px; border-bottom: 1px solid #1d2940; vertical-align: top; }
  td.ref { font: 700 11.5px ui-monospace, Menlo, monospace; color: #7dd3fc; white-space: nowrap; } td.pins { color: #cbd5e1; }
  .dl a { display: flex; align-items: center; gap: 7px; color: #e0f2fe; text-decoration: none; padding: 6px 2px; border-bottom: 1px solid #1d2940; }
  .dl a:hover { color: #7dd3fc; } .dl small { color: var(--dim); margin-left: auto; }
  .note { color: var(--muted); font-size: 12px; } .empty { padding: 40px; color: var(--muted); }
  .view .pane.sch { overflow: auto; background: #0b1120; }
  .schwrap { padding: 10px 14px; } .schsvg { font: 11.5px ui-monospace, Menlo, monospace; }
  .schsvg .box { fill: #111a2e; stroke: #cbd5e1; stroke-width: 1.3; } .schsvg .pin { stroke: #cbd5e1; stroke-width: 1.3; fill: none; }
  .schsvg .t { fill: #fde68a; font-weight: 600; } .schsvg .v { fill: #cbd5e1; font-weight: 400; }
  .schsvg .pn { fill: #64748b; font-size: 9.5px; } .schsvg .nm { fill: #93c5fd; font-size: 10.5px; }
  .schsvg .net { cursor: default; } .schsvg .net.hl rect { stroke-width: 2.5; fill-opacity: 1; filter: brightness(1.6); }
  .netlist { max-width: 900px; margin-top: 8px; } .netlist h3 { font-size: 13px; margin: 6px 0; display: flex; gap: 12px; align-items: center; }
  .netlist h3 a { color: #93c5fd; font-weight: 400; font-size: 12px; text-decoration: none; } .netlist p { color: var(--muted); margin: 0 0 6px; }
  .netlist td { padding: 2px 10px 2px 0; vertical-align: top; color: #cbd5e1; font-size: 12px; } .netlist .net { font-weight: 600; }
  .netlist .net.hl { text-decoration: underline; }
  .tip { display: none; position: absolute; z-index: 4; width: 310px; pointer-events: none; background: rgba(11,18,34,.96);
    border: 1px solid #3b4f72; border-radius: 9px; padding: 9px 11px; font-size: 12px; line-height: 1.45; box-shadow: 0 8px 24px rgba(0,0,0,.5); }
  .tip b { font-size: 13px; color: #fde68a; } .tip .v { color: #cbd5e1; font-weight: 500; }
  .tip .to { margin: 5px 0; color: #e2e8f0; } .tip img { display: block; width: 100%; max-height: 150px; object-fit: contain;
    background: #fff; border-radius: 6px; margin: 6px 0; }
  .tip table { border-collapse: collapse; margin-top: 4px; } .tip td { padding: 1px 8px 1px 0; color: #94a3b8; }
  .tip td:first-child { color: #fbbf24; font-weight: 600; } .tip .fp, .tip .pins { color: #64748b; font-size: 11px; margin-top: 4px; }
  .clash { position: absolute; left: 10px; top: 10px; max-width: 46%; background: rgba(11,18,34,.85); border: 1px solid #14532d;
    color: #86efac; border-radius: 8px; padding: 7px 10px; font-size: 12px; line-height: 1.5; }
  .clash.bad { border-color: #7f1d1d; color: #fca5a5; }
  .toggles { position: absolute; right: 10px; top: 10px; display: flex; flex-direction: column; gap: 5px; background: rgba(11,18,34,.85);
    border: 1px solid var(--edge); border-radius: 8px; padding: 8px 11px; font-size: 12px; z-index: 2; }
  .toggles label { display: flex; gap: 7px; align-items: center; cursor: pointer; white-space: nowrap; }
  ul.issues { margin: 4px 0 0; padding-left: 18px; color: #cbd5e1; font-size: 12px; }
</style></head>
<body>
<header><h1><i class="ph ph-cpu"></i> PCB</h1><select id="board"></select><span class="sub" id="sub"></span>
  <div class="tabs">
    <button class="tab on" data-v="3d"><i class="ph ph-cube"></i> 3D</button>
    <div class="ddwrap">
      <button class="tab" id="tab2d" data-v="2d"><i class="ph ph-stack"></i> 2D Layers <i class="ph ph-caret-down"></i></button>
      <div class="ddmenu" id="layerMenu">
        <div class="ddh">PCB Layout &amp; Silkscreen Layers</div>
        <label><input type="checkbox" data-layer="f_cu" checked/><span class="dot" style="background:#dc2626"></span>Top PCB layout (F.Cu)</label>
        <label><input type="checkbox" data-layer="f_silks" checked/><span class="dot" style="background:#d97706"></span>Top silkscreen (F.SilkS)</label>
        <label><input type="checkbox" data-layer="b_cu"/><span class="dot" style="background:#2563eb"></span>Bottom PCB layout (B.Cu)</label>
        <label><input type="checkbox" data-layer="b_silks"/><span class="dot" style="background:#0891b2"></span>Bottom silkscreen (B.SilkS)</label>
        <div class="sep"></div>
        <label><input type="checkbox" id="chkXray" checked/>Transparent overlay</label>
        <label><input type="checkbox" id="chkMirror"/>Mirror view (from bottom)</label>
        <div class="sep"></div>
        <div class="presets">
          <button type="button" data-preset="top">Top</button>
          <button type="button" data-preset="bottom">Bottom</button>
          <button type="button" data-preset="all">All X-Ray</button>
        </div>
      </div>
    </div>
    <button class="tab" data-v="sch"><i class="ph ph-circuitry"></i> Schematic</button>
  </div></header>
<div id="main"></div>
<script type="module">
import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { mergeGeometries } from 'three/addons/utils/BufferGeometryUtils.js';
const esc = (t) => String(t ?? '').replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const { boards = [] } = await (await fetch('/api/pcb')).json();
const main = document.getElementById('main'), sel = document.getElementById('board');
if (!boards.length) { main.innerHTML = '<div class="empty">No board exported yet: run <code>pixi run pcb-leg</code>.</div>'; throw new Error('no boards'); }
sel.innerHTML = boards.map((b, i) => `<option value="${i}">${esc(b.title)}</option>`).join('');
let renderer, scene, camera, controls, current;

function show(i) {
  const b = boards[i], F = (f) => `/pcb-files/${b.name}/${f}`;
  document.getElementById('sub').textContent = `${b.w} × ${b.h} mm · single-sided · rev ${b.rev}`;
  const d = b.drc, errs = d.errors, unc = d.unconnected, hops = b.hops.length, air = b.airwires.length;
  const conns = b.parts.filter((p) => /^(J|U2|JP)/.test(p.ref));
  const pinList = (p) => Object.entries(p.nets).sort((a, c) => a[0] - c[0]).map(([k, v]) => `${k} ${esc(v)}`).join(' · ');
  const issues = Object.entries(d.violations).sort((a, c) => c[1] - a[1]).map(([k, v]) => `<li>${esc(k.replace(/_/g, ' '))}: ${v}</li>`).join('');
  main.innerHTML = `<div class="wrap"><div class="view">
      <div class="pane on" id="p3d"><span class="hint">drag to turn · scroll to zoom · right-drag to move</span></div>
      <div class="pane img" id="p2d">
        <div class="layer-stack xray" id="layerStack">
          <img data-layer="b_cu" alt="" src="${F('layer_b_cu.svg')}" style="display:none"/>
          <img data-layer="b_silks" alt="" src="${F('layer_b_silks.svg')}" style="display:none"/>
          <img data-layer="f_cu" alt="" src="${F('layer_f_cu.svg')}"/>
          <img data-layer="f_silks" alt="" src="${F('layer_f_silks.svg')}"/>
        </div>
        <span class="hint" id="hint2d">2D Layers: Top PCB (F.Cu) + Top Silkscreen (F.SilkS)</span>
      </div>
      <div class="pane sch" id="psch">${schematic(b)}</div></div>
    <div class="side">
      <div class="card"><h2>Board</h2><div class="stats">
        <div><b>${b.w} × ${b.h}</b><span>mm, 1 copper layer</span></div><div><b>${b.parts.length}</b><span>parts</span></div>
        <div><b class="${hops ? 'warn' : 'ok'}">${hops}</b><span>wire links (W): insulated wire on top</span></div>
        <div><b class="${air ? 'bad' : 'ok'}">${air}</b><span>air wires (A): pad to pad, not routed</span></div>
        <div><b class="${errs ? 'bad' : 'ok'}">${errs}</b><span>KiCad DRC errors</span></div><div><b class="${unc ? 'bad' : 'ok'}">${unc}</b><span>unconnected in DRC</span></div></div>
        <p class="note">Tracks ${b.rules.signal_w} mm (power up to 1.5 mm), ${b.rules.clearance} mm gaps, ${b.rules.pad_d} mm pads: made for home etching.</p>
        ${issues ? `<ul class="issues">${issues}</ul>` : ''}
        ${(b.module_check || []).map((c) => `<p class="note ${c.ok ? 'ok' : 'bad'}"><i class="ph ${c.ok ? 'ph-check-circle' : 'ph-warning'}"></i>
          ${esc(c.a)} ↔ ${esc(c.b)}: ${c.gap > 0 ? c.gap + ' mm apart' : 'OVERLAP ' + (-c.gap) + ' mm'} (need ${b.module_gap} mm)</p>`).join('')}</div>
      <div class="card dl"><h2>Files</h2>
        <a href="${F(b.files.toner)}" target="_blank"><i class="ph ph-printer"></i> Toner-transfer print (bottom copper, 1:1)<small>PDF</small></a>
        <a href="${F(b.files.gerbers)}"><i class="ph ph-file-zip"></i> Gerbers + drill (for a PCB shop)<small>ZIP</small></a>
        <a href="${F(b.files.kicad)}"><i class="ph ph-file-code"></i> KiCad board<small>.kicad_pcb</small></a>
        <a href="${F(b.files.glb)}"><i class="ph ph-cube"></i> 3D model<small>GLB</small></a>
        <p class="note">Print the toner PDF at 100 % (no "fit to page") and check the scale with a ruler: the board is ${b.w} mm wide.</p></div>
      <div class="card"><h2>Connectors: pin order</h2><table>${conns.map((p) => `<tr><td class="ref">${esc(p.ref)}</td><td>${esc(p.value)}<div class="pins">${pinList(p)}</div></td></tr>`).join('')}</table></div>
      <div class="card"><h2>Parts on the board</h2><table>${b.parts.map((p) => `<tr><td class="ref">${esc(p.ref)}</td><td>${esc(p.value)}<div class="pins" style="color:#64748b">${esc(p.footprint)}</div></td></tr>`).join('')}</table></div>
    </div></div>`;
  const menu = document.getElementById('layerMenu'), stack = document.getElementById('layerStack');
  const syncLayers = () => {
    const active = [];
    menu.querySelectorAll('input[data-layer]').forEach((cb) => {
      const k = cb.dataset.layer, img = stack.querySelector(`img[data-layer="${k}"]`);
      if (img) img.style.display = cb.checked ? 'block' : 'none';
      if (cb.checked) active.push(cb.parentElement.textContent.trim());
    });
    const xray = document.getElementById('chkXray').checked;
    const mir = document.getElementById('chkMirror').checked;
    stack.classList.toggle('xray', xray);
    stack.classList.toggle('mirrored', mir);
    const h = document.getElementById('hint2d');
    if (h) h.textContent = (active.length ? active.join(' + ') : 'No layers selected') + (mir ? ' · mirrored' : '') + (xray ? ' · transparent' : '');
  };
  menu.querySelectorAll('input').forEach((cb) => cb.onchange = syncLayers);
  menu.querySelectorAll('[data-preset]').forEach((btn) => btn.onclick = () => {
    const p = btn.dataset.preset;
    const set = (k, v) => { const el = menu.querySelector(`input[data-layer="${k}"]`); if (el) el.checked = v; };
    if (p === 'top')    { set('f_cu', true);  set('f_silks', true);  set('b_cu', false); set('b_silks', false); document.getElementById('chkMirror').checked = false; }
    if (p === 'bottom') { set('f_cu', false); set('f_silks', false); set('b_cu', true);  set('b_silks', true);  document.getElementById('chkMirror').checked = true; }
    if (p === 'all')    { set('f_cu', true);  set('f_silks', true);  set('b_cu', true);  set('b_silks', true);  document.getElementById('chkXray').checked = true; document.getElementById('chkMirror').checked = false; }
    syncLayers();
  });
  syncLayers();
  document.querySelectorAll('.tab').forEach((t) => t.onclick = (e) => {
    const is2d = t.dataset.v === '2d';
    const wasOn = t.classList.contains('on');
    document.querySelectorAll('.tab').forEach((x) => x.classList.toggle('on', x === t));
    document.querySelectorAll('.pane').forEach((p) => p.classList.toggle('on', p.id === 'p' + t.dataset.v));
    if (is2d) { menu.classList.toggle('open', !wasOn || !menu.classList.contains('open')); e.stopPropagation(); }
    else { menu.classList.remove('open'); }
    if (t.dataset.v === '3d') resize();
  });
  document.onclick = (e) => { if (!e.target.closest('.ddwrap')) menu.classList.remove('open'); };
  current = b;
  schematicHover(document.getElementById('psch'));
  load3d(F(b.files.glb));
}

// ---- schematic: drawn from the board's netlist in "net label" style (each pin ends in a flag with its net's name: the
// same name = the same wire). Hover a flag: every pin on that net lights up. Blue Pill pins carry their STM32 names.
const netColor = (n) => n === 'GND' ? '#94a3b8' : /12V/.test(n) ? '#ef4444' : /6V/.test(n) ? '#a855f7' : /5V/.test(n) ? '#f97316'
  : /3V3/.test(n) ? '#ec4899' : /^CAN/.test(n) ? '#eab308' : /^(HA|HB|ISENSE|SENSE|NTC)/.test(n) ? '#2dd4bf' : '#38bdf8';
function schematic(b) {
  const P = Object.fromEntries(b.parts.filter((p) => Object.keys(p.nets || {}).length && !/^[WH]\d/.test(p.ref)).map((p) => [p.ref, p]));
  const names = b.pin_names || {}, CW = 7.0, PIN = 20, STUB = 22;
  const tw = (s) => String(s).length * CW;
  const flag = (x, y, net, side) => {             // side: 'l' = flag left of x, 'r' = right of x
    const w = tw(net) + 14, x0 = side === 'l' ? x - w : x, c = netColor(net);
    return `<g class="net" data-net="${esc(net)}"><rect x="${x0}" y="${y - 8}" width="${w}" height="16" rx="3" fill="${c}22" stroke="${c}"/>
      <text x="${x0 + w / 2}" y="${y + 4}" text-anchor="middle" fill="${c}">${esc(net)}</text></g>`;
  };
  const nc = (x, y) => `<path d="M${x - 4} ${y - 4} l8 8 M${x + 4} ${y - 4} l-8 8" stroke="#475569"/>`;
  const maxFlag = (refs) => Math.max(40, ...refs.flatMap((r) => Object.values(P[r]?.nets || {}).map((n) => tw(n) + 14)));
  // a box symbol, pins down its left side (and its right side for the 2nd ref of the Blue Pill)
  const boxSym = (refs, x, y, title) => {
    const left = refs[0], right = refs[1], n = Math.max(...refs.map((r) => (names[r] || Object.keys(P[r].nets)).length, 1),
      (() => { const ks = refs.flatMap((r) => Object.keys(P[r].nets).map(Number)); return Math.max(...ks); })());
    const inner = right ? 190 : 110, fl = maxFlag(refs), bx = x + fl + STUB, h = n * PIN + 16;
    let s = `<text class="t" x="${bx}" y="${y - 6}">${esc(title)}</text><rect class="box" x="${bx}" y="${y}" width="${inner}" height="${h}" rx="4"/>`;
    const side = (r, isRight) => {
      for (let i = 1; i <= n; i++) {
        const yy = y + 8 + (i - 0.5) * PIN, net = P[r].nets[i], nm = (names[r] || [])[i - 1] || '';
        const x0 = isRight ? bx + inner : bx, x1 = isRight ? x0 + STUB : x0 - STUB;
        s += `<line class="pin" x1="${x0}" y1="${yy}" x2="${x1}" y2="${yy}"/><text class="pn" x="${(x0 + x1) / 2}" y="${yy - 3}" text-anchor="middle">${i}</text>`;
        if (nm) s += `<text class="nm" x="${isRight ? x0 - 5 : x0 + 5}" y="${yy + 4}" text-anchor="${isRight ? 'end' : 'start'}">${esc(nm)}</text>`;
        s += net ? flag(x1, yy, net, isRight ? 'r' : 'l') : nc(x1, yy);
      }
    };
    side(left, false); if (right) side(right, true);
    return { svg: s, w: fl + STUB + inner + (right ? STUB + maxFlag([right]) : 0), h: h + 22 };
  };
  // a 2-pin part drawn sideways: net flag, pin, body (resistor / capacitor / electrolytic / jumper), pin, net flag
  const twoSym = (r, x, y, fl) => {
    const p = P[r], a = p.nets[1] || '', c = p.nets[2] || '', x1 = x + fl, xb = x1 + STUB, yy = y + 14;
    const kind = r[0] === 'R' ? 'r' : r.startsWith('JP') ? 'j' : /uF/.test(p.value) && +p.value.split('u')[0] >= 10 ? 'cp' : 'c';
    let body = '';
    if (kind === 'r') body = `<rect class="box" x="${xb}" y="${yy - 6}" width="40" height="12"/>`;
    else if (kind === 'j') body = `<circle class="box" cx="${xb + 12}" cy="${yy}" r="3"/><circle class="box" cx="${xb + 28}" cy="${yy}" r="3"/><path class="pin" d="M${xb + 10} ${yy - 7} h20"/>`;
    else body = `<path class="pin" d="M${xb + 17} ${yy - 9} v18 M${xb + 23} ${yy - 9} v18"/>${kind === 'cp' ? `<text class="pn" x="${xb + 9}" y="${yy - 6}">+</text>` : ''}`;
    const xe = xb + 40;
    return `<text class="t" x="${xb - 10}" y="${y - 2}">${esc(r)} <tspan class="v">${esc(p.value)}</tspan></text>
      <line class="pin" x1="${x1}" y1="${yy}" x2="${xb + (kind === 'r' ? 0 : 17)}" y2="${yy}"/><line class="pin" x1="${xb + (kind === 'r' ? 40 : 23)}" y1="${yy}" x2="${xe + STUB}" y2="${yy}"/>
      ${body}${a ? flag(x1, yy, a, 'l') : nc(x1, yy)}${c ? flag(xe + STUB, yy, c, 'r') : nc(xe + STUB, yy)}`;
  };
  const cols = [['J8', 'J10', 'J11', 'J6', 'JP1'], ['R1', 'R2', 'C1', 'R3', 'R4', 'C2', 'R6', 'R5', 'C3', 'R7', 'C4', 'C5'],
                ['BP'], ['U2', 'C7', 'C6', 'J1', 'J2'], ['J7', 'J9', 'J5', 'J3', 'J4']];
  const placed = new Set(cols.flat().concat(['U1A', 'U1B']));
  cols[4].push(...Object.keys(P).filter((r) => !placed.has(r)));
  let x = 20, H = 0, out = '';
  for (const col of cols) {
    let y = 34, w = 0;
    const two = col.filter((r) => P[r] && Object.keys(P[r].nets).length === 2 && !/^J/.test(r) || (r.startsWith('JP') && P[r]));
    const fl2 = Math.max(40, ...two.map((r) => Math.max(...Object.values(P[r].nets).map((n) => tw(n) + 14))));
    for (const r of col) {
      if (r === 'BP') {
        if (!P.U1A || !P.U1B) continue;
        const s = boxSym(['U1B', 'U1A'], x, y, 'E08 Blue Pill (U1B | U1A)'); out += s.svg; y += s.h + 26; w = Math.max(w, s.w); continue;
      }
      if (!P[r]) continue;
      if (two.includes(r)) { out += twoSym(r, x, y, fl2); y += 44; w = Math.max(w, 2 * fl2 + 2 * STUB + 40); continue; }
      const s = boxSym([r], x, y, `${r}  ${P[r].value}`); out += s.svg; y += s.h + 26; w = Math.max(w, s.w);
    }
    H = Math.max(H, y); x += w + 60;
  }
  // net list underneath
  const nets = {};
  for (const p of Object.values(P)) for (const [pin, n] of Object.entries(p.nets)) (nets[n] = nets[n] || []).push(`${p.ref}.${pin}`);
  const rows = Object.keys(nets).sort().map((n) => `<tr><td><span class="net" data-net="${esc(n)}" style="color:${netColor(n)}">${esc(n)}</span></td><td>${nets[n].sort().join(', ')}</td></tr>`).join('');
  const csv = 'net,pins\n' + Object.keys(nets).sort().map((n) => `${n},"${nets[n].sort().join(' ')}"`).join('\n');
  return `<div class="schwrap"><svg class="schsvg" width="${x}" height="${H + 10}" viewBox="0 0 ${x} ${H + 10}">${out}</svg>
    <div class="netlist"><h3>Net list <a download="${esc(b.name)}_netlist.csv" href="data:text/csv;charset=utf-8,${encodeURIComponent(csv)}"><i class="ph ph-download-simple"></i> CSV</a></h3>
    <p>Drawn from the board itself (${Object.keys(nets).length} nets): the same flag name is the same wire. Hover a net to see all its pins.</p>
    <table>${rows}</table></div></div>`;
}
function schematicHover(el) {
  if (!el) return;
  el.addEventListener('mouseover', (e) => {
    const g = e.target.closest('.net'); el.querySelectorAll('.net.hl').forEach((x) => x.classList.remove('hl'));
    if (g) el.querySelectorAll(`.net[data-net="${CSS.escape(g.dataset.net)}"]`).forEach((x) => x.classList.add('hl'));
  });
}

function resize() {
  const el = document.getElementById('p3d'); if (!el || !renderer) return;
  const w = el.clientWidth, h = el.clientHeight; renderer.setSize(w, h); camera.aspect = w / h; camera.updateProjectionMatrix(); draw();
}
let drawQueued = false;
function draw() {                                        // draw only when something changed (no 60 fps loop: much lighter)
  if (drawQueued || !renderer) return; drawQueued = true;
  requestAnimationFrame(() => { drawQueued = false; controls.update(); renderer.render(scene, camera); });
}
const M = (mm) => mm / 1000;                             // KiCad's GLB: metres, x = board x, z = board y, y up, top face at 1.6 mm
const TOP = 1.6;
function box(w, h, d, color, x, y, z, opts = {}) {       // mm sizes, (x, z) board position of the centre, y = bottom height
  const m = new THREE.Mesh(new THREE.BoxGeometry(M(w), M(h), M(d)), new THREE.MeshStandardMaterial({ color, roughness: opts.r ?? 0.6, metalness: opts.m ?? 0 }));
  m.position.set(M(x), M(y + h / 2), M(z)); return m;
}
function textSprite(s, px = 40, color = '#e2e8f0') {
  const c = document.createElement('canvas'), g = c.getContext('2d'); g.font = `600 ${px}px -apple-system, sans-serif`;
  c.width = Math.ceil(g.measureText(s).width) + 20; c.height = px + 16; g.font = `600 ${px}px -apple-system, sans-serif`;
  g.fillStyle = 'rgba(11,18,34,.75)'; g.fillRect(0, 0, c.width, c.height); g.fillStyle = color; g.textBaseline = 'middle'; g.fillText(s, 10, c.height / 2);
  const sp = new THREE.Sprite(new THREE.SpriteMaterial({ map: new THREE.CanvasTexture(c), depthTest: false }));
  const hmm = 2.6;                                       // label height on screen ~ 2.6 mm at the board
  sp.scale.set(M(hmm * c.width / c.height), M(hmm), 1); sp.renderOrder = 10; return sp;
}
// the plug-in modules on their female headers (approximate shapes, real outline sizes and seated height)
function buildModules(b) {
  const g = new THREE.Group(), pads = Object.fromEntries(b.parts.map((p) => [p.ref, p.pads || []]));
  const SOCKET = 8.5, SPACER = 2.5, PCB_T = 1.6, base = TOP + SOCKET + SPACER;   // module PCB sits on its male-header spacers
  for (const mod of b.modules || []) {
    const pts = mod.refs.flatMap((r) => pads[r] || []); if (!pts.length) continue;
    const xs = pts.map((p) => p[0]), ys = pts.map((p) => p[1]);
    const x0 = Math.min(...xs), x1 = Math.max(...xs), y0 = Math.min(...ys), y1 = Math.max(...ys), cx = (x0 + x1) / 2, cy = (y0 + y1) / 2;
    const mg = new THREE.Group(); mg.userData.module = mod.label;
    if (mod.kind === 'smd_qfn') {                                                       // flush QFN-28 IC shell (TMC2209-LA)
      const [w, l] = mod.size || [5.0, 5.0];
      mg.add(box(w, 0.9, l, 0x16181c, cx, TOP, cy, { r: 0.55 }));
      mg.add(box(0.55, 0.06, 0.55, 0xe5e7eb, cx - w / 2 + 0.9, TOP + 0.9, cy - l / 2 + 0.9));
      g.add(mg); continue;
    }
    if (mod.kind === 'smd_usbc') {                                                      // flush USB-C receptacle shell
      const [w, l] = mod.size || [8.94, 7.3];
      mg.add(box(w, 3.2, l, 0xcbd5e1, cx, TOP, cy, { m: 0.88, r: 0.25 }));
      mg.add(box(w - 1.2, 1.5, 0.6, 0x1e293b, cx, TOP + 0.85, cy + l / 2 - 0.1));
      g.add(mg); continue;
    }
    for (const r of mod.refs) for (const [px, py] of pads[r] || []) {                  // male pins + black spacer per pin
      mg.add(box(2.5, SPACER, 2.5, 0x111111, px, TOP + SOCKET, py));
      mg.add(box(0.64, SPACER + PCB_T + 2.0, 0.64, 0xd4a017, px, TOP + SOCKET, py, { m: 0.8, r: 0.3 }));
    }
    if (mod.kind === 'bluepill') {
      // laid out from a photo of the board sold here (53.0 x 22.9 mm, 20 pins a row on 15.24 mm rows, pin 1 at the USB
      // end). s = mm from the USB end edge, t = mm across (+ towards the first socket's row, the B12..3V3 side).
      // Parts in order from the USB end: micro-USB, BOOT0/BOOT1 jumpers (on the G G 3.3 R side) + RESET, STM32, 8 MHz
      // crystal, 32.768 kHz crystal, LEDs, then the 4-pin SWD header (3.3 / IO / CLK / G) at the far end.
      const W = 22.9, L = 53.0, away = mod.usb === '+y' ? -1 : 1, usbEdge = cy - away * L / 2;
      const rowA = (pads[mod.refs[0]] || [])[0], side = rowA && rowA[0] < cx ? -1 : 1;
      const at = (sv, tv) => [cx + side * tv, usbEdge + away * sv];
      const put = (w, h, l, color, sv, tv, y, o) => { const [x, z] = at(sv, tv); const m = box(w, h, l, color, x, y, z, o); mg.add(m); return m; };
      mg.add(box(W, PCB_T, L, 0x1d4ed8, cx, base, cy, { r: 0.5 }));
      const top = base + PCB_T;
      put(7.6, 2.8, 5.8, 0xc0c6cc, 1.9, 0, top, { m: 0.9, r: 0.25 });                 // micro-USB, 1 mm over the edge
      put(5.1, 2.5, 7.6, 0x111111, 15.0, -4.2, top);                                     // BOOT header 2 x 3 ...
      put(5.1, 6.0, 5.1, 0xfacc15, 15.6, -4.2, top + 2.5);                               // ... with its 2 jumpers (8.5 mm tall)
      put(4.5, 3.5, 4.5, 0xc0c6cc, 19.5, 2.8, top, { m: 0.8, r: 0.3 });                  // RESET button
      put(1.5, 1.5, 1.5, 0xb8860b, 19.5, 2.8, top + 3.5, { m: 0.8, r: 0.3 });
      put(9.0, 0.3, 9.0, 0x9ca3af, 28.5, 0, top, { m: 0.8, r: 0.3 });                    // STM32F103 (LQFP48): leads ...
      put(7.0, 1.4, 7.0, 0x0b0b0b, 28.5, 0, top);                                        // ... and body
      put(4.6, 3.6, 11.0, 0xc0c6cc, 38.0, -2.5, top, { m: 0.9, r: 0.25 });               // 8 MHz crystal (HC-49S)
      put(3.0, 2.5, 7.0, 0x111111, 45.0, -6.0, top);                                     // 32.768 kHz crystal
      put(1.6, 0.8, 0.8, 0xef4444, 46.0, 5.0, top); put(1.6, 0.8, 0.8, 0x22c55e, 48.5, 5.0, top);   // LEDs
      // SWD header: 4 pins across the board, 1.5 mm from the far end. "straight" = pins up (the cable plugs in from
      // above); "right" = right-angle pins sticking 6 mm out past the end (the cable goes on sideways, over the board)
      const swd = mod.swd || 'straight';
      put(10.2, 2.5, 2.5, 0x111111, L - 1.5, 0, top);
      for (let k = 0; k < 4; k++) {
        const tv = (k - 1.5) * 2.54;
        if (swd === 'right') put(0.64, 0.64, 8.0, 0xd4a017, L + 2.5, tv, top + 1.0, { m: 0.8, r: 0.3 });
        else put(0.64, 6.0, 0.64, 0xd4a017, L - 1.5, tv, top + 2.5, { m: 0.8, r: 0.3 });
      }
      // the ST-Link cable's 4-way Dupont plug (10.2 x 2.6 x 14 mm) while programming: a see-through ghost
      const ghostMat = { r: 0.4 };
      const plug = swd === 'right' ? put(10.2, 2.6, 14.0, 0xf43f5e, L + 0.5 + 7.0, 0, top + 0.0, ghostMat)
                                   : put(10.2, 14.0, 2.6, 0xf43f5e, L - 1.5, 0, top + 2.5, ghostMat);
      const wires = swd === 'right' ? put(8.0, 1.6, 12.0, 0xf43f5e, L + 0.5 + 20.0, 0, top + 0.5, ghostMat)
                                    : put(8.0, 12.0, 1.6, 0xf43f5e, L - 1.5, 0, top + 16.5, ghostMat);
      for (const g of [plug, wires]) { g.material.transparent = true; g.material.opacity = 0.45; g.userData.ghost = 'ST-Link plug (SWD, while programming)'; g.visible = false; }   // off by default
    } else if (mod.kind === 'board' || mod.kind === 'esp32s3' || mod.kind === 'esp32' || mod.kind === 'stepstick') {   // a plain board on its sockets
      const [w, l] = mod.size, [ox, oy] = mod.offset || [0, 0], bxc = cx + ox, byc = cy + oy;
      mg.add(box(w, PCB_T, l, mod.color ? parseInt(mod.color.slice(1), 16) : 0x1f2937, bxc, base, byc, { r: 0.5 }));
      const top = base + PCB_T;
      if (mod.kind === 'esp32s3') {
        // ESP32-S3-DevKitC-1 v1.1: s = mm from the antenna end along the board, t = mm across (+ = towards +x).
        // WROOM-1 module (18 x 25.5: its own PCB, shield can, antenna strip at the end), then RGB LED, LDO, CP2102,
        // BOOT / RST buttons beside the two USB-C ("UART" and "USB") at the far end.
        const dir = mod.usb === '+y' ? 1 : -1, end0 = byc - dir * l / 2;
        const put = (bw, bh, bl, color, s, t, y, o) => mg.add(box(bw, bh, bl, color, bxc + t, y, end0 + dir * s, o));
        put(18, 0.8, 25.5, 0x0f172a, 12.75, 0, top);                                   // module PCB
        put(15.8, 2.4, 17.6, 0xc0c6cc, 15.0, 0, top + 0.8, { m: 0.9, r: 0.25 });          // shield can
        put(14, 0.05, 3, 0xd4a017, 3.2, 0, top + 0.8, { m: 0.8, r: 0.3 });               // antenna trace
        put(1.6, 0.6, 1.6, 0xf1f5f9, 30.5, 7.5, top);                                    // RGB LED (GPIO 38)
        put(3.0, 1.2, 3.5, 0x111111, 36.0, -6.5, top);                                   // 3.3 V LDO
        put(5.0, 0.9, 5.0, 0x111111, 47.0, 4.0, top);                                    // CP2102 USB-UART
        for (const t of [-9.0, 9.0]) {                                                    // BOOT / RST buttons
          put(3.6, 1.4, 3.0, 0xc0c6cc, l - 9.0, t, top, { m: 0.8, r: 0.3 });
          put(1.6, 0.6, 1.2, 0x111111, l - 9.0, t, top + 1.4);
        }
        for (const t of [-4.8, 4.8]) put(8.9, 3.2, 7.3, 0xc0c6cc, l - 3.0, t, top, { m: 0.9, r: 0.25 });   // 2 x USB-C
      } else if (mod.kind === 'esp32') {
        // 30-pin ESP32-WROOM-32 (ESP-32S) DevKit with single centered USB-C port (28.2 x 51.6 mm)
        const dir = mod.usb === '+y' ? 1 : -1, end0 = byc - dir * l / 2;
        const put = (bw, bh, bl, color, s, t, y, o) => mg.add(box(bw, bh, bl, color, bxc + t, y, end0 + dir * s, o));
        put(18, 0.8, 25.5, 0x0f172a, 12.75, 0, top);                                   // WROOM-32 PCB
        put(15.8, 2.4, 17.6, 0xc0c6cc, 15.0, 0, top + 0.8, { m: 0.9, r: 0.25 });          // RF shield can
        put(14, 0.05, 3, 0xd4a017, 3.2, 0, top + 0.8, { m: 0.8, r: 0.3 });               // PCB antenna
        put(6.5, 1.5, 3.5, 0x111111, 33.5, -5.0, top);                                   // AMS1117 3.3 V LDO
        put(5.0, 0.9, 5.0, 0x111111, 39.0, 1.5, top);                                    // CP2102 USB-UART
        for (const t of [-8.0, 8.0]) {                                                    // EN / BOOT buttons
          put(3.6, 1.4, 3.0, 0xc0c6cc, l - 5.5, t, top, { m: 0.8, r: 0.3 });
          put(1.6, 0.6, 1.2, 0x111111, l - 5.5, t, top + 1.4);
        }
        put(9.0, 3.2, 7.5, 0xc0c6cc, l - 2.0, 0, top, { m: 0.9, r: 0.25 });              // single centered USB-C
      } else if (mod.kind === 'stepstick') {
        // BIQU TMC2209 V2.0: the chip is under the board, its stick-on heatsink (9 x 9, 8 fins) on top over the thermal
        // pad, the current-set trim pot at the EN / VM end, sense resistors + caps around it
        const put = (bw, bh, bl, color, dx, dy, y, o) => mg.add(box(bw, bh, bl, color, bxc + dx, y, byc + dy, o));
        put(5.0, 0.9, 5.0, 0x111111, 0, 0, base - 0.9);                                  // TMC2209 (QFN28) underneath
        put(9.0, 1.2, 9.0, 0x2563eb, 0, -1.5, top, { m: 0.7, r: 0.35 });                  // heatsink base ...
        for (let k = 0; k < 8; k++) put(0.6, 6.5, 9.0, 0x2563eb, -3.85 + k * 1.1, -1.5, top + 1.2, { m: 0.7, r: 0.35 });   // ... fins
        put(3.4, 1.6, 3.4, 0xe5e7eb, -3.6, 7.0, top);                                    // trim pot ...
        put(1.6, 0.4, 0.5, 0x9ca3af, -3.6, 7.0, top + 1.6, { m: 0.8, r: 0.3 });           // ... its screw slot
        for (const dx of [2.5, 5.0]) put(1.6, 0.5, 3.2, 0x111111, dx, 7.0, top);          // 2 sense resistors
        for (const dy of [-8.0, 4.0]) put(1.6, 0.9, 0.8, 0xb08850, 5.5, dy, top);         // caps
      }
    } else if (mod.kind === 'can') {                      // CJMCU-230: one row of 6 pins near an edge, body + 2 holes beyond
      const [along, depth] = mod.size || [16, 14], dir = { '+x': [1, 0], '-x': [-1, 0], '+y': [0, 1], '-y': [0, -1] }[mod.body || '+y'];
      const inset = mod.pin_inset ?? 1.3, rowX = (x0 + x1) / 2, rowY = (y0 + y1) / 2;
      const at = (u, v) => dir[0] ? [rowX + dir[0] * (v - inset), rowY + u] : [rowX + u, rowY + dir[1] * (v - inset)];   // u along the pins, v away from the pin edge
      const [bx, by] = at(0, depth / 2), [w, l] = dir[0] ? [depth, along] : [along, depth];
      mg.add(box(w, PCB_T, l, 0x1e40af, bx, base, by, { r: 0.5 }));
      const top = base + PCB_T;
      const [chx, chy] = at(1.0, depth * 0.55); mg.add(box(dir[0] ? 4 : 5, 1.6, dir[0] ? 5 : 4, 0x0b0b0b, chx, top, chy));   // SN65HVD230 (SO-8)
      for (const [u, v] of [[-4.5, 4.0], [4.5, 4.0]]) { const [rx, ry] = at(u, v); mg.add(box(1.25, 0.6, 1.25, 0x222222, rx, top, ry)); }  // R1, R2 ("121")
      for (const [u, v] of mod.holes || []) {                                        // mounting holes
        const [hx, hy] = at(u, v), d = mod.hole_d || 3;
        const ring = new THREE.Mesh(new THREE.CylinderGeometry(M(d / 2 + 1), M(d / 2 + 1), M(0.1), 24), new THREE.MeshStandardMaterial({ color: 0xd4a017, metalness: 0.8, roughness: 0.3 }));
        ring.position.set(M(hx), M(top + 0.05), M(hy)); mg.add(ring);
        const hole = new THREE.Mesh(new THREE.CylinderGeometry(M(d / 2), M(d / 2), M(0.2), 24), new THREE.MeshStandardMaterial({ color: 0x0d1422 }));
        hole.position.set(M(hx), M(top + 0.1), M(hy)); mg.add(hole);
      }
    }
    mg.traverse((o) => { if (o.isMesh && !o.isSprite) { o.userData.module = mod.label; o.userData.sockets = mod.refs; } });
    const lab = textSprite(mod.label, 34, '#93c5fd'); lab.position.set(M(cx), M(base + PCB_T + 6), M(cy)); lab.userData.nameLabel = true; lab.visible = false; mg.add(lab);
    g.add(mg);
  }
  return g;
}
// wire links (W, short, yellow) and air wires (A, pad to pad, orange): insulated wire arched over the parts
function buildWires(b) {
  const g = new THREE.Group();
  const wireUnder = (x1, y1, x2, y2) => {                  // flat insulated wire along the copper face
    const a = new THREE.Vector3(M(x1), M(-0.4), M(y1)), c = new THREE.Vector3(M(x2), M(-0.4), M(y2));
    const curve = new THREE.CatmullRomCurve3([a.clone().setY(M(0.2)), a, a.clone().lerp(c, 0.5).setY(M(-0.7)), c, c.clone().setY(M(0.2))]);
    g.add(new THREE.Mesh(new THREE.TubeGeometry(curve, 32, M(0.45), 8), new THREE.MeshStandardMaterial({ color: 0xfacc15, roughness: 0.5 })));
  };
  const wire = (x1, y1, x2, y2, color, h) => {
    const a = new THREE.Vector3(M(x1), M(TOP), M(y1)), c = new THREE.Vector3(M(x2), M(TOP), M(y2));
    const mid = a.clone().add(c).multiplyScalar(0.5); mid.y = M(TOP + h);
    const curve = new THREE.CatmullRomCurve3([a, a.clone().setY(M(TOP + h * 0.7)), mid, c.clone().setY(M(TOP + h * 0.7)), c]);
    g.add(new THREE.Mesh(new THREE.TubeGeometry(curve, 32, M(0.6), 8), new THREE.MeshStandardMaterial({ color, roughness: 0.5 })));
  };
  // a board whose wire links run on the copper side (HOP_SIDE "bottom"): arch them under the board
  const under = b.hop_side === 'bottom';
  for (const w of b.hops) under ? wireUnder(w.x1, w.y1, w.x2, w.y2) : wire(w.x1, w.y1, w.x2, w.y2, 0xfacc15, 2.5);
  for (const w of b.airwires) wire(w.x1, w.y1, w.x2, w.y2, 0xf97316, 6 + Math.hypot(w.x2 - w.x1, w.y2 - w.y1) * 0.12);
  return g;
}
// mm grid under the board (1 mm minor, 10 mm major) + the board's size
function buildGrid(b) {
  const g = new THREE.Group(), pad = 10, x0 = -pad, x1 = b.w + pad, y0 = -pad, y1 = b.h + pad, minor = [], major = [];
  for (let x = Math.ceil(x0); x <= x1; x++) (x % 10 ? minor : major).push(M(x), 0, M(y0), M(x), 0, M(y1));
  for (let y = Math.ceil(y0); y <= y1; y++) (y % 10 ? minor : major).push(M(x0), 0, M(y), M(x1), 0, M(y));
  const lines = (arr, color, op) => { const geo = new THREE.BufferGeometry(); geo.setAttribute('position', new THREE.Float32BufferAttribute(arr, 3));
    return new THREE.LineSegments(geo, new THREE.LineBasicMaterial({ color, transparent: true, opacity: op })); };
  g.add(lines(minor, 0x334155, 0.35), lines(major, 0x64748b, 0.7));
  const dim = (ax, az, bx, bz, label, lx, lz) => {        // dimension line + label
    g.add(lines([M(ax), 0.0002, M(az), M(bx), 0.0002, M(bz)], 0xfbbf24, 1));
    const s = textSprite(label, 40, '#fbbf24'); s.position.set(M(lx), M(3), M(lz)); g.add(s);
  };
  dim(0, -5, b.w, -5, `${b.w} mm`, b.w / 2, -7);
  dim(-5, 0, -5, b.h, `${b.h} mm`, -9, b.h / 2);
  g.position.y = -0.00005; return g;
}
// KiCad's GLB holds ~10 000 separate primitives (one draw call each): merge every part's pieces by material, so the
// board draws in a few hundred calls and transparent mode (which sorts every piece each frame) stays smooth
function mergeByMaterial(root, partNames) {
  root.updateMatrixWorld(true);
  // one group per part (its named node, so the parts toggle still works) + each other top-level node (the board)
  const groups = [];
  let top = root; while (top.children.length === 1 && !partNames.has(top.children[0].name)) top = top.children[0];
  for (const child of [...top.children]) groups.push(child);
  for (const node of groups) {
    const inv = new THREE.Matrix4().copy(node.matrixWorld).invert(), byMat = new Map(), old = [];
    node.traverse((o) => {
      if (!o.isMesh) return;
      const g = o.geometry.clone();
      g.applyMatrix4(new THREE.Matrix4().multiplyMatrices(inv, o.matrixWorld));
      for (const a of Object.keys(g.attributes)) if (a !== 'position' && a !== 'normal') g.deleteAttribute(a);
      if (!g.attributes.normal) g.computeVertexNormals();
      if (!g.index) g.setIndex([...Array(g.attributes.position.count).keys()]);
      const m = o.material; if (!byMat.has(m)) byMat.set(m, []); byMat.get(m).push(g); old.push(o);
    });
    if (old.length < 2) continue;
    for (const o of old) o.removeFromParent();
    for (const [m, gs] of byMat) {
      const merged = mergeGeometries(gs, false); if (!merged) continue;
      const mesh = new THREE.Mesh(merged, m); node.add(mesh);
    }
  }
}
// hover a part or a plug-in module: a tooltip with what it is, what it goes to (with a photo) and its pins
function hoverTips(el, root, b, layers) {
  const tip = el.querySelector('#tip'), ray = new THREE.Raycaster(), mouse = new THREE.Vector2();
  const parts = Object.fromEntries(b.parts.map((p) => [p.ref, p])), goes = b.goes_to || {};
  const outline = new THREE.BoxHelper(undefined, 0xfacc15); outline.visible = false; scene.add(outline);
  let pending = null, shown = null;
  const findTarget = (o) => {
    for (let n = o; n; n = n.parent) {
      if (n.userData.ghost) return { kind: 'ghost', label: n.userData.ghost, node: n };
      if (n.userData.module && n.isMesh) {
        return { kind: 'module', label: n.userData.module, refs: n.userData.sockets, node: n.parent };
      }
      if (parts[n.name]) return { kind: 'part', ref: n.name, node: n };
    }
    return null;
  };
  const html = (t) => {
    if (t.kind === 'ghost') return `<b>${esc(t.label)}</b><div class="to">The ST-Link's 4-way plug on the Blue Pill's SWD pins (3.3 V, SWDIO, SWCLK, GND), only while flashing the firmware.</div>`;
    const ref = t.kind === 'module' ? t.refs[0] : t.ref, p = parts[ref] || {}, g = goes[ref] || {};
    const title = t.kind === 'module' ? t.label : `${ref} <span class="v">${esc(p.value || '')}</span>`;
    const nets = Object.entries(p.nets || {}).sort((a, c) => (+a[0]) - (+c[0]));
    const pins = t.kind === 'module' && nets.length > 8 ? `<div class="pins">${t.refs.length * 20} pins on ${t.refs.join(' + ')}</div>`
      : nets.length ? `<table>${nets.map(([n, net]) => `<tr><td>${esc(n)}</td><td>${esc(net)}</td></tr>`).join('')}</table>` : '';
    return `<b>${title}</b>${g.to ? `<div class="to">→ ${esc(g.to)}</div>` : ''}${g.photo ? `<img src="${esc(g.photo)}" alt="">` : ''}${pins}
      <div class="fp">${esc(p.footprint || '')}</div>`;
  };
  const pick = () => {
    pending = null; ray.setFromCamera(mouse, camera);
    const targets = []; if (layers.modules.visible) targets.push(layers.modules); targets.push(...layers.parts.filter((o) => o.visible));
    const hit = ray.intersectObjects(targets, true).find((h) => h.object.visible && !h.object.isSprite && !(h.object.userData.ghost && !h.object.parent.visible));
    const t = hit && findTarget(hit.object);
    const key = t ? (t.label || t.ref) : null;
    if (key !== shown) {
      shown = key;
      if (t) { tip.innerHTML = html(t); tip.style.display = 'block'; outline.setFromObject(t.node); outline.visible = true; }
      else { tip.style.display = 'none'; outline.visible = false; }
      draw();
    }
  };
  renderer.domElement.addEventListener('pointermove', (e) => {
    const r = renderer.domElement.getBoundingClientRect();
    mouse.set(((e.clientX - r.left) / r.width) * 2 - 1, -((e.clientY - r.top) / r.height) * 2 + 1);
    const x = e.clientX - el.getBoundingClientRect().left, y = e.clientY - el.getBoundingClientRect().top;
    tip.style.left = Math.min(x + 16, el.clientWidth - 330) + 'px'; tip.style.top = Math.min(y + 16, el.clientHeight - 40) + 'px';
    if (e.buttons) { tip.style.display = 'none'; shown = null; outline.visible = false; return; }   // turning the view
    if (!pending) pending = requestAnimationFrame(pick);
  });
  if (window.__pcb3d) window.__pcb3d.screenOf = (name) => {         // for checks: where a part / module is on screen
    let n = layers.parts.find((o) => o.name === name); if (!n) layers.modules.traverse((o) => { if (!n && o.userData.module === name && o.isMesh) n = o.parent; });
    const v = new THREE.Box3().setFromObject(n).getCenter(new THREE.Vector3()).project(camera), r = renderer.domElement.getBoundingClientRect();
    return [r.left + (v.x + 1) / 2 * r.width, r.top + (1 - v.y) / 2 * r.height];
  };
  renderer.domElement.addEventListener('pointerleave', () => { tip.style.display = 'none'; shown = null; outline.visible = false; draw(); });
}
function load3d(url) {
  const el = document.getElementById('p3d');
  try {
    renderer = new THREE.WebGLRenderer({ antialias: true });
  } catch (e) {                                          // WebGL off (GPU blocked, too many 3D views open): show the images
    el.innerHTML = `<div class="empty"><b>3D view unavailable:</b> this browser has WebGL switched off right now
      (Chrome turns it off after its graphics process crashes or too many 3D views are open).<br><br>
      Close other dashboard tabs and restart the browser; <code>chrome://gpu</code> shows whether WebGL is on.
      The board images and files below still work.</div>`;
    document.querySelector('.tab[data-v="top"]')?.click();
    renderer = null;
    return;
  }
  renderer.setPixelRatio(Math.min(devicePixelRatio, 1.5)); renderer.setClearColor(0x0d1422);
  renderer.outputColorSpace = THREE.SRGBColorSpace; el.prepend(renderer.domElement);
  scene = new THREE.Scene();
  scene.add(new THREE.HemisphereLight(0xffffff, 0x334155, 2.2));
  const sun = new THREE.DirectionalLight(0xffffff, 2.0); sun.position.set(1, 2, 1.5); scene.add(sun);
  camera = new THREE.PerspectiveCamera(35, 1, 0.0005, 50);
  controls = new OrbitControls(camera, renderer.domElement); controls.enableDamping = false;
  controls.addEventListener('change', draw);
  resize(); addEventListener('resize', resize);
  const b = current, layers = { board: null, parts: [], silk: [], modules: buildModules(b), grid: buildGrid(b), wires: buildWires(b) };
  scene.add(layers.modules, layers.grid, layers.wires);
  el.insertAdjacentHTML('beforeend', `<div class="toggles">
    <label><input type="checkbox" data-l="modules" checked> Plug-in modules (Blue Pill, CAN)</label>
    <label><input type="checkbox" data-l="ghost"> ST-Link plug while programming (see-through)</label>
    <label><input type="checkbox" data-l="parts" checked> Parts on the board</label>
    <label><input type="checkbox" data-l="wires" checked> Wire links (yellow) + air wires (orange)</label>
    <label><input type="checkbox" data-l="grid" checked> mm grid + size</label>
    <label><input type="checkbox" data-l="names"> Name labels (else: hover a part)</label>
    <label><input type="checkbox" data-l="silk" checked> Silkscreen text on the board</label>
    <label><input type="checkbox" data-l="xray"> Transparent</label></div>
    <div class="tip" id="tip"></div>`);
  const refs = new Set(b.parts.map((p) => p.ref));
  new GLTFLoader().load(url, (gl) => {
    const root = gl.scene, [ox, oy] = b.origin || [0, 0]; root.position.set(-M(ox), 0, -M(oy)); scene.add(root);   // KiCad's frame -> board corner at 0
    let before = 0, after = 0; root.traverse((o) => { if (o.isMesh) before++; });
    if (!location.search.includes('nomerge')) mergeByMaterial(root, refs);   // ?nomerge: KiCad's pieces as loaded (to compare speed)
    root.traverse((o) => { if (o.isMesh) after++; });
    console.log(`PCB 3D: ${before} meshes merged into ${after}`);
    window.__pcb3d = { render: () => { renderer.render(scene, camera); return renderer.info.render.calls; } };   // for speed checks
    root.traverse((o) => { if (o !== root && refs.has(o.name)) layers.parts.push(o); });
    const box3 = new THREE.Box3().setFromObject(root), c = box3.getCenter(new THREE.Vector3()), s = box3.getSize(new THREE.Vector3()).length();
    controls.target.copy(c); camera.position.copy(c).add(new THREE.Vector3(0.25, 0.75, 0.6).multiplyScalar(s));
    camera.near = s / 500; camera.far = s * 20; camera.updateProjectionMatrix();
    // clash check: every module part (and the programming plug) against the KiCad 3D model of every board part,
    // except the sockets the module plugs into
    root.updateMatrixWorld(true); layers.modules.updateMatrixWorld(true);
    const partBoxes = layers.parts.map((o) => ({ ref: o.name, box: new THREE.Box3().setFromObject(o) })).filter((p) => !p.box.isEmpty());
    const hits = new Map();
    layers.modules.traverse((o) => {
      if (!o.isMesh || o.isSprite || !o.userData.module) return;
      const mb = new THREE.Box3().setFromObject(o).expandByScalar(-M(0.05));
      for (const p of partBoxes) {
        if (o.userData.sockets.includes(p.ref) || !mb.intersectsBox(p.box)) continue;
        const k = `${o.userData.ghost ? o.userData.ghost : o.userData.module} ↔ ${p.ref}`;
        hits.set(k, !!o.userData.ghost);
        for (const m of [].concat(o.material)) { m.emissive = new THREE.Color(0xff0000); m.emissiveIntensity = 0.8; }
      }
    });
    const note = document.createElement('div'); note.className = 'clash';
    note.innerHTML = hits.size
      ? '<b>Touching (red):</b><br>' + [...hits].map(([k, g]) => esc(k) + (g ? ' <i>(only while programming)</i>' : '')).join('<br>')
      : '✓ No module or programming plug touches a part (checked against the KiCad 3D models)';
    if (hits.size) note.classList.add('bad');
    el.appendChild(note);
    // the board's silkscreen (white ink on the board meshes, not on a part): hidden, the hover tooltip tells instead
    for (const top of root.children[0] ? root.children[0].children : []) {
      if (refs.has(top.name)) continue;
      top.traverse((o) => {
        if (!o.isMesh) return; const c = o.material.color;
        if (c && 0.2126 * c.r + 0.7152 * c.g + 0.0722 * c.b > 0.75) layers.silk.push(o);   // shown by default (toggle hides it)
      });
    }
    hoverTips(el, root, b, layers);
    draw();
  });
  el.querySelector('.toggles').addEventListener('change', (e) => {
    const l = e.target.dataset.l, on = e.target.checked;
    if (l === 'modules') layers.modules.visible = on;
    if (l === 'ghost') layers.modules.traverse((o) => { if (o.userData.ghost) o.visible = on; });
    if (l === 'names') layers.modules.traverse((o) => { if (o.userData.nameLabel) o.visible = on; });
    if (l === 'silk') layers.silk.forEach((o) => { o.visible = on; });
    if (l === 'grid') layers.grid.visible = on;
    if (l === 'wires') layers.wires.visible = on;
    if (l === 'parts') layers.parts.forEach((o) => { o.visible = on; });
    if (l === 'xray') scene.traverse((o) => {
      if (!o.isMesh || o.isSprite) return;
      const g = !!o.userData.ghost;
      // no needsUpdate: opacity / transparent / depthWrite apply without recompiling the shaders
      for (const m of [].concat(o.material)) { m.transparent = on || g; m.opacity = on ? 0.3 : g ? 0.45 : 1; m.depthWrite = !on && !g; }
    });
    draw();
  });
}
// the chosen board goes in the URL (?board=p09_board), so a reload (it frees the 3D view's WebGL) opens that board
sel.onchange = () => { const q = new URLSearchParams(location.search); q.set('board', boards[+sel.value].name); location.search = q.toString(); };
const want = new URLSearchParams(location.search).get('board');
const start = Math.max(0, boards.findIndex((b) => b.name === want));
sel.value = String(start);
show(start);
</script></body></html>
"""
