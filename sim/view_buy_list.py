"""Dashboard Buy list page: every bought / workshop item of docs/SHOPPING_LIST.md as a card with a picture.

What it is: one HTML page (BUY_HTML) served by sim/view_dashboard.py at /buy-list/, plus read_items() behind
/api/buy-list and stl_path() behind /buy-stl/<path>. The shopping list stays the source: this page only reads it.

Pictures, in this order:
  1. a 3D thumbnail of the part's CAD model (STL_MAP below, the metal-shop M parts by file name, BUILD_STL_MAP for meshes
     that only exist in sim/build/), rendered in the browser
  2. a shop photo from docs/buy_list_images.json ({"ID": {"img": url, "page": url}}): add a line there to add a photo
  3. an icon for the kind of part (electronics, bearing, screw, magnet, cable, tube ...)
Printed parts (P / R / X IDs) are not listed here: they are on the Print & Build Parts page.

Costs: each row's unit price is the "Rs N" in its shop column (the top of a range), else docs/buy_list_prices.json
({"ID": {"rs": unit price, "src": where it came from, "est": true for a guess, "qty": count override}}). Quantity is the
row's Total / Qty column (all numbers in it added: "48 + 48" = 96, "2 m" = 2). A row marked "already bought", an "owned"
entry, or a row in a section listed in "_owned_sections" (shown as "probably owned" until it gets its own "owned"
entry) counts as owned (unless its entry says "to_buy": true), not as
money to spend. Each section gets a subtotal (every row in it, repeats included) and the page a net total.

How to use: `from view_buy_list import BUY_HTML, read_items, stl_path`.
"""
import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))
LIST_MD = os.path.join(ROOT, "docs", "SHOPPING_LIST.md")
IMAGES = os.path.join(ROOT, "docs", "buy_list_images.json")
PRICES = os.path.join(ROOT, "docs", "buy_list_prices.json")
MODELS = os.path.join(ROOT, "models", "components")

# bought parts that have a CAD model (relative to models/components/)
STL_MAP = {
    "E01": "4632-370_worm_gear_motor.stl",
    "E02": "TD-8125MG_servo.stl",
    "H01": "openbuilds_t_slot/MT0134_gantry_plate.stl",
    "H02": "openbuilds_t_slot/V_wheel_stack.stl",
}
# workshop parts whose mesh only exists in the builders' viewer exports (sim/build/, `pixi run build-all`)
BUILD = os.path.join(HERE, "build")
BUILD_STL_MAP = {
    "M10": "meshes_t_slot_option1/xp_rotor.stl",
    "M11": "meshes_t_slot_option1/fx_pivot_housing.stl",
    "M12": "meshes_t_slot_option1/fx_bracket.stl",
}
ID_RE = re.compile(r"^(E\d+|H\d+|M\d+|M-[A-Z0-9]+)$")


def _metal_stls() -> dict:
    out, folder = {}, os.path.join(MODELS, "metal_shop")
    if os.path.isdir(folder):
        for fn in sorted(os.listdir(folder)):
            m = re.match(r"^(M\d+|M-[A-Z0-9]+)_", fn)
            if m and fn.endswith(".stl"):
                out.setdefault(m.group(1), "metal_shop/" + fn)
    return out


def _icon(item: dict) -> str:
    text = " ".join(str(v) for v in item.values()).lower()
    rules = [("ph-battery-charging", ("battery", "bms", "charger")), ("ph-cpu", ("esp32", "stm32", "blue pill", "devkit", "supermini")),
             ("ph-circuitry", ("driver", "transceiver", "hx711", "buck", "converter", "module", "hall", "l298n", "tmc2209")),
             ("ph-plugs", ("cable", "jst", "connector")), ("ph-wrench", ("programmer", "st-link")),
             ("ph-engine", ("motor", "servo", "stepper")), ("ph-magnet", ("magnet",)),
             ("ph-circle-dashed", ("bearing", "608", "623", "625")), ("ph-hexagon", ("nut", "nyloc", "t-nut")),
             ("ph-screwdriver", ("screw", "bolt", "socket cap", "button head", "din 9", "iso 7380")),
             ("ph-circle", ("washer", "spring")), ("ph-cylinder", ("rod", "tube", "axle", "spacer", "sleeve", "shaft", "column", "rail", "lead screw")),
             ("ph-gauge", ("load cell", "tal220"))]
    for icon, words in rules:
        if any(w in text for w in words):
            return icon
    return "ph-package"


