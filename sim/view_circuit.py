"""Dashboard Circuit page: block diagram of the robot's electronics, what each part needs and what it connects to.

What it is: one HTML page (CIRCUIT_HTML) served by sim/view_dashboard.py at /circuit/, plus read_circuit() behind
/api/circuit. The data is docs/hardware/circuit.json (parts with their needs, links between them, colour per link kind):
edit that file, not this one. It is a block diagram, not exact wiring: pin maps stay in docs/hardware/electronics.md.

The page draws every part as a box (label, shopping-list ID, what it needs, a picture: the part's "img" or the Buy
list photo of its first shopping-list ID) inside its group frame (boxes in a column and the frames below are pushed
down so nothing overlaps), every link as a
coloured curve (hover a box or a link to pick it out), and under the diagram a table of every part with what it needs
and what it connects to, plus the parts that are not on the shopping list yet (sl "new: ..." or "proposed: ...").

Under the diagram it shows the board's test plots (BOARD_TESTS: plots.json + PNGs, drawn by that folder's make_plots.py),
sent inside /api/circuit so the static copy needs no extra files.

How to use: `from view_circuit import CIRCUIT_HTML, read_circuit`.
"""
import base64
import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
CIRCUIT_JSON = os.path.join(HERE, "..", "docs", "hardware", "circuit.json")
IMAGES = os.path.join(HERE, "..", "docs", "buy_list_images.json")
BOARD_TESTS = os.path.join(HERE, "..", "pcb", "body_board_O6", "plots")


def _attach_images(data: dict) -> dict:
    """each part's picture: its own "img", else the Buy list photo of the first shopping-list ID in its "sl"."""
    try:
        photos = json.load(open(IMAGES, encoding="utf-8"))
    except (OSError, ValueError):
        photos = {}
    for p in data["parts"].values():
        if not p.get("img"):
            m = re.match(r"\s*([EHM]\d+)", p.get("sl", ""))
            if m and photos.get(m.group(1), {}).get("img"):
                p["img"] = photos[m.group(1)]["img"]
    return data


def _expand_copies(data: dict) -> dict:
    """draw a group with "copies" (the leg board) once per copy: parts '<id>.<key>' moved by dy, per-copy overrides,
    inner links repeated per copy, links from outside to the first copy."""
    groups, parts, links = [], {}, []
    copied = {}                                               # group id -> copies
    for g in data["groups"]:
        if g.get("copies"):
            copied[g["id"]] = g["copies"]
            for c in g["copies"]:
                groups.append({**{k: v for k, v in g.items() if k != "copies"}, "id": f'{g["id"]}.{c["key"]}',
                               "title": c.get("title", g["title"]), "y": g["y"] + c.get("dy", 0), "x": g["x"] + c.get("dx", 0)})
        else:
            groups.append(g)
    inside = {pid for pid, p in data["parts"].items() if p.get("group") in copied}
    for pid, p in data["parts"].items():
        if pid not in inside:
            parts[pid] = p
            continue
        for c in copied[p["group"]]:
            parts[f'{pid}.{c["key"]}'] = {**p, **c.get("parts", {}).get(pid, {}), "group": f'{p["group"]}.{c["key"]}',
                                          "x": p["x"] + c.get("dx", 0), "y": p["y"] + c.get("dy", 0)}
    for ln in data["links"]:
        a, b = ln[0], ln[1]
        if a in inside and b in inside:
            for c in copied[data["parts"][a]["group"]]:
                links.append([f'{a}.{c["key"]}', f'{b}.{c["key"]}', *ln[2:]])
        else:
            first = lambda x: f'{x}.{copied[data["parts"][x]["group"]][0]["key"]}' if x in inside else x
            links.append([first(a), first(b), *ln[2:]])
    return {**data, "groups": groups, "parts": parts, "links": links}


def _board_tests() -> dict:
    """the board's test plots (plots.json) with each PNG as a data URL; {} when they have not been made."""
    try:
        tests = json.load(open(os.path.join(BOARD_TESTS, "plots.json"), encoding="utf-8"))
        for it in tests["items"]:
            with open(os.path.join(BOARD_TESTS, it["file"]), "rb") as f:
                it["src"] = "data:image/png;base64," + base64.b64encode(f.read()).decode()
        return tests
    except (OSError, ValueError, KeyError):
        return {}


