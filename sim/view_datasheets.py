"""Dashboard Datasheets page: every technical PDF used for the body board, and why each part, value and limit was chosen.

What it is: one HTML page (DATASHEETS_HTML) served by sim/view_dashboard.py at /datasheets/, read_datasheets() behind
/api/datasheets and datasheet_file() behind /datasheet-files/ (pages/<doc>-<n>.png and pdf/<doc>.pdf). The content is
docs/hardware/datasheet_notes.json, checked and turned into sim/build/datasheets/ by `pixi run datasheets`
(pcb/datasheet_notes.py): edit the json, not this file.

The page has five tabs ("Compare": charts of our part against the normal options, json "charts", drawn here as SVG): "Why each part" (reason, calculation, datasheet quotes), "If a part is missing" (allowed range,
its source and local replacements: json "swaps"), "Temperature limits" (each limit next to
the heat map's hottest estimate) and "All PDFs". On the right, an interactive Components overview shows every subsystem
and clickable component chip before any quote is clicked; clicking a datasheet quote switches smoothly to the PDF page
viewer with the exact lines highlighted. /datasheets/#C_6VC (or #datasheets&C_6VC in the dashboard) opens one part.
The PDFs belong to their makers, so the public static copy (sim/export_static.py) sets "local": false: quotes stay, and
the links go to the maker's own PDF.

How to use: `from view_datasheets import DATASHEETS_HTML, read_datasheets, datasheet_file`.
"""
import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
INDEX = os.path.join(HERE, "build", "datasheets", "index.json")
PAGES = os.path.join(HERE, "build", "datasheets", "pages")
PDFS = os.path.join(HERE, "..", "docs", "datasheets")


def read_datasheets(local: bool = True) -> bytes:
    try:
        d = json.load(open(INDEX, encoding="utf-8"))
    except (OSError, ValueError):
        return b'{"missing": true}'
    d["local"] = local
    return json.dumps(d, ensure_ascii=False).encode("utf-8")


def datasheet_file(rel: str):
    """path and type of /datasheet-files/<rel>, or None"""
    m = re.fullmatch(r"(pages|pdf)/([a-z0-9-]+)\.(png|pdf)", rel)
    if not m or (m.group(1) == "pdf") != (m.group(3) == "pdf"):
        return None
    f = os.path.join(PDFS if m.group(1) == "pdf" else PAGES, f"{m.group(2)}.{m.group(3)}")
    return (f, "application/pdf" if m.group(3) == "pdf" else "image/png") if os.path.isfile(f) else None


