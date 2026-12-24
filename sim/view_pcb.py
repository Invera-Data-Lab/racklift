"""Dashboard PCB page: every board made by pcb/make_pcb.py, as a 3D model, board images, checks and files.

What it is: one HTML page (PCB_HTML) served by sim/view_dashboard.py at /pcb/, plus read_boards() behind /api/pcb and
board_file() behind /pcb-files/<board>/<file>. It reads sim/build/pcb/<board>/summary.json and the exports next to it
(`pixi run pcb-body` / `pcb-leg-hub` / `pcb-p08` / `pcb-p09` make them): <board>.glb (3D with parts), top.svg (component side), copper.svg (bottom copper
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



def _order_parts(rev):
    """LCSC code + MPN per reference from the board's real order list (sim/build/pcb/jlc_order_REV_<rev>/):
    FINAL_LCSC_order_REV_<rev>.csv first (what was bought), then 4_LCSC_parts_REV_<rev>.csv (the board's spec)."""
    import csv
    out = {}
    d = os.path.join(PCB_DIR, f"jlc_order_REV_{rev}")
    for fn in (f"4_LCSC_parts_REV_{rev}.csv", f"FINAL_LCSC_order_REV_{rev}.csv"):   # later file wins
        f = os.path.join(d, fn)
        if not os.path.isfile(f):
            continue
        for r in csv.DictReader(open(f, encoding="utf-8")):
            for ref in r.get("Designators (board)", "").replace(" (+1 spare)", "").split(","):
                ref = ref.strip()
                if ref:
                    out[ref] = (r.get("LCSC Part Number", ""), r.get("Manufacturer Part Number", ""))
    return out


def read_boards() -> bytes:
    boards = []
    photos = _photos()
    if os.path.isdir(PCB_DIR):
        for name in sorted(os.listdir(PCB_DIR)):
            f = os.path.join(PCB_DIR, name, "summary.json")
            if os.path.isfile(f):
                try:
                    b = json.load(open(f, encoding="utf-8"))
                    for g in b.get("goes_to", {}).values():
                        g["photo"] = photos.get(g.get("img"))
                    if os.path.isfile(os.path.join(PCB_DIR, name, "current.json")):
                        b["current"] = "current.json"
                        if isinstance(b.get("files"), dict):
                            b["files"]["current"] = "current.json"
                    if os.path.isfile(os.path.join(PCB_DIR, name, "thermal.json")):
                        b["thermal"] = "thermal.json"
                        if isinstance(b.get("files"), dict):
                            b["files"]["thermal"] = "thermal.json"
                    order = _order_parts(b.get("rev", "")) if b.get("rev") else {}
                    for part in b.get("parts", []):   # part numbers always from the real order list
                        if isinstance(part, dict) and part.get("ref") in order:
                            part["lcsc"], part["mpn"] = order[part["ref"]]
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
  .schwrap { padding: 12px 16px; min-width: max-content; }
  .schsvg { display: block; overflow: visible; font: 11.5px ui-monospace, Menlo, monospace; }
  .schsvg .box { fill: #111a2e; stroke: #cbd5e1; stroke-width: 1.3; } .schsvg .pin { stroke: #cbd5e1; stroke-width: 1.3; fill: none; }
  .schsvg .t { fill: #fde68a; font-weight: 600; } .schsvg .v { fill: #cbd5e1; font-weight: 400; }
  .schsvg .pn { fill: #64748b; font-size: 9.5px; } .schsvg .nm { fill: #93c5fd; font-size: 10.5px; }
  .schsvg .net { cursor: default; } .schsvg .net.hl rect { stroke-width: 2.5; fill-opacity: 1; filter: brightness(1.6); }
  .netlist { max-width: 900px; margin-top: 8px; } .netlist h3 { font-size: 13px; margin: 6px 0; display: flex; gap: 12px; align-items: center; }
  .netlist h3 a { color: #93c5fd; font-weight: 400; font-size: 12px; text-decoration: none; } .netlist p { color: var(--muted); margin: 0 0 6px; }
  .netlist td { padding: 2px 10px 2px 0; vertical-align: top; color: #cbd5e1; font-size: 12px; } .netlist .net { font-weight: 600; }
  .netlist .net.hl { text-decoration: underline; }
  .tip { display: none; position: absolute; z-index: 8; width: 340px; max-height: 75vh; overflow: hidden; pointer-events: none;
    background: rgba(11,18,34,.97); border: 1px solid #3b4f72; border-radius: 10px; padding: 10px 12px; font-size: 12px;
    line-height: 1.42; box-shadow: 0 12px 30px rgba(0,0,0,.6); backdrop-filter: blur(6px); }
  .tip .thdr { display: flex; align-items: center; gap: 7px; flex-wrap: wrap; }
  .tip b { font-size: 13.5px; color: #fde68a; } .tip .v { color: #f1f5f9; font-weight: 600; }
  .tip .subpill { margin-left: auto; font-size: 10.5px; font-weight: 600; padding: 1px 7px; border-radius: 99px; border: 1px solid currentColor; background: rgba(255,255,255,.05); white-space: nowrap; }
  .tip .role { color: #cbd5e1; font-size: 11.5px; margin: 4px 0 5px; }
  .tip .meta { display: flex; flex-wrap: wrap; gap: 5px 10px; font: 11px ui-monospace, Menlo, monospace; color: #93c5fd; background: rgba(30,41,59,.7); padding: 4px 7px; border-radius: 6px; margin: 5px 0; }
  .tip .meta span.dim { color: #94a3b8; }
  .tip .to { margin: 5px 0; color: #e2e8f0; } .tip img { display: block; width: 100%; max-height: 130px; object-fit: contain;
    background: #fff; border-radius: 6px; margin: 6px 0; }
  .tip .pingrid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 2px 10px; margin-top: 5px; max-height: 170px; overflow: hidden; font-size: 11px; }
  .tip .pingrid.onecol { grid-template-columns: 1fr; }
  .tip .pinrow { display: flex; gap: 6px; border-bottom: 1px solid rgba(51,65,85,.45); padding: 1px 0; }
  .tip .pinrow .pn { color: #fbbf24; font: 700 10.5px ui-monospace, Menlo, monospace; min-width: 18px; }
  .tip .pinrow .nt { font: 600 10.5px ui-monospace, Menlo, monospace; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .tip .fp, .tip .pins { color: #64748b; font-size: 10.5px; margin-top: 5px; font-family: ui-monospace, Menlo, monospace; }
  .psearch { width: 100%; background: #0b1222; border: 1px solid var(--edge); border-radius: 6px; color: var(--text); padding: 5px 8px; font-size: 12px; margin-bottom: 7px; }
  tr.prow { cursor: pointer; } tr.prow:hover { background: rgba(56,189,248,.12); } tr.prow.sel { background: rgba(250,204,21,.16); }
  .clash { position: absolute; left: 10px; top: 10px; max-width: 46%; background: rgba(11,18,34,.85); border: 1px solid #14532d;
    color: #86efac; border-radius: 8px; padding: 7px 10px; font-size: 12px; line-height: 1.5; }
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
if (!boards.length) { main.innerHTML = '<div class="empty">No board exported yet: run <code>pixi run pcb-body</code>.</div>'; throw new Error('no boards'); }
sel.innerHTML = boards.map((b, i) => `<option value="${i}">${esc(b.title)}</option>`).join('');
let renderer, scene, camera, controls, current;

function show(i) {
  const b = boards[i], F = (f) => `/pcb-files/${b.name}/${f}`;
  const is2L = (b.layers || 1) >= 2 || b.name.startsWith('body_board');
  document.getElementById('sub').textContent = `${b.w} × ${b.h} mm · ${is2L ? '2-layer SMD' : '1-layer home-etch'} · rev ${b.rev}`;
  const d = b.drc, errs = d.errors, unc = d.unconnected, hops = b.hops.length, air = b.airwires.length;
  const conns = b.parts.filter((p) => /^(J|U2|JP)/.test(p.ref));
  const pinList = (p) => Object.entries(p.nets).sort((a, c) => (+a[0] || 0) - (+c[0] || 0)).map(([k, v]) => `${k} ${esc(v)}`).join(' · ');
  const issues = Object.entries(d.violations).sort((a, c) => c[1] - a[1]).map(([k, v]) => `<li>${esc(k.replace(/_/g, ' '))}: ${v}</li>`).join('');
  main.innerHTML = `<div class="wrap"><div class="view">
      <div class="pane on" id="p3d"><span class="hint">hover any part for pins, net &amp; LCSC · drag to turn · scroll to zoom</span></div>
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
        <div><b>${b.w} × ${b.h}</b><span>mm, ${is2L ? '2 copper layers' : '1 copper layer'}</span></div><div><b>${b.parts.length}</b><span>parts</span></div>
        ${is2L ? '' : `<div><b class="${hops ? 'warn' : 'ok'}">${hops}</b><span>wire links (W): insulated wire on top</span></div>
        <div><b class="${air ? 'bad' : 'ok'}">${air}</b><span>air wires (A): pad to pad, not routed</span></div>`}
        <div><b class="${errs ? 'bad' : 'ok'}">${errs}</b><span>KiCad DRC errors</span></div><div><b class="${unc ? 'bad' : 'ok'}">${unc}</b><span>unconnected in DRC</span></div></div>
        <p class="note">${is2L ? '6/6 mil (0.16 mm min track/gap, 0.6/0.3 mm vias): made for JLCPCB / Seeed 2-layer fab + top SMT stencil.' : `Tracks ${b.rules.signal_w} mm (power up to 1.5 mm), ${b.rules.clearance} mm gaps, ${b.rules.pad_d} mm pads: made for home etching.`}</p>
        ${issues ? `<ul class="issues">${issues}</ul>` : ''}
        ${(b.module_check || []).map((c) => `<p class="note ${c.ok ? 'ok' : 'bad'}"><i class="ph ${c.ok ? 'ph-check-circle' : 'ph-warning'}"></i>
          ${esc(c.a)} ↔ ${esc(c.b)}: ${c.gap > 0 ? c.gap + ' mm apart' : 'OVERLAP ' + (-c.gap) + ' mm'} (need ${b.module_gap} mm)</p>`).join('')}</div>
      <div class="card dl"><h2>Files</h2>
        ${is2L ? '' : `<a href="${F(b.files.toner)}" target="_blank"><i class="ph ph-printer"></i> Toner-transfer print (bottom copper, 1:1)<small>PDF</small></a>`}
        <a href="${F(b.files.gerbers)}"><i class="ph ph-file-zip"></i> Gerbers + drill (for a PCB shop)<small>ZIP</small></a>
        <a href="${F(b.files.kicad)}"><i class="ph ph-file-code"></i> KiCad board<small>.kicad_pcb</small></a>
        <a href="${F(b.files.glb)}"><i class="ph ph-cube"></i> 3D model<small>GLB</small></a>
        ${is2L ? '' : `<p class="note">Print the toner PDF at 100 % (no "fit to page") and check the scale with a ruler: the board is ${b.w} mm wide.</p>`}</div>
      <div class="card"><h2>Connectors: pin order</h2><table>${conns.map((p) => `<tr class="prow" data-ref="${esc(p.ref)}"><td class="ref">${esc(p.ref)}</td><td>${esc(p.value)}<div class="pins">${pinList(p)}</div></td></tr>`).join('')}</table></div>
      <div class="card"><h2>Parts on the board</h2>
        <input class="psearch" id="partSearch" placeholder="Filter ref, value, LCSC or subsystem (e.g. R_BZ, 10k, C3016)…"/>
        <table id="partsTbl">${b.parts.map((p) => `<tr class="prow" data-ref="${esc(p.ref)}" data-q="${esc((p.ref+' '+p.value+' '+(p.lcsc||'')+' '+(p.subsystem||'')+' '+(p.mpn||'')).toLowerCase())}"><td class="ref">${esc(p.ref)}</td><td>${esc(p.value)}${p.lcsc ? ` <span style="color:#38bdf8;font:600 10.5px ui-monospace,monospace">${esc(p.lcsc)}</span>` : ''}<div class="pins" style="color:#64748b">${esc(p.subsystem || p.footprint)}</div></td></tr>`).join('')}</table></div>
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
// same name = the same wire). Hover a flag: every pin on that net lights up.
const netColor = (n) => n === 'GND' ? '#94a3b8' : /12V/.test(n) ? '#ef4444' : /6V/.test(n) ? '#a855f7' : /5V/.test(n) ? '#f97316'
  : /3V3/.test(n) ? '#ec4899' : /^CAN/.test(n) ? '#eab308' : /^(HA|HB|ISENSE|SENSE|NTC)/.test(n) ? '#2dd4bf' : '#38bdf8';
function schematic(b) {
  const P = Object.fromEntries(b.parts.filter((p) => Object.keys(p.nets || {}).length && !/^[WH]\d/.test(p.ref)).map((p) => [p.ref, p]));
  const names = b.pin_names || {}, CW = 7.0, PIN = 20, STUB = 24;
  const tw = (s) => String(s).length * CW;
  const pinSort = (a, z) => {
    const na = /^\d+$/.test(a), nz = /^\d+$/.test(z);
    if (na && nz) return Number(a) - Number(z);
    if (na !== nz) return na ? -1 : 1;
    return String(a).localeCompare(String(z));
  };
  const flag = (x, y, net, side) => {             // side: 'l' = flag left of x, 'r' = right of x
    const w = tw(net) + 14, x0 = side === 'l' ? x - w : x, c = netColor(net);
    return `<g class="net" data-net="${esc(net)}"><rect x="${x0}" y="${y - 8}" width="${w}" height="16" rx="3" fill="${c}22" stroke="${c}"/>
      <text x="${x0 + w / 2}" y="${y + 4}" text-anchor="middle" fill="${c}">${esc(net)}</text></g>`;
  };
  const nc = (x, y) => `<path d="M${x - 4} ${y - 4} l8 8 M${x + 4} ${y - 4} l-8 8" stroke="#475569"/>`;
  const maxFlag = (refs) => Math.max(44, ...refs.flatMap((r) => Object.values(P[r]?.nets || {}).map((n) => tw(n) + 14)));
  const getPins = (r) => {
    const ks = Object.keys(P[r]?.nets || {});
    if (names[r]?.length && ks.every((k) => /^\d+$/.test(k))) {
      const m = Math.max(names[r].length, ...ks.map(Number));
      return Array.from({ length: m }, (_, i) => String(i + 1));
    }
    return ks.sort(pinSort);
  };
  // Box symbol for connectors, ICs, switches, 3+ pin devices
  const boxSym = (refs, x, y, title) => {
    const left = refs[0], right = refs[1];
    const lp = getPins(left), rp = right ? getPins(right) : [];
    const n = Math.max(1, lp.length, rp.length);
    const hasNames = refs.some((r) => (names[r] || []).length > 0);
    const inner = right ? 200 : hasNames ? 132 : 92;
    const flL = maxFlag([left]), flR = right ? maxFlag([right]) : 0;
    const bx = x + flL + STUB, h = n * PIN + 16;
    let s = `<text class="t" x="${bx}" y="${y - 6}">${esc(title)}</text><rect class="box" x="${bx}" y="${y}" width="${inner}" height="${h}" rx="4"/>`;
    const drawSide = (r, pins, isRight) => {
      pins.forEach((pk, idx) => {
        const yy = y + 8 + (idx + 0.5) * PIN, net = P[r].nets[pk];
        const nm = (/^\d+$/.test(pk) && (names[r] || [])[Number(pk) - 1]) || '';
        const x0 = isRight ? bx + inner : bx, x1 = isRight ? x0 + STUB : x0 - STUB;
        s += `<line class="pin" x1="${x0}" y1="${yy}" x2="${x1}" y2="${yy}"/><text class="pn" x="${(x0 + x1) / 2}" y="${yy - 3}" text-anchor="middle">${esc(pk)}</text>`;
        if (nm) s += `<text class="nm" x="${isRight ? x0 - 5 : x0 + 5}" y="${yy + 4}" text-anchor="${isRight ? 'end' : 'start'}">${esc(nm)}</text>`;
        s += net ? flag(x1, yy, net, isRight ? 'r' : 'l') : nc(x1, yy);
      });
    };
    drawSide(left, lp, false);
    if (right) drawSide(right, rp, true);
    return { svg: s, w: flL + STUB + inner + (right ? STUB + flR : 0), h: h + 26 };
  };
  // 2-pin part drawn horizontally: net flag, pin, body (R / C / L / D / JP), pin, net flag
  const twoSym = (r, x, y, fl) => {
    const p = P[r], ks = Object.keys(p.nets || {}).sort(pinSort);
    const a = p.nets[ks[0]] || '', c = p.nets[ks[1]] || '';
    const x1 = x + fl, xb = x1 + STUB, yy = y + 14;
    const isR = /^[RL]/.test(r), isJ = r.startsWith('JP'), isC = /^[C]/.test(r);
    const isPol = isC && /uF/.test(p.value || '') && +String(p.value).split('u')[0] >= 10;
    let body = '';
    if (isR) body = `<rect class="box" x="${xb}" y="${yy - 6}" width="40" height="12"/>`;
    else if (isJ) body = `<circle class="box" cx="${xb + 12}" cy="${yy}" r="3"/><circle class="box" cx="${xb + 28}" cy="${yy}" r="3"/><path class="pin" d="M${xb + 10} ${yy - 7} h20"/>`;
    else if (isC) body = `<path class="pin" d="M${xb + 17} ${yy - 9} v18 M${xb + 23} ${yy - 9} v18"/>${isPol ? `<text class="pn" x="${xb + 9}" y="${yy - 6}">+</text>` : ''}`;
    else body = `<rect class="box" x="${xb}" y="${yy - 6}" width="40" height="12" rx="2"/><text class="pn" x="${xb + 20}" y="${yy + 3}" text-anchor="middle">${esc(ks[0] || '')}·${esc(ks[1] || '')}</text>`;
    const xe = xb + 40;
    return `<text class="t" x="${xb - 10}" y="${y + 1}">${esc(r)} <tspan class="v">${esc(p.value || '')}</tspan></text>
      <line class="pin" x1="${x1}" y1="${yy}" x2="${xb + (isC ? 17 : 0)}" y2="${yy}"/><line class="pin" x1="${xb + (isC ? 23 : 40)}" y1="${yy}" x2="${xe + STUB}" y2="${yy}"/>
      ${body}${a ? flag(x1, yy, a, 'l') : nc(x1, yy)}${c ? flag(xe + STUB, yy, c, 'r') : nc(xe + STUB, yy)}`;
  };
  const isTwoPin = (r) => {
    const p = P[r]; if (!p) return false;
    const ks = Object.keys(p.nets || {});
    return (ks.length === 2 && !/^J/.test(r)) || r.startsWith('JP');
  };
  const estH = (item) => {
    if (isTwoPin(item)) return 46;
    return getPins(item).length * PIN + 64;
  };
  // Group cleanly: connectors first, then ICs / active parts, then 2-pin passives — balanced across columns!
  const allRefs = Object.keys(P).sort();
  const conns = allRefs.filter((r) => /^J/.test(r) && !r.startsWith('JP'));
  const ics = allRefs.filter((r) => !/^J/.test(r) && !isTwoPin(r));
  const passives = allRefs.filter((r) => isTwoPin(r));
  // Pack into balanced columns of ~780 px max height so large boards (body_board) spread horizontally instead of clipping!
  const MAX_COL_H = 780;
  const packGroup = (list) => {
    const outCols = [];
    let cur = [], ch = 0;
    for (const item of list) {
      const eh = estH(item);
      if (cur.length && ch + eh > MAX_COL_H) { outCols.push(cur); cur = []; ch = 0; }
      cur.push(item); ch += eh;
    }
    if (cur.length) outCols.push(cur);
    return outCols;
  };
  const cols = [...packGroup(conns), ...packGroup(ics), ...packGroup(passives)];
  let x = 20, H = 0, out = '';
  for (const col of cols) {
    let y = 34, w = 0;
    const two = col.filter(isTwoPin);
    const fl2 = two.length ? Math.max(44, ...two.map((r) => Math.max(...Object.values(P[r].nets).map((n) => tw(n) + 14)))) : 44;
    for (const r of col) {
      if (!P[r]) continue;
      if (isTwoPin(r)) { out += twoSym(r, x, y, fl2); y += 46; w = Math.max(w, 2 * fl2 + 2 * STUB + 40); continue; }
      const s = boxSym([r], x, y, `${r}  ${P[r].value || ''}`.trim()); out += s.svg; y += s.h + 24; w = Math.max(w, s.w);
    }
    H = Math.max(H, y); x += w + 48;
  }
  const W = Math.max(400, x);
  // net list underneath
  const nets = {};
  for (const p of Object.values(P)) for (const [pin, n] of Object.entries(p.nets)) (nets[n] = nets[n] || []).push(`${p.ref}.${pin}`);
  const rows = Object.keys(nets).sort().map((n) => `<tr><td><span class="net" data-net="${esc(n)}" style="color:${netColor(n)}">${esc(n)}</span></td><td>${nets[n].sort().join(', ')}</td></tr>`).join('');
  const csv = 'net,pins\n' + Object.keys(nets).sort().map((n) => `${n},"${nets[n].sort().join(' ')}"`).join('\n');
  return `<div class="schwrap"><svg class="schsvg" width="${W}" height="${H + 16}" viewBox="0 0 ${W} ${H + 16}">${out}</svg>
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
      if (n.userData.thermalTip) return { kind: 'thermal', info: n.userData.thermalTip, label: 'th:' + n.userData.thermalTip.id, node: n };
      if (parts[n.name]) return { kind: 'part', ref: n.name, node: n };
    }
    return null;
  };
  const html = (t) => {
    if (t.kind === 'thermal') {
      const info = t.info;
      const liveTemp = window.__heat && window.__heat.spotTemp ? window.__heat.spotTemp(info) : '';
      const pill = `<span class="subpill" style="color:${esc(info.subColor || '#38bdf8')}">${esc(info.sub)}</span>`;
      const meta = info.meta ? `<div class="meta">${info.meta.map((m) => `<span>${esc(m)}</span>`).join('')}</div>` : '';
      return `<div class="thdr"><b>${esc(info.title)}</b>${pill}</div>${liveTemp}<div class="role">${esc(info.role)}</div>${meta}<div class="fp">${esc(info.foot || '')}</div>`;
    }
    const ref = t.ref, p = parts[ref] || {}, g = goes[ref] || {};
    const title = `${esc(ref)} <span class="v">${esc(p.value || '')}</span>`;
    const pill = p.subsystem ? `<span class="subpill" style="color:${esc(p.sub_color || '#94a3b8')}">${esc(p.subsystem)}</span>` : '';
    const role = p.role ? `<div class="role">${esc(p.role)}</div>` : '';
    const metaBits = [];
    if (p.lcsc) metaBits.push(`<span>LCSC: <b>${esc(p.lcsc)}</b></span>`);
    if (p.mpn) metaBits.push(`<span class="dim">${esc(p.mpn)}</span>`);
    if (p.x !== undefined && p.y !== undefined) metaBits.push(`<span class="dim">(${p.x}, ${p.y} mm · ${p.rot ?? 0}°)</span>`);
    const meta = metaBits.length ? `<div class="meta">${metaBits.join('')}</div>` : '';
    const ht = window.__heat && window.__heat.on && t.kind === 'part' ? window.__heat.partLine(ref) : '';
    const nets = Object.entries(p.nets || {}).sort((a, c) => (+a[0] || 999) - (+c[0] || 999) || a[0].localeCompare(c[0]));
    const maxShow = 16;
    const shownNets = nets.slice(0, maxShow);
    const pins = shownNets.length ? `<div class="pingrid ${shownNets.length <= 4 ? 'onecol' : ''}">${shownNets.map(([n, net]) =>
          `<div class="pinrow"><span class="pn">${esc(n)}</span><span class="nt" style="color:${netColor(net)}">${esc(net)}</span></div>`).join('')}</div>`
        + (nets.length > maxShow ? `<div class="pins">+${nets.length - maxShow} more pins (see Schematic tab)</div>` : '') : '';
    return `<div class="thdr"><b>${title}</b>${pill}</div>${ht}${role}${meta}${g.to ? `<div class="to">→ ${esc(g.to)}</div>` : ''}${g.photo ? `<img src="${esc(g.photo)}" alt="">` : ''}${pins}
      <div class="fp">${esc(p.footprint || '')}</div>`;
  };
  const placeTip = (x, y) => {
    const tw = 344, th = tip.offsetHeight || 160;
    const lx = Math.max(8, Math.min(x + 16, el.clientWidth - tw));
    const ty = (y + 16 + th > el.clientHeight - 8) ? Math.max(8, y - th - 12) : (y + 16);
    tip.style.left = lx + 'px'; tip.style.top = ty + 'px';
  };
  const pick = () => {
    pending = null; ray.setFromCamera(mouse, camera);
    const targets = [];
    if (window.__heat && window.__heat.hoverTargets) targets.push(...window.__heat.hoverTargets());
    targets.push(...layers.parts.filter((o) => o.visible));
    const hit = ray.intersectObjects(targets, true).find((h) => h.object.visible && !h.object.isSprite);
    const t = hit && findTarget(hit.object);
    const key = t ? (t.label || t.ref) : null;
    if (key !== shown || (t && t.kind === 'thermal')) {
      shown = key;
      if (t) { tip.innerHTML = html(t); tip.style.display = 'block'; outline.setFromObject(t.node); outline.visible = true; placeTip(lastPt[0], lastPt[1]); }
      else { tip.style.display = 'none'; outline.visible = false; }
      draw();
    }
  };
  let lastPt = [20, 20];
  renderer.domElement.addEventListener('pointermove', (e) => {
    const r = renderer.domElement.getBoundingClientRect();
    mouse.set(((e.clientX - r.left) / r.width) * 2 - 1, -((e.clientY - r.top) / r.height) * 2 + 1);
    lastPt = [e.clientX - el.getBoundingClientRect().left, e.clientY - el.getBoundingClientRect().top];
    if (tip.style.display === 'block') placeTip(lastPt[0], lastPt[1]);
    if (e.buttons) { tip.style.display = 'none'; shown = null; outline.visible = false; return; }   // turning the view
    if (!pending) pending = requestAnimationFrame(pick);
  });
  // Click / search in right-hand Parts list to highlight & inspect any component on the 3D board!
  const ps = document.getElementById('partSearch');
  if (ps) ps.oninput = () => {
    const q = ps.value.trim().toLowerCase();
    document.querySelectorAll('#partsTbl tr.prow').forEach((tr) => { tr.style.display = !q || tr.dataset.q.includes(q) ? '' : 'none'; });
  };
  document.querySelectorAll('tr.prow').forEach((tr) => {
    const focusPart = () => {
      const ref = tr.dataset.ref, node = layers.parts.find((o) => o.name === ref);
      document.querySelectorAll('tr.prow.sel').forEach((x) => x.classList.remove('sel'));
      tr.classList.add('sel');
      if (!node) return;
      outline.setFromObject(node); outline.visible = true;
      tip.innerHTML = html({ kind: 'part', ref, node }); tip.style.display = 'block';
      tip.style.left = '12px'; tip.style.top = '54px';
      shown = ref;
      draw();
    };
    tr.onclick = focusPart;
  });
  if (window.__pcb3d) window.__pcb3d.screenOf = (name) => {         // for checks: where a part is on screen
    let n = layers.parts.find((o) => o.name === name);
    const v = new THREE.Box3().setFromObject(n).getCenter(new THREE.Vector3()).project(camera), r = renderer.domElement.getBoundingClientRect();
    return [r.left + (v.x + 1) / 2 * r.width, r.top + (1 - v.y) / 2 * r.height];
  };
  renderer.domElement.addEventListener('pointerleave', () => { tip.style.display = 'none'; shown = null; outline.visible = false; draw(); });
}

// ---- heat map: board temperature per load scenario over time (sim/build/pcb/<board>/thermal.json, pcb/thermal_map.py) ----
// A coloured layer over the board (drawn on top of everything), a scenario list, play / pause, a time slider, the hottest parts
// against their limits, and the temperature under the cursor. While it is on, the view is locked to the board's top (zoom + pan).
function heatMap(el, b, layers, box3) {
  const ui = document.createElement('div'); ui.className = 'heatui';
  const btnIdle = '<i class="ph ph-flame"></i> <span>Heat map</span>';
  const btnLoad = '<i class="ph ph-spinner-gap"></i> <span>Loading…</span>';
  ui.innerHTML = `<button class="hbtn" id="hOn" type="button">${btnIdle}</button><div id="hPanel" style="display:none">
    <div class="hhdr"><i class="ph ph-thermometer-hot"></i><span>Thermal Simulation</span><span class="hpill" id="hTime">steady</span></div>
    <select id="hScen"></select>
    <select id="hCool" title="Cooling" style="margin-top:6px"></select>
    <div class="hrow"><button id="hPlay" type="button" title="Play / pause"><i class="ph ph-play"></i></button><input type="range" id="hT" min="0" max="1000" value="1000"></div>
    <div class="hgrid">
      <label class="hfld"><span>Speed</span><select id="hSpd"><option value="10">×10</option><option value="60" selected>×60</option><option value="300">×300</option></select></label>
      <label class="hfld"><span>Scale</span><select id="hMax"><option value="45">20–45 °C</option><option value="80">20–80 °C</option><option value="120" selected>20–120 °C</option><option value="220">20–220 °C</option></select></label>
    </div>
    <div class="hchecks">
      <label><input type="checkbox" id="hParts"><span>Show parts</span></label>
      <label><input type="checkbox" id="hLock" checked><span><i class="ph ph-lock-simple"></i> Top-view lock</span></label>
      <label><input type="checkbox" id="hHw" checked><span><i class="ph ph-fan"></i> Heatsinks + fan</span></label>
      <label><input type="checkbox" id="hSens"><span><i class="ph ph-thermometer-simple"></i> Future sensor spots</span></label>
    </div>
    <div class="hleg"><span>20 °C</span><div class="hbar"></div><span id="hMaxL">120 °C</span></div>
    <div id="hCur" class="hcur"><i class="ph ph-crosshair"></i><span>Move cursor over the board</span></div>
    <div id="hHot" class="hhot"></div><div id="hNote" class="hnote"></div></div>`;
  el.appendChild(ui);
  const css = document.createElement('style'); css.textContent = `
    .heatui{position:absolute;left:12px;bottom:38px;z-index:6;font:12px/1.4 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;color:#e2e8f0;width:336px;display:flex;flex-direction:column-reverse;align-items:flex-start;pointer-events:none}
    .heatui>*{pointer-events:auto}
    .heatui .hbtn{display:inline-flex;align-items:center;justify-content:center;gap:6px;min-width:112px;background:rgba(15,23,42,.92);color:#fed7aa;border:1px solid #9a3412;border-radius:8px;padding:6px 12px;cursor:pointer;font-size:12.5px;font-weight:600;box-shadow:0 4px 14px rgba(0,0,0,.35);backdrop-filter:blur(6px);transition:all .15s ease}
    .heatui .hbtn i{font-size:15px;color:#fb923c}
    .heatui .hbtn:hover{background:#431407;border-color:#ea580c;color:#fff}
    .heatui .hbtn.active{background:linear-gradient(135deg,#9a3412,#c2410c);border-color:#fb923c;color:#fff}
    .heatui .hbtn.active i{color:#fef08a}
    .heatui #hPanel{width:100%;box-sizing:border-box;margin-bottom:8px;background:rgba(11,18,34,.95);border:1px solid #2b3b57;border-radius:10px;padding:10px 12px;box-shadow:0 12px 30px rgba(0,0,0,.55);backdrop-filter:blur(8px)}
    .heatui .hhdr{display:flex;align-items:center;gap:6px;font-size:11.5px;font-weight:700;letter-spacing:.05em;text-transform:uppercase;color:#cbd5e1;margin-bottom:7px}
    .heatui .hhdr i{font-size:15px;color:#fb923c}
    .heatui .hpill{margin-left:auto;font:600 11px ui-monospace,Menlo,monospace;color:#fde68a;background:rgba(251,146,60,.14);border:1px solid rgba(251,146,60,.35);padding:1px 7px;border-radius:99px;text-transform:none;letter-spacing:0}
    .heatui select{background:#0f172a;color:#e2e8f0;border:1px solid #334155;border-radius:6px;padding:4px 7px;font-size:12px;width:100%;cursor:pointer}
    .heatui select:focus{outline:none;border-color:#fb923c}
    .heatui .hrow{display:flex;gap:8px;align-items:center;margin-top:8px}
    .heatui #hT{flex:1;accent-color:#f97316;cursor:pointer}
    .heatui button#hPlay{display:inline-flex;align-items:center;justify-content:center;background:#1e293b;color:#f8fafc;border:1px solid #334155;border-radius:6px;width:30px;height:26px;cursor:pointer;flex-shrink:0}
    .heatui button#hPlay:hover{background:#334155;border-color:#fb923c}
    .heatui .hgrid{display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-top:8px}
    .heatui .hfld{display:flex;align-items:center;gap:6px;color:#94a3b8;font-size:11.5px}
    .heatui .hfld select{flex:1;padding:3px 6px}
    .heatui .hchecks{display:grid;grid-template-columns:1fr 1fr;gap:5px 10px;align-items:center;margin-top:8px;font-size:11.5px;color:#cbd5e1}
    .heatui .hchecks label{display:inline-flex;align-items:center;gap:5px;cursor:pointer;white-space:nowrap}
    .heatui .hchecks input{accent-color:#f97316}
    .heatui .hleg{display:flex;align-items:center;gap:7px;margin-top:9px;font:600 10.5px ui-monospace,Menlo,monospace;color:#94a3b8}
    .heatui .hbar{flex:1;height:8px;border-radius:99px;border:1px solid rgba(255,255,255,.12)}
    .heatui .hcur{display:flex;align-items:center;gap:6px;margin-top:8px;padding:5px 8px;border-radius:6px;background:rgba(30,41,59,.75);color:#fde68a;font:500 11.5px ui-monospace,Menlo,monospace}
    .heatui .hcur i{font-size:14px;color:#fb923c;flex-shrink:0}
    .heatui .hhot{margin-top:8px;border-top:1px solid #1e293b;padding-top:7px}
    .heatui .hhot-hdr{display:flex;align-items:center;gap:5px;font-size:11.5px;font-weight:600;color:#e2e8f0;margin-bottom:4px}
    .heatui .hhot-hdr i{color:#f59e0b}
    .heatui .hhot-row{display:flex;align-items:center;justify-content:space-between;padding:2px 0;font:11.5px ui-monospace,Menlo,monospace;border-bottom:1px solid rgba(30,41,59,.6)}
    .heatui .hhot-row .ref{color:#7dd3fc;font-weight:600}
    .heatui .hhot-row.bad{color:#f87171;font-weight:600}
    .heatui .hhot-row.warn{color:#fbbf24}
    .heatui .hhot-row .ov{display:inline-flex;align-items:center;gap:3px;background:rgba(248,113,113,.16);border:1px solid rgba(248,113,113,.45);color:#fca5a5;border-radius:4px;padding:0 5px;font-size:10px;margin-left:5px}
    .heatui .hnote{margin-top:7px;color:#64748b;font-size:10.5px;line-height:1.35}
    .tip .heat{display:flex;align-items:center;gap:5px;margin:4px 0;font-weight:600;font-size:11.5px}`;
  document.head.appendChild(css);
  // colour scale (black - purple - red - orange - yellow - white), 256 entries
  const stops = [[0, [10, 10, 40]], [.2, [70, 20, 120]], [.4, [180, 30, 80]], [.6, [240, 90, 20]], [.8, [250, 200, 40]], [1, [255, 255, 230]]];
  const lut = new Uint8Array(256 * 3);
  for (let i = 0; i < 256; i++) { const t = i / 255; let k = 0; while (k < stops.length - 2 && t > stops[k + 1][0]) k++;
    const [t0, a] = stops[k], [t1, c] = stops[k + 1], f = (t - t0) / (t1 - t0);
    for (let j = 0; j < 3; j++) lut[i * 3 + j] = Math.round(a[j] + (c[j] - a[j]) * f); }
  ui.querySelector('.hbar').style.background = `linear-gradient(90deg,${stops.map(([t, c]) => `rgb(${c}) ${t * 100}%`).join(',')})`;
  let tMax = 120, D = null, cool = 'none', hw = null, frames = null, scen = 0, tNow = 1800, playing = false, mesh = null, tex = null, last = 0, saved = null, loading = false;
  const S = { on: false };
  const timesNum = () => D.times.filter((x) => typeof x === 'number');
  const toC = (v) => D.scale[0] + v / 255 * (D.scale[1] - D.scale[0]);
  function idxAt(t) { const T = timesNum(); let i = 0; while (i < T.length - 2 && t > T[i + 1]) i++; return [i, Math.min(1, Math.max(0, (t - T[i]) / (T[i + 1] - T[i])))]; }
  const steady = () => tNow > 1800;
  function cellValue(i) {                       // uint8 at grid cell i, now
    const F = frames[scen][cool]; if (steady()) return F[F.length - 1][i];
    const [k, f] = idxAt(tNow); return F[k][i] * (1 - f) + F[k + 1][i] * f;
  }
  function partT(ref) {
    const a = D.scenarios[scen].cool[cool].part_temps[ref]; if (!a) return null; if (steady()) return a[a.length - 1];
    const [k, f] = idxAt(tNow); return a[k] * (1 - f) + a[k + 1] * f;
  }
  let lastDomMs = 0, lastFrameMs = 0, lastCurMs = 0;
  function paint(forceDom = false) {
    const g = D.grid, px = tex.image.data, F = frames[scen][cool];
    const isSteady = steady();
    let f0, f1, frac = 0;
    if (isSteady) { f0 = f1 = F[F.length - 1]; }
    else { const [k, fr] = idxAt(tNow); f0 = F[k]; f1 = F[k + 1]; frac = fr; }
    const s0 = D.scale[0], sSpan = (D.scale[1] - s0) / 255, invRange = 255 / (tMax - 20);
    const omf = 1 - frac;
    for (let i = 0, n = g.w * g.h; i < n; i++) {
      const raw = frac === 0 ? f0[i] : (f0[i] * omf + f1[i] * frac);
      const tc = s0 + raw * sSpan;
      let v = ((tc - 20) * invRange + 0.5) | 0;
      if (v < 0) v = 0; else if (v > 255) v = 255;
      const o = i << 2, lo = v * 3;
      px[o] = lut[lo]; px[o + 1] = lut[lo + 1]; px[o + 2] = lut[lo + 2]; px[o + 3] = v < 8 ? 120 : 215;
    }
    tex.needsUpdate = true;
    const now = performance.now();
    if (forceDom || now - lastDomMs >= 250) {
      lastDomMs = now;
      const sc = D.scenarios[scen];
      ui.querySelector('#hTime').textContent = isSteady ? 'steady' : (tNow < 120 ? `${tNow.toFixed(0)} s` : `${(tNow / 60).toFixed(1)} min`);
      const rows = Object.keys(D.parts).map((r) => [r, partT(r), D.parts[r].limit]).filter((x) => x[1] !== null)
        .sort((a, c) => c[1] / c[2] - a[1] / a[2]).slice(0, 7);
      const pwrTxt = sc.total_w >= 1 ? `${sc.total_w} W` : sc.total_w >= 0.001 ? `${(sc.total_w * 1000).toFixed(0)} mW` : '< 1 mW';
      ui.querySelector('#hHot').innerHTML = `<div class="hhot-hdr"><i class="ph ph-lightning"></i><span>${pwrTxt} dissipated on board</span></div>` + (rows.length ? rows.map(([r, t, lim]) =>
        `<div class="hhot-row ${t > lim ? 'bad' : t > lim - 15 ? 'warn' : ''}"><span class="ref">${esc(r)}</span><span>${t.toFixed(1)} °C / ${lim} °C${t > lim ? '<span class="ov"><i class="ph ph-warning"></i>over</span>' : ''}</span></div>`).join('') : '<div class="hhot-row"><span class="ref">Board</span><span>~25 °C (room temp)</span></div>');
    }
    draw();
  }
  function tick(ts) {
    if (!playing) return;
    if (document.hidden || !el.classList.contains('on')) { last = ts; setTimeout(() => { if (playing) requestAnimationFrame(tick); }, 250); return; }
    // Cap thermal playback to ~15 FPS (66 ms) — silky smooth for a 30-min ramp, 4-8x less CPU/GPU load!
    if (ts - lastFrameMs < 66) { requestAnimationFrame(tick); return; }
    const dt = last ? Math.min(0.25, (ts - last) / 1000) : 0;
    last = ts; lastFrameMs = ts;
    tNow = Math.min(1800, tNow + dt * +ui.querySelector('#hSpd').value);
    ui.querySelector('#hT').value = String(Math.round(tNow / 1800 * 1000));
    const done = tNow >= 1800;
    paint(done);
    if (done) { playing = false; ui.querySelector('#hPlay').innerHTML = '<i class="ph ph-play"></i>'; return; }
    requestAnimationFrame(tick);
  }
  function lockTop(on) {
    controls.enableRotate = !on;
    if (on) {
      const c = box3.getCenter(new THREE.Vector3()), s = box3.getSize(new THREE.Vector3());
      saved = saved || { p: camera.position.clone(), t: controls.target.clone() };
      controls.target.set(c.x, c.y, c.z); camera.position.set(c.x, c.y + Math.max(s.x, s.z) * 1.9, c.z + 1e-6); camera.up.set(0, 0, -1);
      camera.lookAt(controls.target);
    } else if (saved) { camera.position.copy(saved.p); controls.target.copy(saved.t); camera.up.set(0, 1, 0); saved = null; }
    controls.update(); draw();
  }
  async function load() {
    D = await (await fetch(`/pcb-files/${b.name}/${b.thermal}`)).json();
    const inflate = async (b64) => {
      const raw = Uint8Array.from(atob(b64), (ch) => ch.charCodeAt(0));
      if (D.frame_codec !== 'zlib') return raw;
      return new Uint8Array(await new Response(new Blob([raw]).stream().pipeThrough(new DecompressionStream('deflate'))).arrayBuffer());
    };
    frames = await Promise.all(D.scenarios.map(async (s) => Object.fromEntries(await Promise.all(Object.entries(s.cool).map(
      async ([cid, c]) => [cid, await Promise.all(c.frames.map(inflate))])))));
    const sel = ui.querySelector('#hScen'); sel.innerHTML = D.scenarios.map((s, i) => `<option value="${i}">${esc(s.label)}</option>`).join('');
    const coolSel = ui.querySelector('#hCool');
    coolSel.innerHTML = (D.cooling || []).map((c) => `<option value="${c.id}">${esc(c.label)}</option>`).join('');
    coolSel.style.display = (D.cooling || []).length > 1 ? '' : 'none';
    const hasHw = (D.sinks && D.sinks.length > 0) || !!D.fan;
    const hasSens = D.sensors && D.sensors.length > 0;
    ui.querySelector('#hHw').closest('label').style.display = hasHw ? '' : 'none';
    ui.querySelector('#hSens').closest('label').style.display = hasSens ? '' : 'none';
    // Auto-select 20-45 C scale on chipless / low-power boards so copper warming stands out clearly
    let peakAll = 25;
    for (const s of D.scenarios) for (const c of Object.values(s.cool || {})) for (const arr of Object.values(c.part_temps || {})) for (const v of arr) if (v > peakAll) peakAll = v;
    if (peakAll < 45) { tMax = 45; ui.querySelector('#hMax').value = '45'; ui.querySelector('#hMaxL').textContent = '45 °C'; }
    hw = buildCoolingHw(D);
    const g = D.grid, wmm = g.w * g.cell_mm, hmm = g.h * g.cell_mm;
    tex = new THREE.DataTexture(new Uint8Array(g.w * g.h * 4), g.w, g.h, THREE.RGBAFormat);
    tex.magFilter = THREE.LinearFilter; tex.minFilter = THREE.LinearFilter; tex.flipY = false; tex.colorSpace = THREE.SRGBColorSpace;
    const mat = new THREE.MeshBasicMaterial({ map: tex, transparent: true, depthTest: false, depthWrite: false, side: THREE.DoubleSide });
    mesh = new THREE.Mesh(new THREE.PlaneGeometry(M(wmm), M(hmm)), mat); mesh.renderOrder = 999;
    mesh.rotation.x = Math.PI / 2;                                  // plane in x-z: row 0 (board y = 0) at z = 0
    mesh.position.set(M(wmm / 2), M(1.7), M(hmm / 2)); scene.add(mesh);
    ui.querySelector('#hNote').textContent = D.notes;
    // cursor temperature: ray onto the board's top plane
    const ray = new THREE.Raycaster(), mouse = new THREE.Vector2(), plane = new THREE.Plane(new THREE.Vector3(0, 1, 0), -M(1.7)), hit = new THREE.Vector3();
    renderer.domElement.addEventListener('pointermove', (e) => {
      if (!S.on) return;
      const now = performance.now(); if (now - lastCurMs < 80) return; lastCurMs = now;
      const r = renderer.domElement.getBoundingClientRect();
      mouse.set(((e.clientX - r.left) / r.width) * 2 - 1, -((e.clientY - r.top) / r.height) * 2 + 1); ray.setFromCamera(mouse, camera);
      if (!ray.ray.intersectPlane(plane, hit)) return;
      const x = hit.x * 1000, y = hit.z * 1000, cx = Math.floor(x / g.cell_mm), cy = Math.floor(y / g.cell_mm);
      if (cx < 0 || cy < 0 || cx >= g.w || cy >= g.h) { ui.querySelector('#hCur').innerHTML = '<i class="ph ph-crosshair"></i><span>Off board</span>'; return; }
      ui.querySelector('#hCur').innerHTML = `<i class="ph ph-crosshair"></i><span>(${x.toFixed(1)}, ${y.toFixed(1)} mm) · <b>${toC(cellValue(cy * g.w + cx)).toFixed(0)} °C</b></span>`;
    });
  }

  // heatsinks, detailed 5015 radial blower fan, exhaust air vents, airflow guides & future sensor spots (all hoverable!)
  function buildCoolingHw(D) {
    const g = { sinks: new THREE.Group(), fan: new THREE.Group(), vents: new THREE.Group(), sens: new THREE.Group(), lines: new THREE.Group(), sensLines: new THREE.Group() };
    const alu = new THREE.MeshStandardMaterial({ color: 0x94a3b8, metalness: 0.72, roughness: 0.32 });
    const padM = new THREE.MeshStandardMaterial({ color: 0x60a5fa, roughness: 0.88 });
    const line = (pts, color) => { const l = new THREE.LineLoop(new THREE.BufferGeometry().setFromPoints(pts.map(([x, z]) => new THREE.Vector3(M(x), M(1.8), M(z)))),
      new THREE.LineBasicMaterial({ color, depthTest: false, transparent: true })); l.renderOrder = 1000; return l; };
    const rect = (x0, z0, x1, z1, c) => line([[x0, z0], [x1, z0], [x1, z1], [x0, z1]], c);
    const box = (x0, x1, y0, y1, z0, z1, m) => { const o = new THREE.Mesh(new THREE.BoxGeometry(M(x1 - x0), M(y1 - y0), M(z1 - z0)), m);
      o.position.set(M((x0 + x1) / 2), M((y0 + y1) / 2), M((z0 + z1) / 2)); return o; };

    // 1. Finned aluminium heatsinks (each in its own hoverable sub-group with live temp!)
    for (const sk of D.sinks || []) {
      const sg = new THREE.Group();
      const x0 = sk.x - sk.size / 2, x1 = sk.x + sk.size / 2, z0 = sk.y - sk.size / 2, z1 = sk.y + sk.size / 2;
      sg.add(box(x0, x1, -1, 0, z0, z1, padM), box(x0, x1, -3, -1, z0, z1, alu));
      const nf = Math.round(sk.size / 3);
      for (let k = 0; k < nf; k++) { const zc = z0 + (k + 0.5) * sk.size / nf; sg.add(box(x0, x1, -1 - sk.fin_h, -3, zc - 0.5, zc + 0.5, alu)); }
      sg.userData.thermalTip = {
        id: 'sink_' + sk.label, kind: 'sink', title: `Heatsink · ${sk.label}`, sub: 'Cooling Heatsink', subColor: '#22d3ee',
        role: `Extruded aluminium heatsink bonded under ${sk.label} thermal vias via 1.0 mm electrically insulating silicone pad (fins aligned along +X blower airflow).`,
        meta: [`${sk.size} × ${sk.size} × ${sk.fin_h} mm`, `${nf} fins (+X)`, `(${sk.x}, ${sk.y} mm)`],
        foot: 'Silicone thermal pad 1.0 mm (1.5–3 W/m·K) · bottom copper side', x: sk.x, y: sk.y,
      };
      g.sinks.add(sg);
      g.lines.add(rect(x0, z0, x1, z1, 0x22d3ee));
    }

    // 2. Detailed 5015 Radial Blower Fan (50 x 50 x 15 mm snail scroll, intake grill, squirrel-cage impeller, tangential nozzle, mounting ears & wire pigtail)
    if (D.fan) {
      const f = D.fan, midZ = (f.y0 + f.y1) / 2, cx = (f.x0 + f.x1) / 2 - 1.5, h = f.thick;
      const yTop = -1.0, yBot = -1.0 - h, yMid = (yTop + yBot) / 2;
      const housingM = new THREE.MeshStandardMaterial({ color: 0x1e293b, roughness: 0.55, metalness: 0.15 });
      const darkM = new THREE.MeshStandardMaterial({ color: 0x090d16, roughness: 0.85 });
      const bladeM = new THREE.MeshStandardMaterial({ color: 0x334155, roughness: 0.45, metalness: 0.25 });
      const hubM = new THREE.MeshStandardMaterial({ color: 0x475569, roughness: 0.4, metalness: 0.45 });
      const labelM = new THREE.MeshStandardMaterial({ color: 0x0ea5e9, roughness: 0.5 });

      // Main cylindrical snail volute scroll (Ø48 mm x 15 mm)
      const scroll = new THREE.Mesh(new THREE.CylinderGeometry(M(24), M(24), M(h), 48), housingM);
      scroll.position.set(M(cx), M(yMid), M(midZ)); g.fan.add(scroll);

      // Tangential rectangular exhaust duct extending along +X towards the heatsink cavity (20 mm wide x 15 mm tall)
      const ductZ0 = midZ - 10, ductZ1 = midZ + 10, ductX1 = f.x1 + 4;
      g.fan.add(box(cx, ductX1, yBot, yTop, ductZ0, ductZ1, housingM));
      // Dark recessed exhaust air mouth + 2 horizontal louver vanes inside outlet
      g.fan.add(box(ductX1 - 2.5, ductX1 + 0.15, yBot + 1.6, yTop - 1.6, ductZ0 + 1.6, ductZ1 - 1.6, darkM));
      for (const lz of [midZ - 4.5, midZ + 4.5]) {
        g.fan.add(box(ductX1 - 2.2, ductX1 + 0.1, yBot + 1.5, yTop - 1.5, lz - 0.45, lz + 0.45, housingM));
      }

      // Bottom & top circular intake vent openings (Ø31 mm recessed) + central motor hub + 20 radial impeller blades + 4 guard spokes
      for (const side of [-1, 1]) {
        const yFace = side < 0 ? yBot : yTop;
        const cavity = new THREE.Mesh(new THREE.CylinderGeometry(M(15.5), M(15.5), M(1.6), 36), darkM);
        cavity.position.set(M(cx), M(yFace - side * 0.5), M(midZ)); g.fan.add(cavity);
        const bezel = new THREE.Mesh(new THREE.RingGeometry(M(15.3), M(17.2), 36), hubM);
        bezel.rotation.x = side < 0 ? Math.PI / 2 : -Math.PI / 2;
        bezel.position.set(M(cx), M(yFace + side * 0.08), M(midZ)); g.fan.add(bezel);
      }
      // Impeller hub + 20 squirrel-cage fan blades visible inside the bottom intake mouth
      const hub = new THREE.Mesh(new THREE.CylinderGeometry(M(8.2), M(8.2), M(h - 1.0), 28), hubM);
      hub.position.set(M(cx), M(yMid), M(midZ)); g.fan.add(hub);
      const sticker = new THREE.Mesh(new THREE.CylinderGeometry(M(5.5), M(5.5), M(0.2), 24), labelM);
      sticker.position.set(M(cx), M(yBot - 0.1), M(midZ)); g.fan.add(sticker);
      for (let i = 0; i < 20; i++) {
        const a = (i / 20) * Math.PI * 2;
        const bl = new THREE.Mesh(new THREE.BoxGeometry(M(6.8), M(h - 3.2), M(0.75)), bladeM);
        bl.position.set(M(cx + 11.6 * Math.cos(a)), M(yMid), M(midZ + 11.6 * Math.sin(a)));
        bl.rotation.y = -a + 0.35;
        g.fan.add(bl);
      }
      // 4 protective intake guard struts across the bottom intake opening
      for (let i = 0; i < 4; i++) {
        const a = (i / 4) * Math.PI + Math.PI / 4;
        const strut = new THREE.Mesh(new THREE.BoxGeometry(M(31), M(1.0), M(1.3)), housingM);
        strut.position.set(M(cx), M(yBot - 0.2), M(midZ));
        strut.rotation.y = a; g.fan.add(strut);
      }
      // 2x diagonal M4 mounting ears (standard 5015 corner lugs) + holes
      for (const [ex, ez] of [[f.x0 + 3.5, f.y0 + 3.5], [f.x1 - 3.5, f.y1 - 3.5]]) {
        const ear = new THREE.Mesh(new THREE.CylinderGeometry(M(4.4), M(4.4), M(4.0), 20), housingM);
        ear.position.set(M(ex), M(yTop - 2.0), M(ez)); g.fan.add(ear);
        const hole = new THREE.Mesh(new THREE.CylinderGeometry(M(2.2), M(2.2), M(4.4), 16), darkM);
        hole.position.set(M(ex), M(yTop - 2.0), M(ez)); g.fan.add(hole);
      }
      // Red & black 24 V power wire pigtail exiting top-back corner
      g.fan.add(
        box(f.x0 + 2, f.x0 + 10, yTop - 3.5, yTop - 2.2, f.y1 - 2, f.y1 + 5, new THREE.MeshStandardMaterial({ color: 0xef4444 })),
        box(f.x0 + 4, f.x0 + 12, yTop - 3.5, yTop - 2.2, f.y1 - 2, f.y1 + 5, new THREE.MeshStandardMaterial({ color: 0x111827 }))
      );

      g.fan.userData.thermalTip = {
        id: 'fan_5015', kind: 'fan', title: '5015 Radial Blower Fan (24 V)', sub: 'Active Cooling', subColor: '#38bdf8',
        role: '50 × 50 × 15 mm centrifugal blower drawing cool air through its Ø31 mm intake and forcing high-pressure air along +X across all 4 heatsink fin channels toward the +X exhaust vents.',
        meta: ['50 × 50 × 15 mm', '24 V (on 4S ~0.08 A)', '0.5 A fused after main sw'],
        foot: 'Cuts steady-state peak temps by ~16–19 °C vs passive heatsinks', x: cx, y: midZ,
      };
      g.fanLine = rect(f.x0, f.y0, ductX1, f.y1, 0xe2e8f0); g.lines.add(g.fanLine);

      // 3. Exhaust Air Vents on the opposite (+X) cavity wall + subtle cyan airflow streamlines across the heatsink fins!
      const vx0 = b.w + 0.5, vx1 = b.w + 3.2;
      const frameM = new THREE.MeshStandardMaterial({ color: 0x334155, roughness: 0.65, metalness: 0.25, transparent: true, opacity: 0.85 });
      const slotM = new THREE.MeshStandardMaterial({ color: 0x06b6d4, emissive: 0x0e7490, transparent: true, opacity: 0.65 });
      g.vents.add(box(vx0, vx1, yBot, yTop, 14, 86, frameM));
      // 9 slotted exhaust air louvers along Z = 18..82 mm
      for (let k = 0; k < 9; k++) {
        const sz = 18 + k * 7.8;
        g.vents.add(box(vx0 - 0.2, vx1 + 0.2, yBot + 2.0, yTop - 2.0, sz - 2.0, sz + 2.0, darkM));
        g.vents.add(box(vx0 - 0.25, vx1 + 0.25, yBot + 2.4, yTop - 2.4, sz - 1.5, sz + 1.5, slotM));
      }
      // Subtle translucent cyan airflow arrows from blower nozzle (+X) through fin channels to exhaust vents
      const flowM = new THREE.MeshBasicMaterial({ color: 0x38bdf8, transparent: true, opacity: 0.32, depthWrite: false });
      for (const fz of [24, 37, 53, 68]) {
        const bar = box(ductX1 + 2, b.w - 2, -8.4, -7.6, fz - 0.55, fz + 0.55, flowM);
        g.vents.add(bar);
        for (const ax of [18, 48, 82]) {
          const cone = new THREE.Mesh(new THREE.ConeGeometry(M(2.0), M(4.5), 10), flowM);
          cone.rotation.z = -Math.PI / 2;
          cone.position.set(M(ax), M(-8.0), M(fz));
          g.vents.add(cone);
        }
      }
      g.vents.userData.thermalTip = {
        id: 'exhaust_vents', kind: 'vents', title: 'Cavity Exhaust Air Vents (+X Wall)', sub: 'Airflow Exhaust', subColor: '#06b6d4',
        role: '9 slotted exhaust vents (4 × 11 mm each) on the +X enclosure wall opposite the 5015 blower so hot air exits cleanly instead of recirculating inside the PCB cavity.',
        meta: ['9 × (4 × 11 mm) slots', '~396 mm² open exit area', 'Airflow: -X → +X'],
        foot: 'Matches the +X airflow direction through all 4 finned heatsinks', x: b.w, y: 50,
      };
      g.ventLine = rect(vx0, 14, vx1, 86, 0x06b6d4); g.lines.add(g.ventLine);
    }

    // 4. Future REV P Temperature Sensor Spots (each hoverable with live cell temperature!)
    for (const sn of D.sensors || []) {
      const y = sn.side === 'T' ? 2.4 : sn.side === 'sink' ? -14 : -0.6;
      const c = new THREE.Mesh(new THREE.CylinderGeometry(M(1.9), M(1.9), M(1.4), 18), new THREE.MeshStandardMaterial({ color: 0xf59e0b, emissive: 0x7c2d12 }));
      c.position.set(M(sn.x), M(y), M(sn.y));
      const sideTxt = sn.side === 'T' ? 'Top copper' : sn.side === 'sink' ? '40 mm heatsink' : 'Bottom thermal vias';
      c.userData.thermalTip = {
        id: 'sens_' + sn.label, kind: 'sensor', title: sn.label, sub: 'Future REV P Sensor', subColor: '#f59e0b',
        role: `Recommended NTC / digital temperature sensor placement (${sideTxt}) for direct closed-loop thermal protection in REV P.`,
        meta: [sideTxt, `(${sn.x}, ${sn.y} mm)`],
        foot: 'Orange circle marker shown in both 3D and locked top view', x: sn.x, y: sn.y,
      };
      g.sens.add(c);
      const pts = []; for (let k = 0; k < 16; k++) { const a = k / 16 * Math.PI * 2; pts.push([sn.x + 2.2 * Math.cos(a), sn.y + 2.2 * Math.sin(a)]); }
      g.sensLines.add(line(pts, 0xf59e0b));
    }
    scene.add(g.sinks, g.fan, g.vents, g.sens, g.lines, g.sensLines);
    return g;
  }
  function showHw() {
    if (!hw) return;
    const c = (D.cooling || []).find((x) => x.id === cool) || {}, on = S.on && ui.querySelector('#hHw').checked, sinks = on && cool !== 'none';
    hw.sinks.visible = sinks; hw.lines.visible = sinks;
    hw.fan.visible = on && !!c.fan; hw.vents.visible = on && !!c.fan;
    if (hw.fanLine) hw.fanLine.visible = !!c.fan;
    if (hw.ventLine) hw.ventLine.visible = !!c.fan;
    const sv = S.on && ui.querySelector('#hSens').checked; hw.sens.visible = sv; hw.sensLines.visible = sv;
  }
  S.hoverTargets = () => {
    if (!hw || !S.on) return [];
    const out = [];
    if (hw.sinks.visible) out.push(hw.sinks);
    if (hw.fan.visible) out.push(hw.fan);
    if (hw.vents.visible) out.push(hw.vents);
    if (hw.sens.visible) out.push(hw.sens);
    return out;
  };
  S.spotTemp = (info) => {
    if (!D || !S.on || info.x === undefined || info.y === undefined) return '';
    const g = D.grid, cx = Math.floor(info.x / g.cell_mm), cy = Math.floor(info.y / g.cell_mm);
    if (cx < 0 || cy < 0 || cx >= g.w || cy >= g.h) return '';
    const tc = toC(cellValue(cy * g.w + cx));
    const cls = tc > 105 ? '#f87171' : tc > 80 ? '#fbbf24' : '#86efac';
    return `<div class="heat" style="color:${cls}"><i class="ph ph-thermometer-hot"></i><span>Board temp here: ${tc.toFixed(0)} °C (${esc(D.scenarios[scen].label.split(':')[0])} · ${esc(cool)})</span></div>`;
  };
  S.partLine = (ref) => {
    if (!D) return ''; const t = partT(ref), info = D.parts[ref]; if (t === null || !info) return '';
    const pw = D.scenarios[scen].power[ref], cls = t > info.limit ? '#f87171' : t > info.limit - 15 ? '#fbbf24' : '#86efac';
    return `<div class="heat" style="color:${cls}"><i class="ph ph-thermometer-hot"></i><span>${t.toFixed(0)} °C · limit ${info.limit} °C (${esc(info.limit_src)})${pw ? ` · ${pw} W` : ''}</span></div>`;
  };
  window.__heat = S;
  ui.querySelector('#hOn').onclick = async () => {
    if (loading) return;
    S.on = !S.on; ui.querySelector('#hPanel').style.display = S.on ? '' : 'none';
    if (S.on && window.__current) window.__current.off();                                      // one map at a time
    ui.querySelector('#hOn').classList.toggle('active', S.on);
    if (S.on && !D) { loading = true; ui.querySelector('#hOn').innerHTML = btnLoad; try { await load(); } finally { loading = false; ui.querySelector('#hOn').innerHTML = btnIdle; } }
    if (!D) { S.on = false; ui.querySelector('#hPanel').style.display = 'none'; ui.querySelector('#hOn').classList.remove('active'); return; }
    if (mesh) mesh.visible = S.on; showHw(); lockTop(S.on && ui.querySelector('#hLock').checked);
    layers.parts.forEach((o) => { o.visible = !S.on || ui.querySelector('#hParts').checked; });
    if (S.on) paint(true); else draw();
  };
  ui.querySelector('#hScen').onchange = (e) => { scen = +e.target.value; paint(true); };
  ui.querySelector('#hCool').onchange = (e) => { cool = e.target.value; showHw(); paint(true); };
  ui.querySelector('#hHw').onchange = () => { showHw(); draw(); };
  ui.querySelector('#hSens').onchange = () => { showHw(); draw(); };
  ui.querySelector('#hMax').onchange = (e) => { tMax = +e.target.value; ui.querySelector('#hMaxL').textContent = `${tMax} °C`; paint(true); };
  ui.querySelector('#hT').oninput = (e) => { tNow = +e.target.value >= 1000 ? 1801 : +e.target.value / 1000 * 1800; paint(true); };
  ui.querySelector('#hPlay').onclick = () => {
    playing = !playing; ui.querySelector('#hPlay').innerHTML = playing ? '<i class="ph ph-pause"></i>' : '<i class="ph ph-play"></i>';
    if (playing) { if (tNow >= 1800) tNow = 0; last = 0; requestAnimationFrame(tick); }
  };
  ui.querySelector('#hLock').onchange = (e) => lockTop(S.on && e.target.checked);
  ui.querySelector('#hParts').onchange = (e) => { layers.parts.forEach((o) => { o.visible = e.target.checked; }); draw(); };
}


// ---- current flow: where the current runs in the copper, per load scenario (sim/build/pcb/<board>/current.json, pcb/current_map.py) ----
// A coloured current-density layer (A per mm of copper width, log colours) for the top or bottom copper, moving arrows in the
// direction of the current, and the voltage drops / busiest via of the scenario. The heat map and this one are never on together.
function currentMap(el, b, layers, box3) {
  const ui = document.createElement('div'); ui.className = 'curui';
  const btnIdle = '<i class="ph ph-lightning"></i> <span>Current flow</span>';
  const btnLoad = '<i class="ph ph-spinner-gap"></i> <span>Loading…</span>';
  ui.innerHTML = `<button class="cbtn" id="cOn" type="button">${btnIdle}</button><div id="cPanel" style="display:none">
    <div class="chdr"><i class="ph ph-lightning"></i><span>Copper Current Flow</span><span class="cpill" id="cPill">Top copper</span></div>
    <select id="cScen"></select>
    <div class="cgrid">
      <label class="cfld"><span>Layer</span><select id="cLay"><option value="F">Top copper (F.Cu)</option><option value="B">Bottom copper (B.Cu)</option><option value="both">Both layers (max)</option></select></label>
    </div>
    <div class="cchecks">
      <label><input type="checkbox" id="cArr" checked><span><i class="ph ph-path"></i> Moving arrows</span></label>
      <label><input type="checkbox" id="cLock" checked><span><i class="ph ph-lock-simple"></i> Top-view lock</span></label>
      <label><input type="checkbox" id="cParts"><span><i class="ph ph-cube"></i> Show parts</span></label>
    </div>
    <div class="cleg"><span>0.03</span><div class="cbar"></div><span>30 A/mm</span></div>
    <div id="cCur" class="ccur"><i class="ph ph-crosshair"></i><span>Move cursor over the board</span></div>
    <div id="cInfo" class="cinfo"></div><div id="cNote" class="cnote"></div></div>`;
  el.appendChild(ui);
  if (b.thermal) ui.querySelector('#cOn').style.marginLeft = '120px';
  const css = document.createElement('style'); css.textContent = `
    .curui{position:absolute;left:12px;bottom:38px;z-index:6;font:12px/1.4 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;color:#e2e8f0;width:336px;display:flex;flex-direction:column-reverse;align-items:flex-start;pointer-events:none}
    .curui>*{pointer-events:auto}
    .curui .cbtn{display:inline-flex;align-items:center;justify-content:center;gap:6px;min-width:124px;background:rgba(15,23,42,.92);color:#bae6fd;border:1px solid #0369a1;border-radius:8px;padding:6px 12px;cursor:pointer;font-size:12.5px;font-weight:600;box-shadow:0 4px 14px rgba(0,0,0,.35);backdrop-filter:blur(6px);transition:all .15s ease}
    .curui .cbtn i{font-size:15px;color:#38bdf8}
    .curui .cbtn:hover{background:#0c4a6e;border-color:#0284c7;color:#fff}
    .curui .cbtn.active{background:linear-gradient(135deg,#0369a1,#0284c7);border-color:#38bdf8;color:#fff}
    .curui .cbtn.active i{color:#fef08a}
    .curui #cPanel{width:100%;box-sizing:border-box;margin-bottom:8px;background:rgba(11,18,34,.95);border:1px solid #2b3b57;border-radius:10px;padding:10px 12px;box-shadow:0 12px 30px rgba(0,0,0,.55);backdrop-filter:blur(8px)}
    .curui .chdr{display:flex;align-items:center;gap:6px;font-size:11.5px;font-weight:700;letter-spacing:.05em;text-transform:uppercase;color:#cbd5e1;margin-bottom:7px}
    .curui .chdr i{font-size:15px;color:#38bdf8}
    .curui .cpill{margin-left:auto;font:600 11px ui-monospace,Menlo,monospace;color:#bae6fd;background:rgba(56,189,248,.14);border:1px solid rgba(56,189,248,.35);padding:1px 7px;border-radius:99px;text-transform:none;letter-spacing:0}
    .curui select{background:#0f172a;color:#e2e8f0;border:1px solid #334155;border-radius:6px;padding:4px 7px;font-size:12px;width:100%;cursor:pointer}
    .curui select:focus{outline:none;border-color:#38bdf8}
    .curui .cgrid{margin-top:7px}
    .curui .cfld{display:flex;align-items:center;gap:8px;color:#94a3b8;font-size:11.5px}
    .curui .cfld select{flex:1;padding:3px 6px}
    .curui .cchecks{display:grid;grid-template-columns:1fr 1fr;gap:5px 10px;align-items:center;margin-top:8px;font-size:11.5px;color:#cbd5e1}
    .curui .cchecks label{display:inline-flex;align-items:center;gap:5px;cursor:pointer;white-space:nowrap}
    .curui .cchecks input{accent-color:#38bdf8}
    .curui .cleg{display:flex;align-items:center;gap:7px;margin-top:9px;font:600 10.5px ui-monospace,Menlo,monospace;color:#94a3b8}
    .curui .cbar{flex:1;height:8px;border-radius:99px;border:1px solid rgba(255,255,255,.12)}
    .curui .ccur{display:flex;align-items:center;gap:6px;margin-top:8px;padding:5px 8px;border-radius:6px;background:rgba(30,41,59,.75);color:#bae6fd;font:500 11.5px ui-monospace,Menlo,monospace}
    .curui .ccur i{font-size:14px;color:#38bdf8;flex-shrink:0}
    .curui .cinfo{margin-top:8px;border-top:1px solid #1e293b;padding-top:7px}
    .curui .cinfo-hdr{display:flex;align-items:center;gap:5px;font-size:11.5px;font-weight:600;color:#e2e8f0;margin-bottom:5px}
    .curui .cinfo-hdr i{color:#38bdf8;font-size:14px}
    .curui .cvia{margin-left:auto;font:600 11px ui-monospace,Menlo,monospace;color:#86efac;background:rgba(34,197,94,.12);border:1px solid rgba(34,197,94,.3);padding:1px 7px;border-radius:99px}
    .curui .cvia.warn{color:#fde68a;background:rgba(245,158,11,.15);border-color:rgba(245,158,11,.4)}
    .curui .cinfo-sub{display:flex;align-items:center;gap:5px;font-size:11px;font-weight:600;color:#94a3b8;margin-bottom:4px}
    .curui .cinfo-sub i{color:#60a5fa;font-size:13px}
    .curui .cinfo-grid{display:grid;grid-template-columns:1fr 1fr;gap:3px 10px}
    .curui .cinfo-row{display:flex;align-items:center;justify-content:space-between;padding:2px 0;font:11.5px ui-monospace,Menlo,monospace;border-bottom:1px solid rgba(30,41,59,.6)}
    .curui .cinfo-row .net{color:#7dd3fc;font-weight:600}
    .curui .cinfo-row.warn{color:#fbbf24;font-weight:600}
    .curui .cnote{margin-top:7px;color:#64748b;font-size:10.5px;line-height:1.35}`;
  document.head.appendChild(css);
  const stops = [[0, [8, 16, 40]], [.25, [20, 60, 160]], [.5, [20, 170, 200]], [.75, [120, 230, 90]], [1, [255, 250, 120]]];
  const lut = new Uint8Array(256 * 3);
  for (let i = 0; i < 256; i++) { const t = i / 255; let k = 0; while (k < stops.length - 2 && t > stops[k + 1][0]) k++;
    const [t0, a] = stops[k], [t1, c] = stops[k + 1], f = (t - t0) / (t1 - t0);
    for (let j = 0; j < 3; j++) lut[i * 3 + j] = Math.round(a[j] + (c[j] - a[j]) * f); }
  ui.querySelector('.cbar').style.background = `linear-gradient(90deg,${stops.map(([t, c]) => `rgb(${c}) ${t * 100}%`).join(',')})`;
  let D = null, maps = null, scen = 0, lay = 'F', mesh = null, tex = null, arrows = null, anim = false, phase = 0, lastT = 0, lastFrameMs = 0, lastCurMs = 0, on = false, saved = null, loading = false;
  const arrowMat = new THREE.LineBasicMaterial({ vertexColors: true, depthTest: false, transparent: true });
  const layName = { F: 'Top copper', B: 'Bottom copper', both: 'Both layers' };
  const toA = (v) => v ? D.scale_a_per_mm[0] * Math.exp((v - 1) / 254 * Math.log(D.scale_a_per_mm[1] / D.scale_a_per_mm[0])) : 0;
  const val = (i) => lay === 'both' ? Math.max(maps[scen].F[i], maps[scen].B[i]) : maps[scen][lay][i];
  function arrowList() { const sc = D.scenarios[scen]; return lay === 'both' ? sc.arrows.F.concat(sc.arrows.B) : sc.arrows[lay]; }
  function buildArrows() {
    if (arrows) { scene.remove(arrows); arrows.geometry.dispose(); }
    const A = arrowList(), n = A.length, pos = new Float32Array(n * 6), col = new Float32Array(n * 6), spd = new Float32Array(n);
    const invLog = 1 / Math.log(1000), c = new THREE.Color();
    for (let k = 0; k < n; k++) {
      const a = A[k], t = Math.min(1, Math.log(Math.max(a[4], .03) / .03) * invLog);
      c.setHSL(.6 - .45 * t, 1, .45 + .25 * t);
      const o = k * 6;
      col[o] = col[o + 3] = c.r; col[o + 1] = col[o + 4] = c.g; col[o + 2] = col[o + 5] = c.b;
      spd[k] = Math.min(1, .25 + Math.log10(1 + a[4]) * .6);  // precompute speed once (no Math.log10 per frame)
    }
    const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.BufferAttribute(pos, 3)); g.setAttribute('color', new THREE.BufferAttribute(col, 3));
    arrows = new THREE.LineSegments(g, arrowMat);
    arrows.renderOrder = 1001; arrows.userData.A = A; arrows.userData.spd = spd; scene.add(arrows); placeArrows();
  }
  function placeArrows() {                       // each arrow: a short dash sliding along the current direction (speed ~ current)
    const A = arrows.userData.A, spd = arrows.userData.spd, p = arrows.geometry.attributes.position.array;
    const yM = M(1.85);
    for (let k = 0, n = A.length; k < n; k++) {
      const a = A[k], s = ((phase * spd[k] + k * 0.37) % 1) * 1.6 - .8;
      const x = a[0] + a[2] * s, y = a[1] + a[3] * s, o = k * 6;
      p[o] = M(x); p[o + 1] = yM; p[o + 2] = M(y);
      p[o + 3] = M(x + a[2] * .9); p[o + 4] = yM; p[o + 5] = M(y + a[3] * .9);
    }
    arrows.geometry.attributes.position.needsUpdate = true;
  }
  function loop(ts) {
    if (!anim) return;
    if (document.hidden || !el.classList.contains('on')) { lastT = ts; setTimeout(() => { if (anim) requestAnimationFrame(loop); }, 250); return; }
    // Cap moving-arrow playback to ~20 FPS (50 ms) — smooth flow without heating up the laptop
    if (ts - lastFrameMs < 50) { requestAnimationFrame(loop); return; }
    const dt = lastT ? Math.min(0.25, (ts - lastT) / 1000) : 0;
    lastT = ts; lastFrameMs = ts;
    phase += dt * 1.2;
    placeArrows(); draw();
    requestAnimationFrame(loop);
  }
  function paint() {
    const g = D.grid, px = tex.image.data, n = g.w * g.h;
    const mF = maps[scen].F, mB = maps[scen].B;
    if (lay === 'both') {
      for (let i = 0; i < n; i++) {
        const v = mF[i] > mB[i] ? mF[i] : mB[i], o = i << 2, lo = v * 3;
        px[o] = lut[lo]; px[o + 1] = lut[lo + 1]; px[o + 2] = lut[lo + 2]; px[o + 3] = v ? 225 : 0;
      }
    } else {
      const m = lay === 'F' ? mF : mB;
      for (let i = 0; i < n; i++) {
        const v = m[i], o = i << 2, lo = v * 3;
        px[o] = lut[lo]; px[o + 1] = lut[lo + 1]; px[o + 2] = lut[lo + 2]; px[o + 3] = v ? 225 : 0;
      }
    }
    tex.needsUpdate = true;
    ui.querySelector('#cPill').textContent = layName[lay] || lay;
    const sc = D.scenarios[scen], drops = Object.entries(sc.drops_mv).sort((a, c) => c[1] - a[1]).slice(0, 6);
    const is1L = (b.layers || 1) < 2 && !b.name.startsWith('body_board');
    const viaHdr = is1L ? (sc.max_via_a > 0 ? 'Busiest THT pad' : '1-layer B.Cu') : 'Busiest via';
    const viaVal = sc.max_via_a > 0 ? `${sc.max_via_a} A · ${esc(sc.max_via_net)}` : 'No vias';
    ui.querySelector('#cInfo').innerHTML =
      `<div class="cinfo-hdr"><i class="ph ph-cpu"></i><span>${viaHdr}</span><span class="cvia ${sc.max_via_a >= 1.5 ? 'warn' : ''}">${viaVal}</span></div>`
      + `<div class="cinfo-sub"><i class="ph ph-trend-down"></i><span>Voltage drop to loads</span></div>`
      + `<div class="cinfo-grid">${drops.map(([net, mv]) => `<div class="cinfo-row ${mv >= 150 ? 'warn' : ''}"><span class="net">${esc(net)}</span><span>${mv} mV</span></div>`).join('')}</div>`;
    buildArrows(); arrows.visible = ui.querySelector('#cArr').checked; draw();
  }
  function lockTop(v) {
    controls.enableRotate = !v;
    if (v) { const c = box3.getCenter(new THREE.Vector3()), s = box3.getSize(new THREE.Vector3()); saved = saved || { p: camera.position.clone(), t: controls.target.clone() };
      controls.target.copy(c); camera.position.set(c.x, c.y + Math.max(s.x, s.z) * 1.9, c.z + 1e-6); camera.up.set(0, 0, -1); camera.lookAt(c); }
    else if (saved) { camera.position.copy(saved.p); controls.target.copy(saved.t); camera.up.set(0, 1, 0); saved = null; }
    controls.update(); draw();
  }
  async function load() {
    D = await (await fetch(`/pcb-files/${b.name}/${b.current}`)).json();
    const inflate = async (b64) => { const raw = Uint8Array.from(atob(b64), (ch) => ch.charCodeAt(0));
      return new Uint8Array(await new Response(new Blob([raw]).stream().pipeThrough(new DecompressionStream('deflate'))).arrayBuffer()); };
    maps = await Promise.all(D.scenarios.map(async (s) => ({ F: await inflate(s.maps.F), B: await inflate(s.maps.B) })));
    ui.querySelector('#cScen').innerHTML = D.scenarios.map((s, i) => `<option value="${i}">${esc(s.label)}</option>`).join('');
    // Auto-select Bottom copper (B.Cu) on single-layer home-etched boards so tracks & arrows show immediately!
    const sc0a = (D.scenarios[0] && D.scenarios[0].arrows) || {};
    const is1L = ((b.layers || 1) < 2 && !b.name.startsWith('body_board')) || ((sc0a.B || []).length > 0 && (sc0a.F || []).length <= (sc0a.B || []).length * 0.1);
    if (is1L) { lay = 'B'; ui.querySelector('#cLay').value = 'B'; }
    const g = D.grid, wmm = g.w * g.cell_mm, hmm = g.h * g.cell_mm;
    tex = new THREE.DataTexture(new Uint8Array(g.w * g.h * 4), g.w, g.h, THREE.RGBAFormat);
    tex.magFilter = THREE.NearestFilter; tex.minFilter = THREE.LinearFilter; tex.flipY = false; tex.colorSpace = THREE.SRGBColorSpace;
    mesh = new THREE.Mesh(new THREE.PlaneGeometry(M(wmm), M(hmm)), new THREE.MeshBasicMaterial({ map: tex, transparent: true, depthTest: false, depthWrite: false, side: THREE.DoubleSide }));
    mesh.renderOrder = 999; mesh.rotation.x = Math.PI / 2; mesh.position.set(M(wmm / 2), M(1.75), M(hmm / 2)); scene.add(mesh);
    ui.querySelector('#cNote').textContent = D.notes;
    const ray = new THREE.Raycaster(), mouse = new THREE.Vector2(), plane = new THREE.Plane(new THREE.Vector3(0, 1, 0), -M(1.75)), hit = new THREE.Vector3();
    renderer.domElement.addEventListener('pointermove', (e) => {
      if (!on) return;
      const now = performance.now(); if (now - lastCurMs < 80) return; lastCurMs = now;
      const r = renderer.domElement.getBoundingClientRect();
      mouse.set(((e.clientX - r.left) / r.width) * 2 - 1, -((e.clientY - r.top) / r.height) * 2 + 1); ray.setFromCamera(mouse, camera);
      if (!ray.ray.intersectPlane(plane, hit)) return;
      const x = hit.x * 1000, y = hit.z * 1000, cx = Math.floor(x / g.cell_mm), cy = Math.floor(y / g.cell_mm);
      if (cx < 0 || cy < 0 || cx >= g.w || cy >= g.h) { ui.querySelector('#cCur').innerHTML = '<i class="ph ph-crosshair"></i><span>Off board</span>'; return; }
      ui.querySelector('#cCur').innerHTML = `<i class="ph ph-crosshair"></i><span>(${x.toFixed(1)}, ${y.toFixed(1)} mm) · <b>${toA(val(cy * g.w + cx)).toFixed(2)} A/mm</b></span>`;
    });
  }
  ui.querySelector('#cOn').onclick = async () => {
    if (loading) return;
    on = !on; ui.querySelector('#cPanel').style.display = on ? '' : 'none'; ui.querySelector('#cOn').classList.toggle('active', on);
    if (on && window.__heat && window.__heat.on) document.getElementById('hOn')?.click();       // one map at a time
    if (on && !D) { loading = true; ui.querySelector('#cOn').innerHTML = btnLoad; try { await load(); } finally { loading = false; ui.querySelector('#cOn').innerHTML = btnIdle; } }
    if (!D) { on = false; ui.querySelector('#cPanel').style.display = 'none'; ui.querySelector('#cOn').classList.remove('active'); return; }
    if (mesh) mesh.visible = on; lockTop(on && ui.querySelector('#cLock').checked);
    layers.parts.forEach((o) => { o.visible = !on || ui.querySelector('#cParts').checked; });
    if (on) { paint(); anim = ui.querySelector('#cArr').checked; lastT = 0; lastFrameMs = 0; if (anim) requestAnimationFrame(loop); }
    else { anim = false; if (arrows) arrows.visible = false; draw(); }
  };
  ui.querySelector('#cScen').onchange = (e) => { scen = +e.target.value; if (D) paint(); };
  ui.querySelector('#cLay').onchange = (e) => { lay = e.target.value; if (D) paint(); };
  ui.querySelector('#cLock').onchange = (e) => lockTop(on && e.target.checked);
  ui.querySelector('#cParts').onchange = (e) => { layers.parts.forEach((o) => { o.visible = e.target.checked; }); draw(); };
  ui.querySelector('#cArr').onchange = (e) => { if (arrows) arrows.visible = e.target.checked; anim = e.target.checked && on; lastT = 0; lastFrameMs = 0; if (anim) requestAnimationFrame(loop); draw(); };
  window.__current = { get on() { return on; }, off: () => { if (on) ui.querySelector('#cOn').click(); } };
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
  const b = current, layers = { board: null, parts: [], silk: [], grid: buildGrid(b), wires: buildWires(b) };
  scene.add(layers.grid, layers.wires);
  const is2L = (b.layers || 1) >= 2 || b.name.startsWith('body_board');
  el.insertAdjacentHTML('beforeend', `<div class="toggles">
    <label><input type="checkbox" data-l="parts" checked> Parts on the board</label>
    ${is2L ? '' : `<label><input type="checkbox" data-l="wires" checked> Wire links (yellow) + air wires (orange)</label>`}
    <label><input type="checkbox" data-l="grid" checked> mm grid + size</label>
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
    const note = document.createElement('div'); note.className = 'clash';
    note.innerHTML = `<i class="ph ph-check-circle"></i> ${is2L ? '2-layer' : '1-layer'} REV ${esc(b.rev)} · ${b.drc.errors} DRC errors · ${b.drc.unconnected} unconnected${is2L ? ' · 6/6 mil verified' : ''}`;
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
    if (b.thermal) heatMap(el, b, layers, box3);
    if (b.current) currentMap(el, b, layers, box3);
    draw();
  });
  el.querySelector('.toggles').addEventListener('change', (e) => {
    const l = e.target.dataset.l, on = e.target.checked;
    if (l === 'silk') layers.silk.forEach((o) => { o.visible = on; });
    if (l === 'grid') layers.grid.visible = on;
    if (l === 'wires') layers.wires.visible = on;
    if (l === 'parts') layers.parts.forEach((o) => { o.visible = on; });
    if (l === 'xray') scene.traverse((o) => {
      if (!o.isMesh || o.isSprite) return;
      // no needsUpdate: opacity / transparent / depthWrite apply without recompiling the shaders
      for (const m of [].concat(o.material)) { m.transparent = on; m.opacity = on ? 0.3 : 1; m.depthWrite = !on; }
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
