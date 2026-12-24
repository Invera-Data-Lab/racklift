"""Dashboard Datasheets page: every technical PDF used for the body board, and why each part, value and limit was chosen.

What it is: one HTML page (DATASHEETS_HTML) served by sim/view_dashboard.py at /datasheets/, read_datasheets() behind
/api/datasheets and datasheet_file() behind /datasheet-files/ (pages/<doc>-<n>.png and pdf/<doc>.pdf). The content is
docs/hardware/datasheet_notes.json, checked and turned into sim/build/datasheets/ by `pixi run datasheets`
(pcb/datasheet_notes.py): edit the json, not this file.

The page has three tabs: "Why each part" (reason, calculation, datasheet quotes), "Temperature limits" (each limit next to
the heat map's hottest estimate) and "All PDFs". A click on a quote shows that page with the exact lines marked.
/datasheets/#C_6VC (or #datasheets&C_6VC in the dashboard) opens one part.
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
  :root { --bg:#0b101b; --panel:#131b29; --edge:#24324a; --text:#e2e8f0; --muted:#94a3b8; --dim:#7487a3; --hi:#fbbf24; --link:#7dd3fc; }
  * { box-sizing: border-box; } html, body { height: 100%; }
  body { margin: 0; background: var(--bg); color: var(--text); font: 14px/1.5 -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; display: flex; flex-direction: column; }
  header { display: flex; flex-wrap: wrap; gap: 8px 16px; align-items: center; padding: 10px 18px; background: #0f1625; border-bottom: 1px solid var(--edge); }
  h1 { font-size: 15px; margin: 0; } button, input { font: inherit; color: inherit; }
  .tabs { display: flex; gap: 4px; } .tabs button { background: none; border: 1px solid transparent; border-radius: 7px; padding: 5px 11px; color: var(--muted); cursor: pointer; }
  .tabs button:hover { color: var(--text); } .tabs button[aria-selected=true] { background: #1c2940; border-color: #33445f; color: #fff; }
  #find { margin-left: auto; width: 250px; max-width: 100%; background: #0b1220; border: 1px solid #33445f; border-radius: 7px; padding: 5px 10px; }
  :focus-visible { outline: 2px solid var(--link); outline-offset: 1px; }
  main { flex: 1; min-height: 0; display: grid; grid-template-columns: minmax(380px, 1fr) minmax(0, 1.15fr); }
  #left { overflow: auto; padding: 14px 18px 60px; } #right { overflow: hidden; border-left: 1px solid var(--edge); background: #0d1422; display: flex; flex-direction: column; }
  main.wide { grid-template-columns: 1fr; } main.wide #right { display: none; }
  .jump { display: flex; flex-wrap: wrap; gap: 5px; margin-bottom: 14px; } .jump button { background: var(--panel); border: 1px solid var(--edge); border-radius: 99px; padding: 2px 10px; font-size: 12.5px; color: var(--muted); cursor: pointer; } .jump button:hover { color: #fff; }
  h2 { font-size: 16px; margin: 24px 0 2px; } .intro { color: var(--muted); margin: 0 0 10px; }
  .item { background: var(--panel); border: 1px solid var(--edge); border-radius: 10px; padding: 11px 14px; margin: 0 0 9px; }
  .item.aim { border-color: var(--hi); }
  .item h3 { font-size: 14.5px; margin: 0; display: flex; flex-wrap: wrap; gap: 3px 10px; align-items: baseline; } .item p { margin: 5px 0 0; }
  .refs { font: 12px/1.5 ui-monospace, Menlo, monospace; color: var(--link); } .basis { margin-left: auto; font-size: 11.5px; font-weight: 400; color: var(--dim); white-space: nowrap; }
  .basis.own { color: #fdba74; }
  .calc { margin: 7px 0 0; border-collapse: collapse; font-size: 13px; } .calc td { padding: 1px 12px 1px 0; vertical-align: top; } .calc .e { font-family: ui-monospace, Menlo, monospace; font-size: 11.5px; color: var(--dim); } .calc b { white-space: nowrap; }
  .note { color: #fcd9a0; } .note::before { content: "Watch: "; font-weight: 600; }
  .qs { margin-top: 8px; display: flex; flex-direction: column; gap: 4px; }
  .q { display: block; width: 100%; text-align: left; text-decoration: none; background: #0f1828; border: 1px solid #22304a; border-radius: 7px; padding: 5px 10px; cursor: pointer; color: var(--text); font-size: 13px; }
  .q:hover { border-color: #46608a; } .q.on { border-color: var(--hi); background: #241f10; } .q small { display: block; color: var(--dim); font-size: 11.5px; }
  .bar { display: flex; gap: 8px; align-items: center; padding: 8px 12px; border-bottom: 1px solid var(--edge); font-size: 13px; } .bar .t { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .bar a, .bar button, .open { color: var(--link); background: none; border: 1px solid #33445f; border-radius: 7px; padding: 3px 10px; text-decoration: none; cursor: pointer; white-space: nowrap; font-size: 12.5px; }
  #sheet { flex: 1; overflow: auto; padding: 12px; } #paper { position: relative; margin: 0 auto; width: 100%; max-width: 1100px; background: #fff; } #paper.big { width: 170%; max-width: none; } #paper img { width: 100%; display: block; }
  .mark { position: absolute; background: #ffd400; mix-blend-mode: multiply; opacity: .55; border-radius: 2px; } .mark.fig { background: none; border: 3px solid #e11d48; opacity: 1; mix-blend-mode: normal; border-radius: 5px; }
  .hint { color: var(--muted); padding: 40px 24px; text-align: center; }
  table.lim { width: 100%; border-collapse: collapse; } .lim th { text-align: left; font-weight: 600; color: var(--muted); font-size: 12.5px; padding: 6px 10px 6px 0; border-bottom: 1px solid var(--edge); vertical-align: bottom; } .lim td { padding: 7px 10px 7px 0; border-bottom: 1px solid #1a2538; vertical-align: top; } .lim .n { text-align: right; white-space: nowrap; font-variant-numeric: tabular-nums; }
  .lim .bad { color: #fda4af; font-weight: 700; } .lim .near { color: #fcd34d; } .lim tbody tr:not(.src) td { border-bottom: 0; padding-bottom: 0; } .lim .src td { padding-top: 0; } .lim .qs { margin-top: 5px; }
  .doc { max-width: 900px; display: flex; gap: 12px; align-items: baseline; border-bottom: 1px solid #1a2538; padding: 8px 0; } .doc > div { flex: 1; min-width: 0; } .doc small { color: var(--dim); display: block; }
  @media (max-width: 900px) { main { grid-template-columns: 1fr; grid-template-rows: 1fr 1fr; } #right { border-left: 0; border-top: 1px solid var(--edge); } #left { padding: 12px; } main.wide { grid-template-rows: 1fr; } }
</style></head><body>
<header><h1>Datasheets and design decisions</h1>
  <div class="tabs" role="tablist"><button role="tab" data-t="why">Why each part</button><button role="tab" data-t="limits">Temperature limits</button><button role="tab" data-t="docs">All PDFs</button></div>
  <input id="find" type="search" placeholder="Find a part or word, e.g. C_6VC" aria-label="Find a part or word"></header>
<main><section id="left"></section><section id="right" aria-label="Datasheet page"><div class="bar"><span class="t" id="ttl"></span><button id="zoom">Zoom</button><a id="open" target="_blank" rel="noopener">Open PDF</a></div><div id="sheet"><div class="hint">Click a datasheet line on the left. Its page opens here with the exact words marked.</div></div></section></main>
<script type="module">
const $ = (s) => document.querySelector(s), esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => '&#' + c.charCodeAt(0) + ';');
const D = await (await fetch('/api/datasheets')).json();
const left = $('#left'), BASIS = { datasheet: 'straight from the datasheet', calculated: 'calculated', 'our choice': 'our own choice' };
let tab = 'why', Q = [], big = false;
if (D.missing) { left.innerHTML = '<div class="hint">Not built yet. Run <code>pixi run datasheets</code>, then reload.</div>'; $('main').classList.add('wide'); throw new Error('no datasheet index'); }
const doc = Object.fromEntries(D.docs.map((d) => [d.id, d]));
const pdf = (id, p) => (D.local ? `/datasheet-files/pdf/${id}.pdf` : doc[id].url) + (p ? '#page=' + p : '');
if (!D.local) $('main').classList.add('wide');
function quote(q) {
  const i = Q.push(q) - 1, src = `${esc(doc[q.doc].title)}, page ${q.page}${q.fig ? ' (drawing)' : ''}`, words = q.fig || q.label ? esc(q.show) : '“' + esc(q.show) + '”';
  return D.local ? `<button class="q" data-q="${i}">${words}<small>${src}</small></button>` : `<a class="q" href="${esc(pdf(q.doc, q.page))}" target="_blank" rel="noopener">${words}<small>${src}</small></a>`;
}
const num = (v) => Math.abs(v) >= 100 ? v.toFixed(0) : String(+v.toPrecision(3));
const nice = (e) => esc(e.replace(/\*\*2/g, '²').replace(/\*/g, ' × ').replace(/par\(([^,]+),([^)]+)\)/g, '($1 ∥ $2)').replace(/e3\b/g, 'k'));
function item(i, words) {
  const vals = [...new Set(i.refs.map((r) => D.parts[r]))].join(', ');
  return `<article class="item" data-refs=" ${i.refs.join(' ')} "><h3>${esc(i.title)}<span class="basis ${i.basis === 'our choice' ? 'own' : ''}">${BASIS[i.basis]}</span></h3>
    <div class="refs">${esc(i.refs.join(' '))} <span style="color:var(--dim)">${esc(vals)}</span></div><p>${esc(i.why)}</p>` +
    (i.calc ? '<table class="calc">' + i.calc.map((c) => `<tr><td>${esc(c.what)}</td><td class="e">${nice(c.expr)}</td><td><b>${num(c.is)} ${esc(c.unit)}</b></td></tr>`).join('') + '</table>' : '') +
    (i.note ? `<p class="note">${esc(i.note)}</p>` : '') + (i.quotes.length ? '<div class="qs">' + i.quotes.map(quote).join('') + '</div>' : '') + '</article>';
}
function why(f) {
  const hit = (i) => !f || (i.refs.join(' ') + ' ' + i.refs.map((r) => D.parts[r]).join(' ') + ' ' + i.title + ' ' + i.why + ' ' + (i.note || '') + ' ' + i.quotes.map((q) => q.show).join(' ')).toLowerCase().includes(f);
  const gs = D.groups.map((g) => ({ ...g, items: g.items.filter(hit) })).filter((g) => g.items.length);
  return (f ? '' : `<p class="intro">Every part on the REV ${esc(D.rev)} body board (${Object.keys(D.parts).length} parts): what it does and why it has this value. Each datasheet line was checked against the real PDF.</p><div class="jump">` + gs.map((g) => `<button data-go="${g.id}">${esc(g.title)}</button>`).join('') + '</div>') +
    (gs.map((g) => `<h2 id="g-${g.id}">${esc(g.title)}</h2><p class="intro">${esc(g.intro)}</p>` + g.items.map((i) => item(i)).join('')).join('') || '<div class="hint">Nothing matches.</div>');
}
function limits(f) {
  const cols = (D.scenarios || []).filter((s) => ['normal', 'heavy', '6v4a', 'jam2'].includes(s.id)), name = { normal: 'Normal work', heavy: 'One servo jammed', '6v4a': '4 A on 6 V, non-stop', jam2: 'Both jammed, left on' };
  const cell = (l, s) => { const t = l.temps?.[s.id]; if (!t) return '<td class="n">-</td>'; const m = l.limit - t[0]; return `<td class="n ${m < 0 ? 'bad' : m < 15 ? 'near' : ''}">${Math.round(t[0])} °C${m < 0 ? ' over' : ''}</td>`; };
  return `<p class="intro">The hottest each part may get, from its datasheet, next to the estimated temperature after a long time in each situation (25 °C room, no heatsinks, no box; heat map on the PCB page). Red is over the limit, yellow is within 15 °C. A jam is only this hot if nothing stops it for many minutes: the software must cut it in seconds.</p>
    <table class="lim"><thead><tr><th>Part</th><th class="n">Limit</th>${cols.map((s) => `<th class="n">${name[s.id]}</th>`).join('')}</tr></thead><tbody>` +
    D.limits.filter((l) => !f || (l.name + ' ' + l.what).toLowerCase().includes(f)).map((l) => `<tr><td>${esc(l.name)}</td><td class="n"><b>${l.limit} °C</b></td>${cols.map((s) => cell(l, s)).join('')}</tr><tr class="src"><td colspan="${cols.length + 2}"><small style="color:var(--dim)">${esc(l.what)}</small><div class="qs">${l.quotes.map(quote).join('')}</div></td></tr>`).join('') + '</tbody></table>';
}
function docs(f) {
  const ds = D.docs.filter((d) => !f || (d.title + ' ' + d.maker + ' ' + d.id).toLowerCase().includes(f)), gs = [...new Set(ds.map((d) => d.group))];
  return `<p class="intro">${D.docs.length} documents.${D.local ? ' The PDFs are on this computer and open without internet.' : ' The links go to the makers\' own PDFs.'}</p>` +
    gs.map((g) => `<h2>${esc(g)}</h2>` + ds.filter((d) => d.group === g).map((d) => `<div class="doc"><div>${esc(d.title)}<small>${esc(d.maker)}, ${d.pages} pages, ${d.mb} MB</small></div><a class="open" href="${esc(pdf(d.id))}" target="_blank" rel="noopener">Open PDF</a>${D.local ? `<a class="open" href="${esc(d.url)}" target="_blank" rel="noopener">Maker's site</a>` : ''}</div>`).join('')).join('');
}
function draw() {
  Q = []; const f = $('#find').value.trim().toLowerCase();
  left.innerHTML = { why, limits, docs }[tab](f); left.scrollTop = 0;
  $('main').classList.toggle('wide', !D.local || tab === 'docs');
  document.querySelectorAll('.tabs button').forEach((b) => b.setAttribute('aria-selected', b.dataset.t === tab));
}
function show(i) {
  const q = Q[i]; document.querySelectorAll('.q').forEach((b) => b.classList.toggle('on', b.dataset.q === String(i)));
  $('#ttl').textContent = `${doc[q.doc].title}, page ${q.page} of ${doc[q.doc].pages}`; $('#open').href = pdf(q.doc, q.page);
  $('#sheet').innerHTML = `<div id="paper" class="${big ? 'big' : ''}"><img alt="Page ${q.page} of ${esc(doc[q.doc].title)}" src="/datasheet-files/pages/${q.doc}-${q.page}.png">` +
    q.boxes.map((b) => { const p = q.fig ? 0 : .002; return `<div class="mark ${q.fig ? 'fig' : ''}" style="left:${(b[0] - p) * 100}%;top:${(b[1] - p) * 100}%;width:${(b[2] - b[0] + 2 * p) * 100}%;height:${(b[3] - b[1] + 2 * p) * 100}%"></div>`; }).join('') + '</div>';
  const img = $('#paper img'), go = () => { const m = $('.mark'), s = $('#sheet'); s.scrollTop = m.offsetTop - s.clientHeight / 3; s.scrollLeft = big ? m.offsetLeft - 40 : 0; };
  img.complete ? go() : img.onload = go;
}
let last = -1;
left.addEventListener('click', (e) => { const q = e.target.closest('[data-q]'), g = e.target.closest('[data-go]'); if (q) show(last = +q.dataset.q); if (g) $('#g-' + g.dataset.go).scrollIntoView({ behavior: 'smooth' }); });
$('.tabs').addEventListener('click', (e) => { const b = e.target.closest('button'); if (b) { tab = b.dataset.t; draw(); } });
$('#find').addEventListener('input', draw);
$('#zoom').addEventListener('click', () => { big = !big; $('#zoom').textContent = big ? 'Fit' : 'Zoom'; if (last >= 0) show(last); });
function fromHash() {
  const r = decodeURIComponent(location.hash.slice(1)); if (['why', 'limits', 'docs'].includes(r)) { tab = r; return draw(); }
  if (!r) return; tab = 'why'; $('#find').value = ''; draw();
  const a = [...document.querySelectorAll('.item')].find((x) => x.dataset.refs.includes(' ' + r + ' '));
  if (a) { a.classList.add('aim'); a.scrollIntoView({ block: 'start' }); const q = a.querySelector('[data-q]'); if (q) show(last = +q.dataset.q); }
}
addEventListener('hashchange', fromHash); draw(); fromHash();
</script></body></html>
"""