DATASHEETS_HTML = r"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>RackLift5 datasheets and design decisions</title>
<style>
  :root { --bg:#090e18; --panel:#111927; --panel2:#152033; --edge:#223047; --edge2:#2f4261; --text:#e6edf5; --muted:#94a3b8; --dim:#6f83a0; --hi:#fbbf24; --link:#7dd3fc; --ok:#86efac; --warn:#fcd34d; --bad:#fda4af; }
  * { box-sizing: border-box; } html, body { height: 100%; }
  body { margin: 0; background: var(--bg); color: var(--text); font: 14px/1.55 -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; display: flex; flex-direction: column; }
  header { display: flex; flex-wrap: wrap; gap: 8px 14px; align-items: center; padding: 9px 18px; background: #0d1422; border-bottom: 1px solid var(--edge); }
  h1 { font-size: 14.5px; font-weight: 700; margin: 0; letter-spacing: -.01em; } button, input { font: inherit; color: inherit; }
  .tabs { display: flex; gap: 3px; background: #0a101b; border: 1px solid var(--edge); border-radius: 9px; padding: 2px; }
  .tabs button { background: none; border: 0; border-radius: 6px; padding: 4px 11px; color: var(--muted); cursor: pointer; font-size: 13px; transition: background .12s, color .12s; }
  .tabs button:hover { color: #fff; } .tabs button[aria-selected=true] { background: #1d2c44; color: #fff; font-weight: 600; }
  #find { margin-left: auto; width: 250px; max-width: 100%; background: #090f1b; border: 1px solid var(--edge2); border-radius: 8px; padding: 5px 11px; font-size: 13px; }
  #find::placeholder { color: var(--dim); }
  :focus-visible { outline: 2px solid var(--link); outline-offset: 1px; }
  main { flex: 1; min-height: 0; display: grid; grid-template-columns: minmax(420px, 1.12fr) minmax(360px, 0.98fr); }
  #left { overflow: auto; padding: 0 20px 64px; scroll-behavior: smooth; }
  #right { overflow: hidden; border-left: 1px solid var(--edge); background: #0c1320; display: flex; flex-direction: column; }
  main.wide { grid-template-columns: minmax(0, 1fr); } main.wide #right { display: none; }
  main.wide #left > .inner { max-width: 1120px; margin: 0 auto; }
  .sticky-top { position: sticky; top: 0; z-index: 5; background: rgba(9, 14, 24, .94); backdrop-filter: blur(8px); padding: 12px 0 10px; border-bottom: 1px solid #182336; margin-bottom: 6px; }
  .intro { color: var(--muted); margin: 0 0 8px; font-size: 13px; line-height: 1.5; max-width: 72ch; }
  .jump { display: flex; flex-wrap: nowrap; gap: 6px; overflow-x: auto; padding-bottom: 3px; scrollbar-width: thin; }
  .jump button { flex: none; background: var(--panel); border: 1px solid var(--edge); border-radius: 99px; padding: 3px 11px; font-size: 12px; color: var(--muted); cursor: pointer; white-space: nowrap; transition: border-color .12s, color .12s, background .12s; }
  .jump button:hover { color: #fff; border-color: var(--edge2); background: var(--panel2); }
  .grp-hdr { display: flex; align-items: baseline; justify-content: space-between; gap: 12px; margin: 22px 0 2px; padding-bottom: 4px; border-bottom: 1px solid #1a263a; scroll-margin-top: 96px; }
  .grp-hdr h2 { font-size: 15.5px; margin: 0; color: #f8fafc; }
  .grp-hdr small { color: var(--dim); font-size: 12px; white-space: nowrap; }
  .item { background: var(--panel); border: 1px solid var(--edge); border-left: 3px solid #2b3f5e; border-radius: 10px; padding: 13px 15px; margin: 0 0 11px; transition: border-color .15s, background .15s; scroll-margin-top: 96px; }
  .item:hover { border-color: var(--edge2); }
  .item.aim { border-color: var(--hi); border-left-color: var(--hi); background: #161d2b; }
  .item h3 { font-size: 14.5px; margin: 0; display: flex; flex-wrap: wrap; gap: 4px 10px; align-items: baseline; color: #f8fafc; }
  .item p { margin: 7px 0 0; max-width: 72ch; font-size: 13.5px; line-height: 1.56; color: #dbe4f0; }
  .refs { font: 600 12px/1.5 ui-monospace, Menlo, monospace; color: var(--link); margin-top: 2px; }
  .refs .val { font-weight: 400; color: var(--muted); margin-left: 6px; }
  .basis { margin-left: auto; font-size: 11px; font-weight: 500; color: var(--dim); white-space: nowrap; background: #0e1624; border: 1px solid #1e2c42; border-radius: 99px; padding: 1px 8px; }
  .basis.own { color: #fdba74; border-color: #4f3319; background: #1f170f; }
  .calc { margin: 9px 0 0; width: 100%; max-width: 640px; border-collapse: collapse; font-size: 12.5px; background: #0d1422; border: 1px solid #1e2b40; border-radius: 7px; overflow: hidden; }
  .calc td { padding: 4px 10px; border-bottom: 1px solid #182336; vertical-align: top; }
  .calc tr:last-child td { border-bottom: 0; }
  .calc .e { font-family: ui-monospace, Menlo, monospace; font-size: 11.5px; color: var(--dim); }
  .calc b { white-space: nowrap; color: #f8fafc; font-variant-numeric: tabular-nums; }
  .note { color: #fcd9a0; background: #211a0e; border: 1px solid #4d3917; border-radius: 7px; padding: 6px 10px; font-size: 12.5px; }
  .note::before { content: "⚠ "; font-weight: 700; color: var(--hi); }
  .qs { margin-top: 9px; display: flex; flex-direction: column; gap: 5px; }
  .q { display: block; width: 100%; text-align: left; text-decoration: none; background: #0d1626; border: 1px solid #22324c; border-radius: 7px; padding: 6px 10px; cursor: pointer; color: var(--text); font-size: 12.5px; line-height: 1.4; transition: border-color .12s, background .12s; }
  .q:hover { border-color: #4e6b96; background: #122036; } .q.on { border-color: var(--hi); background: #241f10; } .q small { display: block; color: var(--dim); font-size: 11px; margin-top: 1px; }
  .bar { display: flex; gap: 6px; align-items: center; padding: 8px 12px; border-bottom: 1px solid var(--edge); background: #0f1625; font-size: 12.5px; }
  .rswitch { display: flex; gap: 2px; background: #0a101b; border: 1px solid var(--edge); border-radius: 7px; padding: 2px; }
  .rswitch button { background: none; border: 0; border-radius: 5px; padding: 3px 9px; font-size: 12px; color: var(--muted); cursor: pointer; }
  .rswitch button[aria-pressed=true] { background: #1d2c44; color: #fff; font-weight: 600; }
  .bar .t { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; color: var(--muted); padding: 0 4px; }
  .bar a, .bar button.act, .open { color: var(--link); background: none; border: 1px solid var(--edge2); border-radius: 7px; padding: 3px 9px; text-decoration: none; cursor: pointer; white-space: nowrap; font-size: 12px; }
  .bar a:hover, .bar button.act:hover, .open:hover { background: #152236; color: #fff; }
  #rbody { flex: 1; min-height: 0; display: flex; flex-direction: column; overflow: hidden; }
  #overview { flex: 1; overflow: auto; padding: 14px 16px 40px; }
  #overview .kpis { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 8px; margin-bottom: 14px; }
  .kpi { background: var(--panel); border: 1px solid var(--edge); border-radius: 9px; padding: 8px 10px; }
  .kpi b { display: block; font-size: 18px; line-height: 1.15; color: #fff; font-variant-numeric: tabular-nums; }
  .kpi span { display: block; font-size: 11px; color: var(--dim); margin-top: 2px; }
  .ov-hint { font-size: 12px; color: var(--muted); margin: 0 0 12px; }
  .ov-grp { margin-bottom: 14px; }
  .ov-grp h3 { font-size: 11.5px; text-transform: uppercase; letter-spacing: .06em; color: var(--muted); margin: 0 0 6px; display: flex; justify-content: space-between; }
  .ov-grp h3 span { color: var(--dim); font-weight: 500; text-transform: none; letter-spacing: 0; }
  .chips { display: grid; grid-template-columns: repeat(auto-fill, minmax(150px, 1fr)); gap: 6px; }
  .chip { display: flex; flex-direction: column; align-items: flex-start; text-align: left; background: var(--panel); border: 1px solid var(--edge); border-radius: 8px; padding: 6px 9px; cursor: pointer; transition: border-color .12s, background .12s; }
  .chip:hover { border-color: var(--link); background: var(--panel2); }
  .chip.on { border-color: var(--hi); background: #221d10; }
  .chip .ctop { display: flex; width: 100%; align-items: center; gap: 6px; }
  .chip .dot { width: 7px; height: 7px; border-radius: 99px; flex: none; }
  .chip .dot.easy { background: var(--ok); } .chip .dot.close { background: var(--warn); } .chip .dot.exact { background: var(--bad); }
  .chip b { font: 600 12px/1.25 ui-monospace, Menlo, monospace; color: var(--link); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .chip .cn { font-size: 11.5px; color: #dbe4f0; margin-top: 2px; line-height: 1.25; display: -webkit-box; -webkit-line-clamp: 1; -webkit-box-orient: vertical; overflow: hidden; }
  .chip .cv { font-size: 10.5px; color: var(--dim); margin-top: 1px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; max-width: 100%; }
  #sheet { flex: 1; overflow: auto; padding: 12px; display: none; }
  #right.pdf-mode #overview { display: none; }
  #right.pdf-mode #sheet { display: block; }
  #right:not(.pdf-mode) #zoom, #right:not(.pdf-mode) #open { display: none; }
  #paper { position: relative; margin: 0 auto; width: 100%; max-width: 1100px; background: #fff; box-shadow: 0 10px 28px rgba(0,0,0,.45); } #paper.big { width: 170%; max-width: none; } #paper img { width: 100%; display: block; }
  .mark { position: absolute; background: #ffd400; mix-blend-mode: multiply; opacity: .55; border-radius: 2px; } .mark.fig { background: none; border: 3px solid #e11d48; opacity: 1; mix-blend-mode: normal; border-radius: 5px; }
  .hint { color: var(--muted); padding: 40px 24px; text-align: center; }
  .ease { font-size: 11px; font-weight: 600; border-radius: 99px; padding: 1px 8px; white-space: nowrap; } .ease.easy { background: #12351f; color: var(--ok); } .ease.close { background: #3a2a0c; color: var(--warn); } .ease.exact { background: #3d1620; color: var(--bad); }
  .rng { list-style: none; margin: 6px 0 0; padding: 0; } .rng li { display: flex; flex-wrap: wrap; gap: 0 10px; padding: 2px 0; font-size: 12.5px; } .rng b { white-space: nowrap; } .rng .f { color: var(--dim); font-size: 11.5px; } .rng .f.rule { color: #fdba74; }
  .chart { position: relative; margin: 10px 0 2px; } .chart svg { width: 100%; height: auto; display: block; overflow: visible; } .chart text { fill: #b4c0d2; font-size: 12px; } .chart .v { fill: #e2e8f0; font-weight: 600; } .chart .ax { fill: #8493ab; font-size: 11.5px; }
  .chart .halo { paint-order: stroke; stroke: #131b29; stroke-width: 5px; stroke-linejoin: round; } .chart .grid { stroke: #22304a; stroke-width: 1; } .chart .lim { stroke: #b4c0d2; stroke-width: 1.5; stroke-dasharray: 6 4; } .chart .hit { fill: transparent; } .chart .hit:hover, .chart .hit:focus { fill: #ffffff0d; outline: none; }
  .key { display: flex; flex-wrap: wrap; gap: 4px 16px; font-size: 12.5px; color: #b4c0d2; margin-top: 8px; } .key i { display: inline-block; width: 16px; height: 3px; border-radius: 2px; vertical-align: 4px; margin-right: 6px; } .key i.sq { width: 10px; height: 10px; vertical-align: -1px; }
  #tip { position: fixed; z-index: 9; pointer-events: none; background: #0b1220; border: 1px solid #46608a; border-radius: 7px; padding: 5px 9px; font-size: 12.5px; display: none; max-width: 260px; } details { margin-top: 6px; font-size: 12.5px; color: var(--muted); } summary { cursor: pointer; }
  .try::before { content: "✓ "; font-weight: 700; color: var(--ok); } .avoid::before { content: "✕ "; font-weight: 700; color: var(--bad); }
  .swap { border-top: 1px dashed #25344d; margin-top: 10px; padding-top: 4px; }
  .ezs { display: flex; flex-wrap: wrap; gap: 6px; margin: 8px 0 4px; } .ezs button { cursor: pointer; border: 1px solid transparent; } .ezs button[aria-pressed=true] { border-color: #e2e8f0; }
  table.lim { width: 100%; border-collapse: collapse; margin-top: 6px; }
  .lim th { text-align: left; font-weight: 600; color: var(--muted); font-size: 12px; padding: 7px 10px 7px 0; border-bottom: 1px solid var(--edge); vertical-align: bottom; }
  .lim td { padding: 8px 10px 8px 0; border-bottom: 1px solid #182336; vertical-align: top; font-size: 13px; }
  .lim .n { text-align: right; white-space: nowrap; font-variant-numeric: tabular-nums; }
  .lim .bad { color: var(--bad); font-weight: 700; } .lim .near { color: var(--warn); }
  .lim tbody tr:not(.src) td { border-bottom: 0; padding-bottom: 2px; } .lim .src td { padding-top: 0; } .lim .qs { margin-top: 5px; }
  .doc-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(310px, 1fr)); gap: 8px; }
  .doc { background: var(--panel); border: 1px solid var(--edge); border-radius: 9px; padding: 9px 12px; display: flex; gap: 10px; align-items: center; }
  .doc > div { flex: 1; min-width: 0; font-size: 13px; } .doc small { color: var(--dim); display: block; font-size: 11.5px; margin-top: 1px; }
  .doc .acts { display: flex; gap: 5px; flex: none; }
  @media (max-width: 980px) { main { grid-template-columns: 1fr; grid-template-rows: 1.2fr 0.8fr; } #right { border-left: 0; border-top: 1px solid var(--edge); } #left { padding: 0 14px 36px; } main.wide { grid-template-rows: 1fr; } #overview .kpis { grid-template-columns: repeat(2, 1fr); } }
</style></head><body>
<header><h1>Datasheets &amp; design decisions</h1>
  <div class="tabs" role="tablist"><button role="tab" data-t="why">Why each part</button><button role="tab" data-t="compare">Compare</button><button role="tab" data-t="swaps">If a part is missing</button><button role="tab" data-t="limits">Temperature limits</button><button role="tab" data-t="docs">All PDFs</button></div>
  <input id="find" type="search" placeholder="Find a part, value or word (e.g. C_6VC)" aria-label="Find a part or word"></header>
<main><section id="left"></section><section id="right" aria-label="Components overview and datasheet page"><div class="bar"><div class="rswitch"><button id="r-ov" aria-pressed="true">Components</button><button id="r-pdf" aria-pressed="false">PDF page</button></div><span class="t" id="ttl"></span><button id="zoom" class="act">Zoom</button><a id="open" target="_blank" rel="noopener">Open PDF</a></div><div id="rbody"><div id="overview"></div><div id="sheet"><div class="hint">Click any datasheet quote on the left to open its PDF page here with the exact lines highlighted.</div></div></div></section></main>
<script type="module">
const $ = (s) => document.querySelector(s), esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => '&#' + c.charCodeAt(0) + ';');
const D = await (await fetch('/api/datasheets')).json();
const left = $('#left'), BASIS = { datasheet: 'PDF', calculated: '∑ calc', 'our choice': '★ choice' };
let tab = 'why', Q = [], big = false, rmode = 'ov', activeRef = '';
if (D.missing) { left.innerHTML = '<div class="hint">Not built yet. Run <code>pixi run datasheets</code>, then reload.</div>'; $('main').classList.add('wide'); throw new Error('no datasheet index'); }
const doc = Object.fromEntries(D.docs.map((d) => [d.id, d]));
const pdf = (id, p) => (D.local ? `/datasheet-files/pdf/${id}.pdf` : doc[id].url) + (p ? '#page=' + p : '');
if (!D.local) $('main').classList.add('wide');
function setRightMode(m) {
  rmode = m;
  $('#right').classList.toggle('pdf-mode', m === 'pdf');
  $('#r-ov').setAttribute('aria-pressed', String(m === 'ov'));
  $('#r-pdf').setAttribute('aria-pressed', String(m === 'pdf'));
}
function quote(q) {
  const i = Q.push(q) - 1, src = `${esc(doc[q.doc].title)} · p.${q.page}${q.fig ? ' [fig]' : ''}`, words = q.fig || q.label ? esc(q.show) : '“' + esc(q.show) + '”';
  return D.local ? `<button class="q" data-q="${i}">${words}<small>${src}</small></button>` : `<a class="q" href="${esc(pdf(q.doc, q.page))}" target="_blank" rel="noopener">${words}<small>${src}</small></a>`;
}
const EASE = { easy: '● easy', close: '● range', exact: '● exact' }, FROM = { datasheet: 'PDF', calculated: '∑ calc', standard: 'std', rule: 'rule' };
const range = (o) => { const u = o.unit ? ' ' + o.unit : ''; return o.min === o.max ? `= ${o.min}${u}` : o.min == null ? `≤ ${o.max}${u}` : o.max == null ? `≥ ${o.min}${u}` : `${o.min} … ${o.max}${u}`; };
const swapBody = (w, qs) => (w.ok.length ? '<ul class="rng">' + w.ok.map((o) => `<li><span>${esc(o.what)}</span><b>${esc(range(o))}</b><span class="f ${o.from}">${FROM[o.from]}</span></li>`).join('') + '</ul>' : '') +
  (w.need ? `<p>${esc(w.need)}</p>` : '') + `<p class="try">${esc(w.try)}</p>` + (w.avoid ? `<p class="avoid">${esc(w.avoid)}</p>` : '') +
  (qs ? ((a) => a.length ? '<div class="qs">' + a.map(quote).join('') + '</div>' : '')([...w.ok.filter((o) => o.q).map((o) => o.q), ...(w.q || [])].filter((q, i, a) => a.findIndex((p) => p.doc === q.doc && p.page === q.page && p.show === q.show) === i)) : '');
function renderOverview(f) {
  const allItems = D.groups.flatMap((g) => g.items);
  const nEasy = allItems.filter((i) => i.swap.ease === 'easy').length;
  const nExact = allItems.filter((i) => i.swap.ease === 'exact').length;
  const hit = (i) => !f || (i.refs.join(' ') + ' ' + i.refs.map((r) => D.parts[r]).join(' ') + ' ' + i.title + ' ' + i.why).toLowerCase().includes(f);
  const gs = D.groups.map((g) => ({ ...g, items: g.items.filter(hit) })).filter((g) => g.items.length);
  $('#overview').innerHTML =
    `<div class="kpis">
      <div class="kpi"><b>${Object.keys(D.parts).length}</b><span>Parts</span></div>
      <div class="kpi"><b>${D.groups.length}</b><span>Groups</span></div>
      <div class="kpi"><b>${D.docs.length}</b><span>PDFs</span></div>
      <div class="kpi"><b>${nEasy}<small style="font-size:12px;color:var(--dim);font-weight:500"> / ${nExact}!</small></b><span>Easy / exact</span></div>
    </div>
    <p class="ov-hint">Click chip → jump · <span style="color:var(--ok)">● easy</span> · <span style="color:var(--warn)">● range</span> · <span style="color:var(--bad)">● exact</span></p>` +
    (gs.map((g) => `<div class="ov-grp"><h3>${esc(g.title)}<span>${g.items.reduce((a, x) => a + x.refs.length, 0)} parts</span></h3><div class="chips">` +
      g.items.map((i) => {
        const r0 = i.refs[0], vals = [...new Set(i.refs.map((r) => D.parts[r]))].join(', ');
        const lbl = i.refs.length > 1 ? `${r0} +${i.refs.length - 1}` : r0;
        const on = activeRef && i.refs.includes(activeRef) ? ' on' : '';
        return `<button class="chip${on}" data-jump-ref="${esc(r0)}"><div class="ctop"><span class="dot ${i.swap.ease}"></span><b>${esc(lbl)}</b></div><span class="cn">${esc(i.title)}</span><span class="cv">${esc(vals)}</span></button>`;
      }).join('') + `</div></div>`).join('') || '<div class="hint">No matching components.</div>');
}
let ease = '';
function swaps(f) {
  const hit = (i) => (!ease || i.swap.ease === ease) && (!f || (i.refs.join(' ') + ' ' + i.refs.map((r) => D.parts[r]).join(' ') + ' ' + i.title + ' ' + i.swap.try + ' ' + (i.swap.need || '')).toLowerCase().includes(f));
  const gs = D.groups.map((g) => ({ ...g, items: g.items.filter(hit) })).filter((g) => g.items.length);
  return `<div class="inner"><div class="sticky-top"><p class="intro">Local swap guide · check pinout before soldering · <span style="color:var(--ok)">✓ ok</span> · <span style="color:var(--bad)">✕ avoid</span></p>` +
    '<div class="ezs">' + Object.entries(EASE).map(([k, t]) => `<button class="ease ${k}" data-ease="${k}" aria-pressed="${ease === k}">${t} (${D.groups.flatMap((g) => g.items).filter((i) => i.swap.ease === k).length})</button>`).join('') + '</div></div>' +
    (f || ease ? '' : D.swap_rules.map((r) => `<article class="item"><h3>${esc(r.title)}</h3><p>${esc(r.text)}</p>${r.quotes.length ? '<div class="qs">' + r.quotes.map(quote).join('') + '</div>' : ''}</article>`).join('')) +
    (gs.map((g) => `<div class="grp-hdr"><h2>${esc(g.title)}</h2><small>${g.items.length} groups</small></div>` + g.items.map((i) => { const vals = [...new Set(i.refs.map((r) => D.parts[r]))].join(', '), box = [...new Set(i.refs.map((r) => D.cases[r].split('_')[0] === 'CP' ? 'electrolytic 8 x 10 mm' : (D.cases[r].match(/^[CRL]+(?:ED)?_(0805|1206)/) || [])[1]).filter(Boolean))].join(', ');
      return `<article class="item" data-refs=" ${i.refs.join(' ')} "><h3>${esc(i.title)}<span class="ease ${i.swap.ease}" style="margin-left:auto">${EASE[i.swap.ease]}</span></h3><div class="refs">${esc(i.refs.join(' '))}<span class="val">${esc(vals)}${box ? ' · ' + box : ''} · ${i.refs.length}×</span></div>${swapBody(i.swap, true)}</article>`; }).join('')).join('') || '<div class="hint">Nothing matches.</div>') + '</div>';
}
// ---- Compare tab: small SVG charts from D.charts (bar / range / line)
const BLUE = '#338ced', OTHER = ['#e76624', '#00a888'], GREY = '#64748b', r3 = (v) => +(+v).toPrecision(3);
const ticks = ([a, b], n = 5) => { const raw = (b - a) / n, m = 10 ** Math.floor(Math.log10(raw)), s = [1, 2, 2.5, 5, 10].map((k) => k * m).find((k) => k >= raw), o = []; for (let v = Math.ceil(a / s - 1e-9) * s; v <= b + 1e-9; v += s) o.push(r3(v)); return o; };
function barChart(c) {
  const W = 620, L = 165, R = 60, row = 34, top = c.refsx ? 14 + 15 * c.refsx.length : 8, H = top + c.bars.length * row + 40, X = (v) => L + (v - c.x[0]) / (c.x[1] - c.x[0]) * (W - L - R), end = top + c.bars.length * row;
  let s = ticks(c.x).map((t) => `<line class="grid" x1="${X(t)}" x2="${X(t)}" y1="${top}" y2="${end}"/><text class="ax" x="${X(t)}" y="${end + 15}" text-anchor="middle">${t}</text>`).join('');
  let over = ''; const base = Math.max(c.x[0], 0), text = (b) => b.lo == null ? `${r3(b.hi)} ${c.unit}` : c.id === 'cap-temp' ? (b.hi === -b.lo ? `±${b.hi} %` : `${b.lo} / +${b.hi} %`) : `${r3(b.lo)} to ${r3(b.hi)} ${c.unit}`;
  c.bars.forEach((b, i) => { const y = top + i * row, a = X(b.lo ?? base), z = X(b.hi), w = Math.max(3, z - a), left = b.lo == null, h = 18, r = Math.min(4, w / 2), col = b.ours ? BLUE : GREY;
    const d = left ? `M${a},${y + 8}h${w - r}q${r},0 ${r},${r}v${h - 2 * r}q0,${r} ${-r},${r}h${r - w}z` : `M${a + r},${y + 8}h${w - 2 * r}q${r},0 ${r},${r}v${h - 2 * r}q0,${r} ${-r},${r}h${2 * r - w}q${-r},0 ${-r},${-r}v${2 * r - h}q0,${-r} ${r},${-r}z`;
    const label = left ? text(b) : '';
    s += `<text x="${L - 10}" y="${y + 21}" text-anchor="end" ${b.ours ? 'class="v"' : ''}>${esc(b.name)}</text><path d="${d}" fill="${col}"/><rect class="hit" tabindex="0" x="0" y="${y}" width="${W}" height="${row}" data-tip="${esc(b.name)}: ${esc(text(b))}${b.note ? ', ' + esc(b.note) : ''}${b.ours ? ' (ours)' : ''}"/>`; if (label) over += `<text class="v halo" pointer-events="none" x="${z + 7}" y="${y + 21}">${esc(label)}</text>`; });
  (c.refsx || []).forEach((r, i) => { const flip = X(r.at) > W - 170; s += `<line class="lim" pointer-events="none" x1="${X(r.at)}" x2="${X(r.at)}" y1="${11 + 15 * i}" y2="${end}"/><text x="${X(r.at) + (flip ? -6 : 6)}" y="${14 + 15 * i}" text-anchor="${flip ? 'end' : 'start'}">${esc(r.name)}</text>`; });
  s += over + `<text class="ax" x="${(L + W - R) / 2}" y="${H - 5}" text-anchor="middle">${esc(c.xlabel)} (${esc(c.unit)})</text>`;
  return `<div class="key"><span><i class="sq" style="background:${BLUE}"></i>ours</span><span><i class="sq" style="background:${GREY}"></i>other options</span></div><div class="chart"><svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(c.title)}">${s}</svg></div>` +
    table(['', c.xlabel, ''], c.bars.map((b) => [b.name + (b.ours ? ' (ours)' : ''), text(b), b.note || '']).concat((c.refsx || []).map((r) => [r.name, r.at + ' ' + c.unit, 'limit line'])));
}
const at = (l, x) => { const p = l.pts; let k = p.findIndex((q) => q[0] >= x); if (k <= 0) return p[k < 0 ? p.length - 1 : 0][1]; const [a, b] = [p[k - 1], p[k]]; return a[1] + (b[1] - a[1]) * (x - a[0]) / (b[0] - a[0]); };
const table = (h, rows) => `<details><summary>Show as a table</summary><table class="rat"><thead><tr>${h.map((t) => `<th>${esc(t)}</th>`).join('')}</tr></thead><tbody>${rows.map((r) => '<tr>' + r.map((t, i) => i ? `<td>${esc(t)}</td>` : `<th>${esc(t)}</th>`).join('') + '</tr>').join('')}</tbody></table></details>`;
function lineChart(c, n) {
  const W = 620, H = 290, L = 44, R = 18, T = 12, B = 42, X = (v) => L + (v - c.x[0]) / (c.x[1] - c.x[0]) * (W - L - R), Y = (v) => H - B - (v - c.y[0]) / (c.y[1] - c.y[0]) * (H - T - B);
  let s = ticks(c.y).map((t) => `<line class="grid" x1="${L}" x2="${W - R}" y1="${Y(t)}" y2="${Y(t)}"/><text class="ax" x="${L - 7}" y="${Y(t) + 4}" text-anchor="end">${t}</text>`).join('') + ticks(c.x, 6).map((t) => `<text class="ax" x="${X(t)}" y="${H - B + 16}" text-anchor="middle">${t}</text>`).join('');
  (c.refsy || []).forEach((r) => { s += `<line class="lim" x1="${L}" x2="${W - R}" y1="${Y(r.at)}" y2="${Y(r.at)}"/>`; });
  let o = 0; const cols = c.lines.map((l) => l.ours ? BLUE : OTHER[o++]);
  c.lines.forEach((l, i) => { s += `<path d="M${l.pts.map((p) => X(p[0]).toFixed(1) + ',' + Y(p[1]).toFixed(1)).join('L')}" fill="none" stroke="${cols[i]}" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/>`; });
  c.lines.forEach((l, i) => { if (l.at != null) { const v = at(l, l.at); s += `<circle cx="${X(l.at)}" cy="${Y(v)}" r="5" fill="${cols[i]}" stroke="#131b29" stroke-width="2"/><text class="v halo" x="${X(l.at) + 9}" y="${Y(v) - 9}">ours: ${l.at} ${esc(c.xunit)}, ${r3(v)} ${esc(c.unit)}</text>`; } });
  (c.refsy || []).forEach((r) => { s += `<text class="halo" x="${W - R}" y="${Y(r.at) + (r.below ? 15 : -6)}" text-anchor="end">${esc(r.name)}</text>`; });
  s += `<text class="ax" x="${(L + W - R) / 2}" y="${H - 6}" text-anchor="middle">${esc(c.xlabel)} (${esc(c.xunit)})</text><line class="cross" y1="${T}" y2="${H - B}" stroke="#8493ab" visibility="hidden"/><rect class="hit" data-line="${n}" x="${L}" y="${T}" width="${W - L - R}" height="${H - T - B}"/>`;
  const xs = ticks(c.x, 6);
  return `<div class="key">${c.lines.map((l, i) => `<span><i style="background:${cols[i]}"></i>${esc(l.name)}${l.ours && l.at == null ? ' (ours)' : ''}</span>`).join('')}</div><div class="chart"><svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(c.title)}">${s}</svg></div>` +
    table([`${c.xlabel} (${c.xunit})`, ...c.lines.map((l) => `${l.name} (${c.unit})`)], xs.map((x) => [x, ...c.lines.map((l) => r3(at(l, x)))]).concat((c.refsy || []).map((r) => [r.name, r.at + ' ' + c.unit, ...c.lines.slice(1).map(() => '')])));
}
function compare(f) {
  const cs = D.charts.filter((c) => !f || (c.title + ' ' + c.refs.join(' ') + ' ' + c.why + ' ' + (c.bars || c.lines).map((b) => b.name).join(' ')).toLowerCase().includes(f)), gs = [...new Set(cs.map((c) => c.group))];
  return '<p class="intro">Our part next to the normal options, drawn from the numbers in the datasheets. Point at a chart to read the values. Small parts such as pull-up resistors have no chart: for them any part in the allowed range is equally good.</p>' +
    (gs.map((g) => `<h2>${esc(g)}</h2>` + cs.filter((c) => c.group === g).map((c) => `<article class="item" data-chart="${c.id}"><h3>${esc(c.title)}</h3><div class="refs">${esc(c.refs.join(' '))}</div>${c.kind === 'line' ? lineChart(c, D.charts.indexOf(c)) : barChart(c)}<p>${esc(c.why)}</p>${c.note ? `<p class="note">${esc(c.note)}</p>` : ''}<div class="qs">${(c.q || []).map(quote).join('')}${c.web ? `<a class="q" href="${esc(c.web.url)}" target="_blank" rel="noopener">${esc(c.web.name)}<small>opens the web page</small></a>` : ''}</div></article>`).join('')).join('') || '<div class="hint">Nothing matches.</div>');
}
const tip = document.body.appendChild(Object.assign(document.createElement('div'), { id: 'tip' }));
const place = (x, y) => { tip.style.display = 'block'; tip.style.left = Math.min(x + 14, innerWidth - tip.offsetWidth - 8) + 'px'; tip.style.top = Math.max(8, y - tip.offsetHeight - 10) + 'px'; };
left.addEventListener('pointermove', (e) => { const h = e.target.closest('.hit'); document.querySelectorAll('.cross').forEach((c) => c.setAttribute('visibility', 'hidden')); if (!h) { tip.style.display = 'none'; return; }
  if (h.dataset.tip) tip.textContent = h.dataset.tip;
  else { const c = D.charts[+h.dataset.line], b = h.getBoundingClientRect(), t = Math.min(1, Math.max(0, (e.clientX - b.left) / b.width)), x = c.x[0] + t * (c.x[1] - c.x[0]), k = h.parentNode.querySelector('.cross'), px = +h.getAttribute('x') + t * +h.getAttribute('width');
    k.setAttribute('x1', px); k.setAttribute('x2', px); k.setAttribute('visibility', 'visible'); tip.innerHTML = `<b>${r3(x)} ${esc(c.xunit)}</b>` + c.lines.map((l) => `<br>${esc(l.name)}: ${r3(at(l, x))} ${esc(c.unit)}`).join('') + (c.refsy || []).map((r) => `<br>${esc(r.name)}`).join(''); }
  place(e.clientX, e.clientY); });
left.addEventListener('pointerleave', () => { tip.style.display = 'none'; });
left.addEventListener('focusin', (e) => { if (e.target.dataset?.tip) { tip.textContent = e.target.dataset.tip; const b = e.target.getBoundingClientRect(); place(b.left + 160, b.top); } });
left.addEventListener('focusout', () => { tip.style.display = 'none'; });
const num = (v) => Math.abs(v) >= 100 ? v.toFixed(0) : String(+v.toPrecision(3));
const nice = (e) => esc(e.replace(/\*\*2/g, '²').replace(/\*/g, '·').replace(/par\(([^,]+),([^)]+)\)/g, '($1 ∥ $2)').replace(/e3\b/g, 'k'));
function item(i) {
  const vals = [...new Set(i.refs.map((r) => D.parts[r]))].join(', ');
  return `<article class="item" data-refs=" ${i.refs.join(' ')} "><h3>${esc(i.title)}<span class="basis ${i.basis === 'our choice' ? 'own' : ''}">${BASIS[i.basis]}</span></h3>
    <div class="refs">${esc(i.refs.join(' '))}<span class="val">${esc(vals)}</span></div><p>${esc(i.why)}</p>` +
    (i.calc ? '<table class="calc">' + i.calc.map((c) => `<tr><td>${esc(c.what)}</td><td class="e">${nice(c.expr)}</td><td><b>= ${num(c.is)} ${esc(c.unit)}</b></td></tr>`).join('') + '</table>' : '') +
    (i.note ? `<p class="note">${esc(i.note)}</p>` : '') + (i.quotes.length ? '<div class="qs">' + i.quotes.map(quote).join('') + '</div>' : '') + `<div class="swap"><p><span class="ease ${i.swap.ease}">${EASE[i.swap.ease]}</span></p>${swapBody(i.swap, false)}</div></article>`;
}
function why(f) {
  const hit = (i) => !f || (i.refs.join(' ') + ' ' + i.refs.map((r) => D.parts[r]).join(' ') + ' ' + i.title + ' ' + i.why + ' ' + (i.note || '') + ' ' + i.quotes.map((q) => q.show).join(' ')).toLowerCase().includes(f);
  const gs = D.groups.map((g) => ({ ...g, items: g.items.filter(hit) })).filter((g) => g.items.length);
  return `<div class="inner">` + (f ? '' : `<div class="sticky-top"><p class="intro">REV ${esc(D.rev)} · ${Object.keys(D.parts).length} parts · PDF-verified quotes</p><div class="jump">` + gs.map((g) => `<button data-go="${g.id}">${esc(g.title)}</button>`).join('') + '</div></div>') +
    (gs.map((g) => `<div class="grp-hdr" id="g-${g.id}"><h2>${esc(g.title)}</h2><small>${g.items.reduce((a, x) => a + x.refs.length, 0)}×</small></div><p class="intro">${esc(g.intro)}</p>` + g.items.map((i) => item(i)).join('')).join('') || '<div class="hint">Nothing matches.</div>') + '</div>';
}
function limits(f) {
  const cols = (D.scenarios || []).filter((s) => ['normal', 'heavy', '6v4a', 'jam2'].includes(s.id)), name = { normal: 'Normal', heavy: '1× jam', '6v4a': '6 V @ 4 A', jam2: '2× jam' };
  const cell = (l, s) => { const t = l.temps?.[s.id]; if (!t) return '<td class="n">—</td>'; const m = l.limit - t[0]; return `<td class="n ${m < 0 ? 'bad' : m < 15 ? 'near' : ''}">${Math.round(t[0])}°${m < 0 ? ' ⚠' : ''}</td>`; };
  return `<div class="inner"><div class="sticky-top"><p class="intro">T<sub>amb</sub> = 25 °C · no heatsink · <span style="color:var(--bad)">T &gt; T<sub>max</sub></span> · <span style="color:var(--warn)">ΔT &lt; 15 °C</span></p></div>
    <table class="lim"><thead><tr><th>Part</th><th class="n">T<sub>max</sub></th>${cols.map((s) => `<th class="n">${name[s.id]}</th>`).join('')}</tr></thead><tbody>` +
    D.limits.filter((l) => !f || (l.name + ' ' + l.what).toLowerCase().includes(f)).map((l) => `<tr><td>${esc(l.name)}</td><td class="n"><b>${l.limit}°C</b></td>${cols.map((s) => cell(l, s)).join('')}</tr><tr class="src"><td colspan="${cols.length + 2}"><small style="color:var(--dim)">${esc(l.what)}</small><div class="qs">${l.quotes.map(quote).join('')}</div></td></tr>`).join('') + '</tbody></table></div>';
}
function docs(f) {
  const ds = D.docs.filter((d) => !f || (d.title + ' ' + d.maker + ' ' + d.id).toLowerCase().includes(f)), gs = [...new Set(ds.map((d) => d.group))];
  return `<div class="inner"><div class="sticky-top"><p class="intro">${D.docs.length} technical documents.${D.local ? ' PDFs are saved locally and open without internet.' : ' Links open the makers\' own PDFs.'}</p></div>` +
    gs.map((g) => `<div class="grp-hdr"><h2>${esc(g)}</h2><small>${ds.filter((d) => d.group === g).length} docs</small></div><div class="doc-grid">` + ds.filter((d) => d.group === g).map((d) => `<div class="doc"><div>${esc(d.title)}<small>${esc(d.maker)} · ${d.pages} pp · ${d.mb} MB</small></div><div class="acts"><a class="open" href="${esc(pdf(d.id))}" target="_blank" rel="noopener">Open</a>${D.local ? `<a class="open" href="${esc(d.url)}" target="_blank" rel="noopener">Web</a>` : ''}</div></div>`).join('') + `</div>`).join('') + '</div>';
}
function draw() {
  Q = []; const f = $('#find').value.trim().toLowerCase();
  left.innerHTML = { why, compare, swaps, limits, docs }[tab](f); left.scrollTop = 0;
  $('main').classList.toggle('wide', !D.local || tab === 'docs');
  document.querySelectorAll('.tabs button').forEach((b) => b.setAttribute('aria-selected', b.dataset.t === tab));
  if (D.local) renderOverview(f);
}
function focusRef(ref) {
  activeRef = ref;
  if (tab !== 'why' && tab !== 'swaps') { tab = 'why'; $('#find').value = ''; draw(); }
  document.querySelectorAll('.item').forEach((x) => x.classList.remove('aim'));
  const a = [...document.querySelectorAll('.item')].find((x) => (x.dataset.refs || '').includes(' ' + ref + ' '));
  if (a) { a.classList.add('aim'); a.scrollIntoView({ behavior: 'smooth', block: 'start' }); }
  renderOverview($('#find').value.trim().toLowerCase());
}
function show(i) {
  const q = Q[i]; document.querySelectorAll('.q').forEach((b) => b.classList.toggle('on', b.dataset.q === String(i)));
  setRightMode('pdf');
  $('#ttl').textContent = `${doc[q.doc].title}, p.${q.page}/${doc[q.doc].pages}`; $('#open').href = pdf(q.doc, q.page);
  $('#sheet').innerHTML = `<div id="paper" class="${big ? 'big' : ''}"><img alt="Page ${q.page} of ${esc(doc[q.doc].title)}" src="/datasheet-files/pages/${q.doc}-${q.page}.png">` +
    q.boxes.map((b) => { const p = q.fig ? 0 : .002; return `<div class="mark ${q.fig ? 'fig' : ''}" style="left:${(b[0] - p) * 100}%;top:${(b[1] - p) * 100}%;width:${(b[2] - b[0] + 2 * p) * 100}%;height:${(b[3] - b[1] + 2 * p) * 100}%"></div>`; }).join('') + '</div>';
  const img = $('#paper img'), go = () => { const m = $('.mark'), s = $('#sheet'); if (m) { s.scrollTop = m.offsetTop - s.clientHeight / 3; s.scrollLeft = big ? m.offsetLeft - 40 : 0; } };
  img.complete ? go() : img.onload = go;
}
let last = -1;
left.addEventListener('click', (e) => { const q = e.target.closest('[data-q]'), g = e.target.closest('[data-go]'); if (q) show(last = +q.dataset.q); const z = e.target.closest('[data-ease]'); if (z) { ease = ease === z.dataset.ease ? '' : z.dataset.ease; draw(); } if (g) $('#g-' + g.dataset.go).scrollIntoView({ behavior: 'smooth', block: 'start' }); });
$('#overview').addEventListener('click', (e) => { const c = e.target.closest('[data-jump-ref]'); if (c) focusRef(c.dataset.jumpRef); });
$('#r-ov').addEventListener('click', () => setRightMode('ov'));
$('#r-pdf').addEventListener('click', () => setRightMode('pdf'));
$('.tabs').addEventListener('click', (e) => { const b = e.target.closest('button'); if (b) { tab = b.dataset.t; draw(); } });
$('#find').addEventListener('input', draw);
$('#zoom').addEventListener('click', () => { big = !big; $('#zoom').textContent = big ? 'Fit' : 'Zoom'; if (last >= 0) show(last); });
function fromHash() {
  const r = decodeURIComponent(location.hash.slice(1)); if (['why', 'compare', 'swaps', 'limits', 'docs'].includes(r)) { tab = r; return draw(); }
  if (!r) return; tab = 'why'; $('#find').value = ''; draw();
  const a = [...document.querySelectorAll('.item')].find((x) => (x.dataset.refs || '').includes(' ' + r + ' '));
  if (a) { activeRef = r; a.classList.add('aim'); a.scrollIntoView({ block: 'start' }); const q = a.querySelector('[data-q]'); if (q) show(last = +q.dataset.q); renderOverview(''); }
}
addEventListener('hashchange', fromHash); draw(); fromHash();
</script></body></html>
"""