PRICE_RE = re.compile(r"Rs\.?\s*([\d,]+)(?:\s*-\s*([\d,]+))?")


def _qty(text: str) -> int:
    return sum(int(n) for n in re.findall(r"\d+", re.sub(r"\(.*?\)", "", text or ""))) or 0


def _price(where: str, entry: dict):
    """(unit price Rs, source, estimate?) or (None, "", False)"""
    m = PRICE_RE.search(where or "")
    if m:
        return max(int(g.replace(",", "")) for g in m.groups() if g), "shop list", False
    if entry.get("rs") is not None:
        return float(entry["rs"]), entry.get("src", ""), bool(entry.get("est"))
    return None, "", False


def read_items() -> bytes:
    """All E / H / M rows of the shopping list (first occurrence of each ID keeps its section), as JSON."""
    try:
        lines = open(LIST_MD, encoding="utf-8").read().splitlines()
    except OSError:
        return json.dumps({"items": [], "error": "docs/SHOPPING_LIST.md not found"}).encode()
    try:
        images = json.load(open(IMAGES, encoding="utf-8"))
    except (OSError, ValueError):
        images = {}
    try:
        prices = json.load(open(PRICES, encoding="utf-8"))
    except (OSError, ValueError):
        prices = {}
    stls = {**_metal_stls(), **STL_MAP}
    items, seen, section, sub, header = [], {}, "", "", None
    totals = {}                                               # section -> {buy, owned, est, unpriced}
    for ln in lines:
        if ln.startswith("## "):
            section, sub, header = re.sub(r"\s*\(.*$", "", ln[3:]).strip(), "", None
            continue
        if ln.startswith("### "):
            sub, header = ln[4:].strip(), None
            continue
        if not ln.startswith("|"):
            header = None
            continue
        cells = [c.strip() for c in ln.strip().strip("|").split("|")]
        if cells and cells[0] == "ID":
            header = cells
            continue
        if header is None or set("".join(cells)) <= set("-: "):
            continue
        if not ID_RE.match(cells[0]):
            continue
        clean = lambda t: re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", re.sub(r"\*\*|`", "", t))   # plain text: no bold, code, links
        row = {header[i]: clean(cells[i]) for i in range(min(len(header), len(cells)))}
        pick = lambda *names: next((v for k, v in row.items() for n in names if k.lower().startswith(n)), "")
        entry = prices.get(cells[0]) or {}
        where = pick("where")
        unit, src, est = _price(where, entry)
        qty = int(entry["qty"]) if "qty" in entry and cells[0] not in seen else _qty(pick("total", "qty"))
        owned_sec = any(section.startswith(s) for s in prices.get("_owned_sections", []))
        sure = "already bought" in where.lower() or bool(entry.get("owned"))
        owned = (sure or owned_sec) and not entry.get("to_buy")
        tot = totals.setdefault(section, {"buy": 0.0, "owned": 0.0, "est": 0.0, "unpriced": []})
        cost = unit * qty if unit is not None else None
        if cost is None:
            if not owned:                                     # owned without a price costs nothing more
                tot["unpriced"].append(cells[0])
        elif owned:
            tot["owned"] += cost
        else:
            tot["buy"] += cost
            if est:
                tot["est"] += cost
        if cells[0] in seen:                                  # same part used again elsewhere: note where, keep one card
            seen[cells[0]]["also"].append(section)
            if cost is not None:
                seen[cells[0]]["qty_n"] += qty
                seen[cells[0]]["cost"] += cost
            continue
        item = {"id": cells[0], "section": section, "sub": sub, "cols": row, "also": [],
                "unit": unit, "qty_n": qty, "cost": cost or 0, "est": est, "owned": owned, "owned_sure": owned and sure,
                "price_src": src}
        if cells[0] in stls and os.path.isfile(os.path.join(MODELS, stls[cells[0]])):
            item["stl"] = "/buy-stl/" + stls[cells[0]]
        elif cells[0] in BUILD_STL_MAP and os.path.isfile(os.path.join(BUILD, BUILD_STL_MAP[cells[0]])):
            item["stl"] = "/buy-stl/build/" + BUILD_STL_MAP[cells[0]]
        img = images.get(cells[0]) or {}
        if img.get("img"):
            item["img"] = img["img"]
        if img.get("page"):
            item["page"] = img["page"]
        if img.get("type"):
            item["img_type"] = True
        item["icon"] = _icon(row)
        items.append(item)
        seen[cells[0]] = item
    grand = {k: sum(v[k] for v in totals.values()) for k in ("buy", "owned", "est")}
    grand["unpriced"] = sum(len(v["unpriced"]) for v in totals.values())
    return json.dumps({"items": items, "totals": totals, "grand": grand}).encode()


def stl_path(rel: str):
    """safe path of a CAD model under models/components/, or None."""
    root = MODELS
    if rel.startswith("build/"):
        root, rel = BUILD, rel[len("build/"):]
    p = os.path.realpath(os.path.join(root, rel))
    return p if p.startswith(os.path.realpath(root) + os.sep) and p.endswith(".stl") and os.path.isfile(p) else None


BUY_HTML = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"/><title>RackLift5 - Buy list</title>
<script type="importmap">
{ "imports": { "three": "https://unpkg.com/three@0.160.0/build/three.module.js", "three/addons/": "https://unpkg.com/three@0.160.0/examples/jsm/" } }
</script>
<link rel="stylesheet" href="https://unpkg.com/@phosphor-icons/web@2.1.1/src/regular/style.css"/>
<style>
  :root { --bg:#0b101b; --panel:#131b29; --edge:#24324a; --text:#e2e8f0; --muted:#94a3b8; --dim:#64748b; }
  * { box-sizing: border-box; } body { margin: 0; background: var(--bg); color: var(--text); font: 13px/1.45 -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; }
  header { position: sticky; top: 0; z-index: 5; display: flex; gap: 10px; align-items: center; padding: 12px 18px; background: #0f1625; border-bottom: 1px solid var(--edge); }
  header { flex-wrap: wrap; row-gap: 6px; } header h1, header .sub, .legend span { white-space: nowrap; }
  header h1 { font-size: 15px; margin: 0; } header .sub { color: var(--muted); font-size: 12px; }
  header input, header select { background: #0b1222; border: 1px solid var(--edge); border-radius: 7px; color: var(--text); padding: 6px 9px; font-size: 12.5px; }
  header input { margin-left: auto; width: 260px; }
  .ph { vertical-align: -2px; }
  h2 { font-size: 12px; letter-spacing: .08em; text-transform: uppercase; color: var(--muted); margin: 18px 18px 8px; }
  .grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(230px, 1fr)); gap: 10px; padding: 0 18px; }
  .card { background: var(--panel); border: 1px solid var(--edge); border-radius: 10px; overflow: hidden; display: flex; flex-direction: column; }
  .pic { height: 150px; background: #0b1222; display: flex; align-items: center; justify-content: center; position: relative; overflow: hidden; }
  .pic img { width: 100%; height: 100%; object-fit: contain; padding: 6px; }
  .pic .ph { font-size: 54px; color: #334155; }
  .pic .src { position: absolute; right: 6px; bottom: 5px; font-size: 10px; color: var(--dim); background: rgba(11,18,34,.8); padding: 1px 5px; border-radius: 4px; }
  .body { padding: 9px 11px 11px; display: flex; flex-direction: column; gap: 4px; flex: 1; }
  .top { display: flex; gap: 6px; align-items: center; }
  .id { font: 700 11.5px ui-monospace, Menlo, monospace; color: #7dd3fc; background: #0b1222; border: 1px solid var(--edge); border-radius: 4px; padding: 1px 6px; }
  .qty { margin-left: auto; font-size: 11px; color: #34d399; white-space: nowrap; }
  .name { font-weight: 600; font-size: 13px; }
  .spec { color: var(--muted); font-size: 11.5px; }
  .where { margin-top: auto; padding-top: 4px; font-size: 11.5px; color: #fbbf24; }
  .where a { color: #fbbf24; } .also { color: var(--dim); font-size: 10.5px; }
  .empty { padding: 40px; color: var(--muted); text-align: center; }
  h2 .sum { float: right; text-transform: none; letter-spacing: 0; font-weight: 500; color: var(--muted); }
  h2 .sum b, .net b { color: #34d399; font-weight: 700; }
  .net { font-size: 12.5px; color: var(--muted); white-space: nowrap; }
  .cost { font-size: 11.5px; color: #34d399; } .cost.own { color: var(--dim); }
  .badge { position: absolute; left: 6px; top: 6px; display: flex; align-items: center; gap: 4px; font-size: 10.5px; font-weight: 600;
    padding: 2px 7px 2px 5px; border-radius: 999px; border: 1px solid; background: rgba(11,18,34,.88); }
  .badge .ph { font-size: 13px; color: inherit; }
  .badge.own { color: #34d399; border-color: #34d39966; } .badge.maybe { color: #94a3b8; border-color: #94a3b866; }
  .badge.buy { color: #fbbf24; border-color: #fbbf2466; }
  .card.buy { border-color: #fbbf2455; }
  .legend { display: flex; gap: 12px; font-size: 11.5px; color: var(--muted); } .legend span { display: flex; align-items: center; gap: 4px; }
  .est { font-size: 9.5px; color: #fbbf24; border: 1px solid #fbbf2466; border-radius: 3px; padding: 0 3px; margin-left: 4px; }
  header button { background: #1e3a5f; border: 1px solid #2f5a8a; color: #e0f2fe; border-radius: 7px; padding: 6px 11px; font-size: 12.5px; cursor: pointer; white-space: nowrap; }
  header button:hover { background: #24507f; } header button:disabled { opacity: .6; cursor: wait; }
  #summary { display: grid; grid-template-columns: repeat(auto-fill, minmax(210px, 1fr)); gap: 10px; padding: 14px 18px 4px; }
  .sumc { background: var(--panel); border: 1px solid var(--edge); border-radius: 10px; padding: 10px 12px; cursor: pointer; }
  .sumc:hover, .sumc.on { border-color: #7dd3fc; } .sumc .s { font-size: 11px; color: var(--muted); text-transform: uppercase; letter-spacing: .05em; }
  .sumc .b { font-size: 19px; font-weight: 700; color: #fbbf24; margin: 3px 0 1px; } .sumc .b.zero { color: #34d399; font-size: 15px; }
  .sumc .o { font-size: 11.5px; color: var(--muted); } .sumc.total { background: #10233a; border-color: #2f5a8a; }
  #print { display: none; }
  @media print {
    @page { size: A4; margin: 12mm; }
    body { background: #fff; color: #111; font-size: 10px; }
    header, #summary, #root { display: none !important; }
    #print { display: block; }
    #print h1 { font-size: 17px; margin: 0 0 2px; } #print .meta { color: #555; margin-bottom: 10px; }
    #print h2 { color: #111; font-size: 12px; margin: 14px 0 5px; letter-spacing: 0; text-transform: none; border-bottom: 2px solid #111; padding-bottom: 2px; }
    #print table { width: 100%; border-collapse: collapse; } #print thead { display: table-header-group; }
    #print th { text-align: left; font-size: 9px; color: #444; border-bottom: 1px solid #999; padding: 3px 4px; }
    #print td { border-bottom: 1px solid #ddd; padding: 3px 4px; vertical-align: middle; } #print tr { page-break-inside: avoid; }
    #print td.pic2 { width: 58px; } #print td.pic2 img { width: 52px; height: 52px; object-fit: contain; display: block; }
    #print td.num { text-align: right; white-space: nowrap; } #print .idc { font: 700 9.5px ui-monospace, Menlo, monospace; }
    #print .sp { color: #555; font-size: 9px; } #print .st { font-weight: 700; white-space: nowrap; }
    #print .st.buy { color: #b45309; } #print .st.own { color: #047857; } #print .st.maybe { color: #555; }
    #print tr.subtotal td { font-weight: 700; border-top: 1px solid #111; border-bottom: none; }
    #print .grand { margin-top: 12px; font-size: 13px; font-weight: 700; text-align: right; }
    #print .noimg { width: 52px; height: 52px; border: 1px dashed #bbb; border-radius: 4px; }
  }
</style></head>
<body>
<header><h1><i class="ph ph-shopping-cart"></i> Buy list</h1><span class="sub" id="cnt"></span><span class="net" id="net"></span>
  <span class="legend"><span style="color:#34d399"><i class="ph ph-check-circle"></i> owned</span><span><i class="ph ph-question"></i> probably owned</span><span style="color:#fbbf24"><i class="ph ph-shopping-cart-simple"></i> to buy</span></span>
  <input id="q" type="search" placeholder="Search ID, part, shop…"/><select id="sec"><option value="">All sections</option></select>
  <select id="pscope" title="what goes in the printout"><option value="buy">Print: to buy only</option><option value="all">Print: everything</option></select>
  <button id="printBtn"><i class="ph ph-printer"></i> Print / PDF</button></header>
<div id="summary"></div>
<div id="root"></div>
<div id="print"></div>
<script type="module">
import * as THREE from 'three';
import { STLLoader } from 'three/addons/loaders/STLLoader.js';
const esc = (t) => String(t ?? '').replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const pick = (cols, names) => { for (const n of names) for (const k of Object.keys(cols)) if (k.toLowerCase().startsWith(n)) return cols[k]; return ''; };
const { items = [], error, totals = {}, grand = {} } = await (await fetch('/api/buy-list')).json();
const rs = (n) => 'Rs ' + Math.round(n).toLocaleString('en-US');
const sumText = (t) => !t ? '' : `<b>${rs(t.buy)}</b> to buy` + (t.est ? ` (${rs(t.est)} estimated)` : '') +
  (t.owned ? ` · ${rs(t.owned)} already owned` : '') + (t.unpriced?.length ? ` · ${t.unpriced.length} without a price` : '');
document.getElementById('net').innerHTML = `· Net total: <b>${rs(grand.buy || 0)}</b> to buy` +
  (grand.est ? ` (${rs(grand.est)} estimated)` : '') + (grand.owned ? ` · ${rs(grand.owned)} owned` : '') +
  (grand.unpriced ? ` · ${grand.unpriced} rows without a price` : '');
const sec = document.getElementById('sec');
[...new Set(items.map((i) => i.section))].forEach((s) => sec.insertAdjacentHTML('beforeend', `<option>${esc(s)}</option>`));

// 3D thumbnails of CAD models: one off-screen renderer, made on the first thumbnail and released when all are drawn
// (a browser allows only a few WebGL contexts; the dashboard's other 3D views need theirs)
let R = null, pending = 0;
const getR = () => { if (!R) { try { R = new THREE.WebGLRenderer({ antialias: true, alpha: true, preserveDrawingBuffer: true }); R.setSize(300, 300); } catch (e) { R = false; } } return R; };
const releaseR = () => { if (R && pending === 0) { R.dispose(); R.forceContextLoss(); R = null; } };
const S = new THREE.Scene(); S.add(new THREE.HemisphereLight(0xdbeafe, 0x1e293b, 1.6));
const L1 = new THREE.DirectionalLight(0xffffff, 1.1); L1.position.set(1, -1.2, 1.5); S.add(L1);
const cam = new THREE.PerspectiveCamera(30, 1, .1, 1e5); cam.up.set(0, 0, 1);
const loader = new STLLoader();
let chain = Promise.resolve();
const thumbs = {};                                     // url -> data URL, shared by the cards and the printout
function thumb(url) {
  if (thumbs[url]) return thumbs[url];
  pending++;
  const done = (v) => { pending--; setTimeout(releaseR, 2000); return v; };
  return (thumbs[url] = chain = chain.then(() => new Promise((ok) => { if (!getR()) return ok(null); loader.load(url, (g) => {
    g.computeBoundingBox(); g.computeVertexNormals();
    const bb = g.boundingBox, c = new THREE.Vector3(), sz = new THREE.Vector3(); bb.getCenter(c); bb.getSize(sz);
    const m = new THREE.Mesh(g, new THREE.MeshStandardMaterial({ color: 0xcbd5e1, metalness: .25, roughness: .45 })); m.position.copy(c).negate(); S.add(m);
    const d = sz.length() * 0.5 / Math.sin(THREE.MathUtils.degToRad(15)) * 1.05;
    cam.position.set(d * .62, -d * .62, d * .48); cam.lookAt(0, 0, 0); R.render(S, cam);
    const out = R.domElement.toDataURL(); S.remove(m); m.material.dispose(); g.dispose(); ok(out);
  }, undefined, () => ok(null)); })).then(done));
}
const io = new IntersectionObserver((es) => es.forEach((e) => {
  if (!e.isIntersecting) return; io.unobserve(e.target);
  thumb(e.target.dataset.stl).then((u) => { if (u) { const b = e.target.querySelector('.badge'); e.target.innerHTML = `<img alt="" src="${u}"><span class="src">CAD model</span>`; if (b) e.target.append(b); } });
}), { rootMargin: '300px' });

// cost summary: one card per section + the net total; click a card to show only that section
function summary() {
  const secs = [...new Set(items.map((i) => i.section))];
  const card = (title, t, on, key) => `<div class="sumc ${key === 'total' ? 'total' : ''} ${on ? 'on' : ''}" data-sec="${esc(key)}">
    <div class="s">${esc(title)}</div>${t.buy ? `<div class="b">${rs(t.buy)}</div>` : '<div class="b zero">nothing to buy</div>'}
    <div class="o">${t.nbuy} to buy · ${rs(t.owned)} owned${t.est ? ` · ${rs(t.est)} est.` : ''}${t.unpriced?.length ? ` · ${t.unpriced.length} no price` : ''}</div></div>`;
  const nb = (s) => items.filter((i) => (!s || i.section === s) && !i.owned).length;
  document.getElementById('summary').innerHTML = secs.map((s) => card(s, { ...totals[s], nbuy: nb(s) }, sec.value === s, s)).join('') +
    card('Net total', { ...grand, unpriced: { length: grand.unpriced }, nbuy: nb('') }, !sec.value, 'total');
}
document.getElementById('summary').addEventListener('click', (e) => { const c = e.target.closest('.sumc'); if (!c) return;
  sec.value = c.dataset.sec === 'total' ? '' : c.dataset.sec; render(); });

// printable table (Print / PDF): pictures, quantity, unit price, cost, status, shop; a subtotal per section and the net total
const statusOf = (i) => i.owned ? (i.owned_sure ? 'own' : 'maybe') : 'buy';
const statusText = { own: '✓ Owned', maybe: '? Probably owned', buy: '● To buy' };
async function printList() {
  const btn = document.getElementById('printBtn'), scope = document.getElementById('pscope').value;
  btn.disabled = true; btn.innerHTML = '<i class="ph ph-hourglass"></i> Preparing…';
  const list = items.filter((i) => scope === 'all' || !i.owned);
  const pics = {};
  for (const i of list) if (!i.img && i.stl) pics[i.id] = await thumb(i.stl);
  let h = `<h1>RackLift5 buy list</h1><div class="meta">${scope === 'all' ? 'Every bought and workshop part' : 'Parts still to buy'} ·
    printed ${new Date().toISOString().slice(0, 10)} · from docs/SHOPPING_LIST.md · prices are the shops' listed prices (est. = estimate)</div>`;
  const secs = [...new Set(list.map((i) => i.section))];
  h += `<table><thead><tr><th>Section</th><th class="num">To buy</th><th class="num">Owned</th><th class="num">Items to buy</th></tr></thead>
    ${secs.map((s) => `<tr><td>${esc(s)}</td><td class="num">${rs(totals[s].buy)}</td><td class="num">${rs(totals[s].owned)}</td><td class="num">${items.filter((i) => i.section === s && !i.owned).length}</td></tr>`).join('')}
    <tr class="subtotal"><td>Net total</td><td class="num">${rs(grand.buy)}</td><td class="num">${rs(grand.owned)}</td><td class="num">${items.filter((i) => !i.owned).length}</td></tr></table>`;
  for (const s of secs) {
    const rows = list.filter((i) => i.section === s);
    h += `<h2>${esc(s)}</h2><table><thead><tr><th></th><th>ID</th><th>Part</th><th class="num">Qty</th><th class="num">Unit</th><th class="num">Cost</th><th>Status</th><th>Shop</th></tr></thead>`;
    for (const i of rows) {
      const c = i.cols, st = statusOf(i), src = i.img || pics[i.id];
      const spec = [pick(c, ['material', 'spec', 'standard']), pick(c, ['size'])].filter(Boolean).join(' · ');
      h += `<tr><td class="pic2">${src ? `<img alt="" referrerpolicy="no-referrer" src="${esc(src)}">` : '<div class="noimg"></div>'}</td>
        <td class="idc">${esc(i.id)}</td><td><b>${esc(c.Part || '')}</b>${spec ? `<div class="sp">${esc(spec.length > 160 ? spec.slice(0, 157) + '…' : spec)}</div>` : ''}</td>
        <td class="num">${i.qty_n || esc(pick(c, ['total', 'qty']))}</td><td class="num">${i.unit != null ? rs(i.unit) : '-'}${i.est ? ' est.' : ''}</td>
        <td class="num">${i.unit != null ? rs(i.cost) : '-'}</td><td class="st ${st}">${statusText[st]}</td><td class="sp">${esc(pick(c, ['where']))}</td></tr>`;
    }
    const sub = rows.filter((i) => !i.owned && i.unit != null).reduce((a, i) => a + i.cost, 0);
    h += `<tr class="subtotal"><td colspan="5">${esc(s)}: to buy</td><td class="num">${rs(sub)}</td><td colspan="2"></td></tr></table>`;
  }
  h += `<div class="grand">Net total to buy: ${rs(grand.buy)}${grand.est ? ` (of which ${rs(grand.est)} estimated)` : ''}</div>`;
  const box = document.getElementById('print'); box.innerHTML = h;
  await Promise.all([...box.querySelectorAll('img')].map((im) => im.complete ? 0 : new Promise((ok) => { im.onload = im.onerror = ok; setTimeout(ok, 6000); })));
  btn.disabled = false; btn.innerHTML = '<i class="ph ph-printer"></i> Print / PDF';
  window.print();
}
document.getElementById('printBtn').addEventListener('click', printList);