def read_circuit() -> bytes:
    """docs/hardware/circuit.json as bytes (copies expanded), with an error field if it is missing or broken."""
    try:
        data = _attach_images(_expand_copies(json.load(open(CIRCUIT_JSON, encoding="utf-8"))))
    except (OSError, ValueError, KeyError) as e:
        data = {"error": f"docs/hardware/circuit.json: {e}"}
    else:
        missing = [f"{a} -> {b}" for a, b, *_ in data.get("links", []) if a not in data["parts"] or b not in data["parts"]]
        if missing:
            data["error"] = "links to unknown parts: " + ", ".join(missing)
        data["tests"] = _board_tests()
    return json.dumps(data).encode()


CIRCUIT_HTML = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"/><meta name="referrer" content="no-referrer"/><title>RackLift5 - Circuit</title>
<link rel="stylesheet" href="https://unpkg.com/@phosphor-icons/web@2.1.1/src/regular/style.css"/>
<style>
  :root { --bg:#0b101b; --panel:#131b29; --edge:#24324a; --text:#e2e8f0; --muted:#94a3b8; --dim:#64748b; }
  * { box-sizing: border-box; } body { margin: 0; background: var(--bg); color: var(--text); font: 13px/1.45 -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; }
  header { position: sticky; top: 0; z-index: 5; display: flex; flex-wrap: wrap; gap: 6px 14px; align-items: center; padding: 12px 18px; background: #0f1625; border-bottom: 1px solid var(--edge); }
  header h1 { font-size: 15px; margin: 0; white-space: nowrap; } .sub { color: var(--muted); font-size: 12px; }
  .legend { display: flex; flex-wrap: wrap; gap: 4px 12px; font-size: 11.5px; color: var(--muted); margin-left: auto; }
  .legend span { display: flex; align-items: center; gap: 5px; white-space: nowrap; } .legend i { width: 18px; height: 0; border-top: 3px solid; display: inline-block; }
  .wrap { padding: 14px 18px; } svg { width: 100%; height: auto; display: block; background: #0d1422; border: 1px solid var(--edge); border-radius: 10px; }
  .grp rect { fill: #111a2b; stroke: #2a3a55; stroke-dasharray: 5 4; } .grp text { fill: #7c8ea8; font-size: 12px; font-weight: 600; letter-spacing: .04em; }
  .box rect.bg { fill: #162133; stroke: #33445f; } .box .t { fill: #f1f5f9; font-size: 12px; font-weight: 700; } .box .n { fill: #a9b6c8; font-size: 11px; }
  .box rect.ph { fill: #f8fafc; stroke: none; }
  .box .sl { fill: #7dd3fc; font-size: 10.5px; font-family: ui-monospace, Menlo, monospace; } .box .sl.new { fill: #fbbf24; }
  .box { cursor: pointer; } .box:hover rect.bg, .box.on rect.bg { stroke: #e2e8f0; stroke-width: 1.6; }
  .ln { fill: none; stroke-width: 2.4; opacity: .85; } .ln.hit { stroke: transparent; stroke-width: 12; opacity: 1; cursor: pointer; }
  .badge { cursor: pointer; }
  .badge rect { fill: #0b1222; fill-opacity: .92; stroke-width: 1; }
  .badge text { fill: #e2e8f0; font: 600 9.5px ui-monospace, Menlo, monospace; dominant-baseline: central; text-anchor: middle; }
  svg.hide-badges .badge { display: none; }
  svg.focus .ln:not(.hit) { opacity: .12; } svg.focus .ln.on { opacity: 1; stroke-width: 3.4; } svg.focus .box:not(.on) { opacity: .45; }
  svg.focus .badge:not(.on) { opacity: .12; } svg.focus .badge.on rect { stroke-width: 1.6; }
  .btn { background: #162133; color: #cbd5e1; border: 1px solid var(--edge); border-radius: 6px; padding: 3px 9px; font-size: 11.5px; cursor: pointer; }
  .btn.on { border-color: #38bdf8; color: #e2e8f0; }
  #tip { position: fixed; pointer-events: none; background: #0b1222; border: 1px solid var(--edge); border-radius: 7px; padding: 6px 9px; font-size: 12px; display: none; z-index: 10; max-width: 360px; }
  h2 { font-size: 12px; letter-spacing: .08em; text-transform: uppercase; color: var(--muted); margin: 22px 0 8px; }
  table { width: 100%; border-collapse: collapse; font-size: 12.5px; } th, td { text-align: left; vertical-align: top; padding: 7px 9px; border-bottom: 1px solid #1d2940; }
  th { color: var(--muted); font-weight: 600; font-size: 11.5px; } td ul { margin: 0; padding-left: 16px; } td .k { display: inline-block; width: 10px; height: 10px; border-radius: 2px; margin-right: 5px; vertical-align: -1px; }
  .code { font: 600 11.5px ui-monospace, Menlo, monospace; color: #7dd3fc; } .code.new { color: #fbbf24; }
  td img.tn { width: 44px; height: 44px; object-fit: contain; background: #f8fafc; border-radius: 5px; float: left; margin: 0 9px 4px 0; }
  #bus svg { margin-top: 4px; } #bus ul { margin: 8px 0 0; padding-left: 18px; color: #cbd5e1; font-size: 12.5px; }
  .facts { display: flex; flex-wrap: wrap; gap: 6px 18px; margin: 8px 0 12px; padding: 0; list-style: none; font-size: 12.5px; color: #cbd5e1; }
  .plots { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(520px, 100%), 1fr)); gap: 16px; } .plots figure { margin: 0; }
  .plots img { width: 100%; height: auto; display: block; border-radius: 8px; background: #fff; } .plots figcaption { font-size: 12.5px; color: var(--muted); margin-top: 6px; } .plots b { color: var(--text); }
  .err { color: #f87171; padding: 30px; } .note { color: var(--muted); font-size: 12px; margin: 6px 0 0; }
</style></head>
<body>
<header><h1><i class="ph ph-circuitry"></i> Circuit</h1><span class="sub">block diagram: what each part needs · pins in docs/hardware/electronics.md</span><button class="btn on" id="toggleBadges" type="button">Wire badges</button><div class="legend" id="legend"></div></header>
<div class="wrap"><svg id="svg"></svg>
<p class="note">Hover a part or a line to pick it out. Amber IDs are parts that are not on the shopping list yet.</p>
<div id="tests"></div><div id="bus"></div><div id="todo"></div><h2>What each part needs</h2><table id="tbl"></table></div>
<div id="tip"></div>
<script type="module">
const esc = (t) => String(t ?? '').replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const D = await (await fetch('/api/circuit')).json();
const svg = document.getElementById('svg'), tip = document.getElementById('tip');
if (D.error) { document.querySelector('.wrap').innerHTML = `<div class="err">${esc(D.error)}</div>`; throw new Error(D.error); }
const isNew = (sl) => /new:|proposed/.test(sl || '');
document.getElementById('legend').innerHTML = Object.values(D.kinds).map((k) =>
  `<span><i style="border-color:${k.color};${k.dash ? 'border-top-style:dashed' : ''}"></i>${esc(k.label)}</span>`).join('')
  + (D.ground_note ? `<span>⏚ ${esc(D.ground_note)}</span>` : '');

// boxes: wrap the needs lines to the box width, then size each box
const W0 = 200, CH = 5.9, LH = 15, IMG = 64;
const wrap = (s, w) => { const out = []; let cur = ''; for (const word of s.split(' ')) { if ((cur + ' ' + word).trim().length * CH > w - 18 && cur) { out.push(cur); cur = word; } else cur = (cur + ' ' + word).trim(); } if (cur) out.push(cur); return out; };
const P = {};
for (const [id, p] of Object.entries(D.parts)) {
  const w = p.w || W0, tw = p.img ? w - IMG - 10 : w;
  const lines = (p.needs || []).flatMap((n) => wrap('· ' + n, tw).map((l, i) => i ? '  ' + l : l));
  P[id] = { ...p, id, w, lines, h: Math.max(26 + lines.length * LH + 24, p.img ? 26 + IMG + 30 : 0) };
}
// no overlaps: push boxes down within each column of a group, then grow the group and push down what is below it
const G = D.groups.map((g) => ({ ...g }));
for (const g of [...G].sort((a, b) => a.y - b.y)) {
  const mine = Object.values(P).filter((p) => p.group === g.id);
  const cols = {};
  mine.forEach((p) => (cols[p.x] ??= []).push(p));
  for (const col of Object.values(cols)) {
    col.sort((a, b) => a.y - b.y);
    for (let i = 1; i < col.length; i++) col[i].y = Math.max(col[i].y, col[i - 1].y + col[i - 1].h + 14);
  }
  const need = Math.max(g.y + g.h, ...mine.map((p) => p.y + p.h + 16)) - (g.y + g.h);
  if (need > 0) {
    g.h += need;
    for (const o of G) if (o !== g && o.y > g.y && o.x < g.x + g.w && g.x < o.x + o.w) {
      o.y += need; Object.values(P).filter((p) => p.group === o.id).forEach((p) => { p.y += need; });
    }
  }
}
D.groups = G;
// anchors: each link leaves / enters the facing sides, spread along the side
const side = (a, b) => { const ax = a.x + a.w / 2, ay = a.y + a.h / 2, bx = b.x + b.w / 2, by = b.y + b.h / 2;
  const ox = Math.min(a.x + a.w, b.x + b.w) - Math.max(a.x, b.x);
  if (ox > 20) return by > ay ? 'b' : 't';
  return bx > ax ? 'r' : 'l'; };
const ends = D.links.map(([a, b, label, kind, o = {}]) => ({ a, b, label, kind, conn: o.conn || '', sa: o.sa || side(P[a], P[b]), sb: o.sb || side(P[b], P[a]), same: !!o.sa && o.sa === o.sb }));
const slots = {};
ends.forEach((e, i) => { (slots[e.a + e.sa] ??= []).push([i, 'a']); (slots[e.b + e.sb] ??= []).push([i, 'b']); });
const pt = (p, s, f) => s === 'l' ? [p.x, p.y + p.h * f] : s === 'r' ? [p.x + p.w, p.y + p.h * f] : s === 't' ? [p.x + p.w * f, p.y] : [p.x + p.w * f, p.y + p.h];
for (const [key, list] of Object.entries(slots)) {
  const vert = 'lr'.includes(key.slice(-1));
  list.sort(([i, w], [j, v]) => { const o = (k, x) => P[x === 'a' ? ends[k].b : ends[k].a]; const A = o(i, w), B = o(j, v); return vert ? (A.y + A.h / 2) - (B.y + B.h / 2) : (A.x + A.w / 2) - (B.x + B.w / 2); });
  list.forEach(([i, w], n) => { const e = ends[i]; e[w === 'a' ? 'pa' : 'pb'] = pt(P[e[w]], key.slice(-1), (n + 1) / (list.length + 1)); });
}
const norm = { l: [-1, 0], r: [1, 0], t: [0, -1], b: [0, 1] };
const ctrl = (e) => { const [x1, y1] = e.pa, [x2, y2] = e.pb, d = e.same ? 24 : Math.max(30, Math.hypot(x2 - x1, y2 - y1) * 0.35);
  const [n1x, n1y] = norm[e.sa], [n2x, n2y] = norm[e.sb];
  return [x1, y1, x1 + n1x * d, y1 + n1y * d, x2 + n2x * d, y2 + n2y * d, x2, y2]; };
const curve = (e) => { const [x1, y1, cx1, cy1, cx2, cy2, x2, y2] = ctrl(e); return `M${x1},${y1} C${cx1},${cy1} ${cx2},${cy2} ${x2},${y2}`; };
const bezPt = (e, t) => { const [x1, y1, cx1, cy1, cx2, cy2, x2, y2] = ctrl(e), u = 1 - t;
  return [u*u*u*x1 + 3*u*u*t*cx1 + 3*u*t*t*cx2 + t*t*t*x2, u*u*u*y1 + 3*u*u*t*cy1 + 3*u*t*t*cy2 + t*t*t*y2]; };

// place connector / wire-count badges along each curve without overlapping boxes, group titles, or other badges
const placed = [
  ...Object.values(P).map((p) => ({ x1: p.x - 4, y1: p.y - 4, x2: p.x + p.w + 4, y2: p.y + p.h + 4 })),
  ...D.groups.map((g) => ({ x1: g.x, y1: g.y, x2: g.x + g.w, y2: g.y + 26 })),
];
const overlapArea = (r) => placed.reduce((s, b) => {
  const ox = Math.max(0, Math.min(r.x2, b.x2) - Math.max(r.x1, b.x1));
  const oy = Math.max(0, Math.min(r.y2, b.y2) - Math.max(r.y1, b.y1));
  return s + ox * oy;
}, 0);
const badges = ends.map((e) => {
  if (!e.conn) return null;
  const pw = Math.round(e.conn.length * 5.8 + 10), ph = 15;
  const ts = [0.5, 0.4, 0.6, 0.3, 0.7, 0.2, 0.8, 0.12, 0.88];
  const dys = [0, -18, 18, -36, 36, -54, 54, -72, 72, -90, 90, -110, 110];
  const dxs = [0, -40, 40, -80, 80, -120, 120, -160, 160];
  let best = null, bestArea = Infinity;
  outer: for (const dx of dxs) {
    for (const dy of dys) {
      for (const t of ts) {
        const [bx, by] = bezPt(e, t);
        const cx = Math.max(pw / 2 + 6, bx + dx), cy = Math.max(ph / 2 + 6, by + dy);
        const r = { x1: cx - pw / 2, y1: cy - ph / 2, x2: cx + pw / 2, y2: cy + ph / 2, cx, cy, w: pw, h: ph };
        const area = overlapArea(r);
        if (area < bestArea) { best = r; bestArea = area; }
        if (area === 0) break outer;
      }
    }
  }
  placed.push(best);
  return best;
});

const W = Math.max(...D.groups.map((g) => g.x + g.w)) + 20, H = Math.max(...D.groups.map((g) => g.y + g.h), ...Object.values(P).map((p) => p.y + p.h)) + 20;
svg.setAttribute('viewBox', `0 0 ${W} ${H}`);
let html = D.groups.map((g) => `<g class="grp"><rect x="${g.x}" y="${g.y}" width="${g.w}" height="${g.h}" rx="10"/><text x="${g.x + 12}" y="${g.y + 20}">${esc(g.title)}</text></g>`).join('');
html += ends.map((e, i) => { const k = D.kinds[e.kind] || {}; return `<path class="ln" data-i="${i}" d="${curve(e)}" stroke="${k.color || '#888'}" ${k.dash ? `stroke-dasharray="${k.dash}"` : ''}/>`; }).join('');
html += Object.values(P).map((p) => `<g class="box" data-id="${p.id}"><rect class="bg" x="${p.x}" y="${p.y}" width="${p.w}" height="${p.h}" rx="7"/>
  <text class="t" x="${p.x + 9}" y="${p.y + 18}">${esc(p.label)}</text>
  ${p.img ? `<rect class="ph" x="${p.x + p.w - IMG - 8}" y="${p.y + 26}" width="${IMG}" height="${IMG}" rx="5"/><image href="${esc(p.img)}" x="${p.x + p.w - IMG - 6}" y="${p.y + 28}" width="${IMG - 4}" height="${IMG - 4}" preserveAspectRatio="xMidYMid meet"/>` : ''}
  ${p.lines.map((l, i) => `<text class="n" x="${p.x + 9}" y="${p.y + 36 + i * LH}" xml:space="preserve">${esc(l)}</text>`).join('')}
  <text class="sl ${isNew(p.sl) ? 'new' : ''}" x="${p.x + 9}" y="${p.y + p.h - 9}">${esc((p.sl || '').length * 5.6 > p.w - 16 ? p.sl.slice(0, Math.floor((p.w - 24) / 5.6)) + '…' : p.sl)}</text></g>`).join('');
html += ends.map((e, i) => `<path class="ln hit" data-i="${i}" d="${curve(e)}"/>`).join('');
html += ends.map((e, i) => { const b = badges[i]; if (!b) return ''; const k = D.kinds[e.kind] || {};
  return `<g class="badge" data-i="${i}"><rect x="${b.x1.toFixed(1)}" y="${b.y1.toFixed(1)}" width="${b.w}" height="${b.h}" rx="4" stroke="${k.color || '#64748b'}"/><text x="${b.cx.toFixed(1)}" y="${b.cy.toFixed(1)}">${esc(e.conn)}</text></g>`; }).join('');
svg.innerHTML = html;

const btnBadges = document.getElementById('toggleBadges');
btnBadges.addEventListener('click', () => { btnBadges.classList.toggle('on'); svg.classList.toggle('hide-badges', !btnBadges.classList.contains('on')); });

const lines = (i) => svg.querySelectorAll(`.ln[data-i="${i}"], .badge[data-i="${i}"]`);
const clear = () => { svg.classList.remove('focus'); svg.querySelectorAll('.on').forEach((n) => n.classList.remove('on')); tip.style.display = 'none'; };
const show = (ev, h) => { tip.innerHTML = h; tip.style.display = 'block'; tip.style.left = Math.min(ev.clientX + 14, innerWidth - 380) + 'px'; tip.style.top = ev.clientY + 14 + 'px'; };
svg.addEventListener('mousemove', (ev) => {
  const box = ev.target.closest('.box'), ln = ev.target.closest('.ln.hit, .badge');
  clear();
  if (box) {
    const id = box.dataset.id, p = P[id]; svg.classList.add('focus'); box.classList.add('on');
    ends.forEach((e, i) => { if (e.a === id || e.b === id) { lines(i).forEach((n) => n.classList.add('on')); svg.querySelector(`.box[data-id="${e.a === id ? e.b : e.a}"]`).classList.add('on'); } });
    show(ev, `<b>${esc(p.label)}</b><br><span class="code ${isNew(p.sl) ? 'new' : ''}">${esc(p.sl)}</span>`);
  } else if (ln) {
    const e = ends[ln.dataset.i]; svg.classList.add('focus'); lines(ln.dataset.i).forEach((n) => n.classList.add('on'));
    [e.a, e.b].forEach((id) => svg.querySelector(`.box[data-id="${id}"]`).classList.add('on'));
    show(ev, `<b>${esc(e.label)}</b><br>${esc(P[e.a].label)} → ${esc(P[e.b].label)}`);
  }
});
svg.addEventListener('mouseleave', clear);

// table: every part, what it needs and what it connects to
const groupTitle = Object.fromEntries(D.groups.map((g) => [g.id, g.title]));
let rows = '<tr><th>Part</th><th>Where</th><th>Shopping list</th><th>What it needs</th><th>Connects to</th></tr>';
for (const p of Object.values(P)) {
  const con = ends.filter((e) => e.a === p.id || e.b === p.id).map((e) => { const o = P[e.a === p.id ? e.b : e.a], k = D.kinds[e.kind] || {};
    return `<li><span class="k" style="background:${k.color}"></span>${esc(o.label)}: ${esc(e.label)}</li>`; }).join('');
  rows += `<tr><td>${p.img ? `<img class="tn" alt="" referrerpolicy="no-referrer" src="${esc(p.img)}">` : ''}<b>${esc(p.label)}</b></td><td>${esc(groupTitle[p.group] || '')}</td><td class="code ${isNew(p.sl) ? 'new' : ''}">${esc(p.sl)}</td>
    <td><ul>${(p.needs || []).map((n) => `<li>${esc(n)}</li>`).join('')}</ul></td><td><ul>${con}</ul></td></tr>`;
}
document.getElementById('tbl').innerHTML = rows;
// CAN bus drawing: the nodes in chain order, 4 wires in each cable (CANH / CANL twisted), 120 ohm at the two ends
if (D.bus) {
  const B = D.bus, n = B.nodes.length, NW = 330, GAP = (1700 - 40 - n * NW) / (n - 1), WY = 150, WS = 18, H2 = 345;
  const nx = (i) => 20 + i * (NW + GAP);
  const wy = (k) => WY + k * WS;
  let s = '';
  B.wires.forEach((w, k) => { for (let i = 0; i < n - 1; i++) {
    const x1 = nx(i) + NW, x2 = nx(i + 1);
    if (w.pair) {                                        // twisted pair: two sine waves in antiphase
      const mid = (wy(2) + wy(3)) / 2, amp = WS / 2, sgn = w.name === 'CANH' ? -1 : 1; let d = `M${x1},${wy(k)}`;
      for (let x = x1; x <= x2; x += 4) d += ` L${x},${(mid + sgn * amp * Math.cos((x - x1) / (x2 - x1) * Math.PI * 14)).toFixed(1)}`;
      s += `<path d="${d} L${x2},${wy(k)}" fill="none" stroke="${w.color}" stroke-width="2.6"/>`;
    } else s += `<line x1="${x1}" y1="${wy(k)}" x2="${x2}" y2="${wy(k)}" stroke="${w.color}" stroke-width="2.6"/>`;
  } });
  B.cables.forEach((c, i) => { const cx = (nx(i) + NW + nx(i + 1)) / 2;
    s += `<text x="${cx}" y="${WY - 30}" text-anchor="middle" fill="#e2e8f0" font-size="13" font-weight="700">${esc(c.label)}</text>
      <text x="${cx}" y="${WY - 14}" text-anchor="middle" fill="#94a3b8" font-size="11.5">${esc(c.note)}</text>
      <text x="${cx}" y="${wy(3) + 30}" text-anchor="middle" fill="#94a3b8" font-size="11.5">CANH / CANL twisted</text>`; });
  B.nodes.forEach((nd, i) => { const x = nx(i);
    s += `<rect x="${x}" y="20" width="${NW}" height="${H2 - 30}" rx="9" fill="#162133" stroke="#33445f"/>
      <text x="${x + 12}" y="42" fill="#f1f5f9" font-size="14" font-weight="700">${esc(nd.label)}</text>
      <text x="${x + 12}" y="60" fill="#7dd3fc" font-size="11.5" font-family="ui-monospace, Menlo, monospace">${esc(nd.parts)}</text>
      <text x="${x + 12}" y="78" fill="#a9b6c8" font-size="11.5">${esc(nd.conn)}</text>`;
    B.wires.forEach((w, k) => {                              // pin labels on the sides that have a cable
      if (i > 0) s += `<circle cx="${x}" cy="${wy(k)}" r="3.5" fill="${w.color}"/><text x="${x + 9}" y="${wy(k) + 4}" fill="${w.color}" font-size="11.5" font-weight="600">${w.pin} ${esc(w.name)}</text>`;
      if (i < n - 1) s += `<circle cx="${x + NW}" cy="${wy(k)}" r="3.5" fill="${w.color}"/><text x="${x + NW - 9}" y="${wy(k) + 4}" text-anchor="end" fill="${w.color}" font-size="11.5" font-weight="600">${w.pin} ${esc(w.name)}</text>`;
      if (i > 0 && i < n - 1) s += `<line x1="${x + 70}" y1="${wy(k)}" x2="${x + NW - 70}" y2="${wy(k)}" stroke="${w.color}" stroke-width="1.6" stroke-dasharray="4 3"/>`;
    });
    const tx = i === 0 ? x + NW - 120 : i === n - 1 ? x + 95 : x + NW / 2 - 12;   // 120 ohm across CANH / CANL
    const y1 = wy(2), y2 = wy(3);
    if (nd.term) s += `<path d="M${tx},${y1} l0,3 l-5,2 l10,3 l-10,3 l10,3 l-5,2 l0,2" fill="none" stroke="#f1f5f9" stroke-width="1.6"/>
      <text x="${tx + 9}" y="${(y1 + y2) / 2 + 4}" fill="#f1f5f9" font-size="11.5" font-weight="700">120 Ω</text>`;
    else s += `<text x="${tx - 40}" y="${y2 + 22}" fill="#fbbf24" font-size="11.5" font-weight="700">120 Ω removed</text>`;
    nd.msgs.forEach((m, j) => { s += `<text x="${x + 12}" y="${wy(3) + 52 + j * 15}" fill="#a9b6c8" font-size="11">· ${esc(m)}</text>`; });
  });
  document.getElementById('bus').innerHTML = `<h2>${esc(B.title)}</h2><svg viewBox="0 0 1700 ${H2}">${s}</svg><ul>${B.notes.map((x) => `<li>${esc(x)}</li>`).join('')}</ul>`;
}
// test plots of the board (pcb/body_board_O4/plots)
if (D.tests?.items) {
  const T = D.tests;
  document.getElementById('tests').innerHTML = `<h2 id="board-tests"><i class="ph ph-chart-line-up"></i> ${esc(T.title)}</h2><p class="note">${esc(T.note)}</p><ul class="facts">${T.facts.map((x) => `<li><i class="ph ph-check-circle" style="color:#34d399;vertical-align:-1px;margin-right:4px"></i>${esc(x)}</li>`).join('')}</ul>
    <div class="plots">${T.items.map((x) => `<figure><img src="${x.src}" alt="${esc(x.title + ': ' + x.text)}"><figcaption><b>${esc(x.title)}.</b> ${esc(x.text)}</figcaption></figure>`).join('')}</div>`;
}
const todo = Object.values(P).filter((p) => isNew(p.sl));
if (todo.length) document.getElementById('todo').innerHTML = `<h2>Not on the shopping list yet</h2><table><tr><th>Part</th><th>To buy</th></tr>${
  todo.map((p) => `<tr><td>${esc(p.label)}</td><td class="code new">${esc(p.sl)}</td></tr>`).join('')}</table>`;
</script></body></html>
"""