function render() {
  summary();
  const q = document.getElementById('q').value.trim().toLowerCase(), s = sec.value;
  const vis = items.filter((i) => (!s || i.section === s) && (!q || JSON.stringify(i).toLowerCase().includes(q)));
  document.getElementById('cnt').textContent = `${vis.length} / ${items.length} items · from docs/SHOPPING_LIST.md`;
  const root = document.getElementById('root');
  if (error || !vis.length) { root.innerHTML = `<div class="empty">${esc(error || 'nothing matches')}</div>`; return; }
  let html = '', cur = null;
  for (const i of vis) {
    if (i.section !== cur) { if (cur !== null) html += '</div>'; html += `<h2>${esc(i.section)}<span class="sum">${sumText(totals[i.section])}</span></h2><div class="grid">`; cur = i.section; }
    const c = i.cols, qty = pick(c, ['total', 'qty']) || pick(c, ['per']);
    const spec = [pick(c, ['material', 'spec', 'standard']), pick(c, ['size'])].filter(Boolean).join(' · ');
    const where = pick(c, ['where']), used = pick(c, ['used']);
    const pic = i.img ? `<img alt="" loading="lazy" referrerpolicy="no-referrer" src="${esc(i.img)}" onerror="this.replaceWith(Object.assign(document.createElement('i'),{className:'ph ${i.icon}'}))"><span class="src">${i.img_type ? 'type photo' : 'shop photo'}</span>`
      : `<i class="ph ${i.icon}"></i>`;
    const st = i.owned ? (i.owned_sure ? 'own' : 'maybe') : 'buy';
    const badge = { own: '<i class="ph ph-check-circle"></i>Owned', maybe: '<i class="ph ph-question"></i>Probably owned',
      buy: '<i class="ph ph-shopping-cart-simple"></i>To buy' }[st];
    html += `<div class="card ${st}"><div class="pic" ${i.stl && !i.img ? `data-stl="${esc(i.stl)}"` : ''}>${pic}<span class="badge ${st}">${badge}</span></div><div class="body">
      <div class="top"><span class="id">${esc(i.id)}</span><span class="qty">${qty ? '× ' + esc(qty) : ''}</span></div>
      <div class="name">${esc(c.Part || '')}</div>${spec ? `<div class="spec">${esc(spec)}</div>` : ''}
      ${used ? `<div class="spec">for: ${esc(used)}</div>` : ''}
      ${i.unit != null ? `<div class="cost${i.owned ? ' own' : ''}">${rs(i.unit)} × ${i.qty_n} = ${rs(i.cost)}${i.owned ? (i.owned_sure ? ' (owned)' : ' (probably owned)') : ''}${i.est ? '<span class="est">est.</span>' : ''}</div>` : ''}
      <div class="where">${where ? (i.page ? `<a href="${esc(i.page)}" target="_blank" rel="noopener">${esc(where)} <i class="ph ph-arrow-square-out"></i></a>` : esc(where)) : ''}</div>
      ${i.also.length ? `<div class="also">also used in: ${esc([...new Set(i.also)].join(', '))}</div>` : ''}</div></div>`;
  }
  root.innerHTML = html + '</div>';
  root.querySelectorAll('[data-stl]').forEach((el) => io.observe(el));
}
document.getElementById('q').addEventListener('input', render);
sec.addEventListener('change', render);
render();
</script></body></html>
"""
