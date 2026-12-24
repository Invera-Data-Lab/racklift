"""Dashboard DIAGNOSTICS page: the robot's diagnostic report, like a dealer diagnostic tool.

What it is: one HTML page (DIAG_HTML) served by sim/view_dashboard.py at /diagnostics/, plus read_report() behind
/api/diag. The page polls /api/diag every 1.5 s and redraws when the report changes.

What it expects: a report in the "racklift5.diag/1" schema (sim3d/src/control/diag.hpp report_json) at
sim/build/diag/report.json. Today the C++ sim writes it (`make diag`, or `make sim` with the DIAG tab); the real robot
will send the same JSON over USB / Wi-Fi (docs/plans/calibration-diagnostics.md). A "sim" block, when present, adds the
simulated robot's true assembly next to what CALIBRATE found.

How to use: `from view_diagnostics import DIAG_HTML, read_report`; read_report() returns (bytes, found).
"""
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
REPORT_PATH = os.path.join(HERE, "build", "diag", "report.json")


def read_report() -> tuple[bytes, bool]:
    """The latest report as JSON bytes, or a {"missing": ...} stub when no robot has reported yet."""
    try:
        with open(REPORT_PATH, "rb") as f:
            data = f.read()
        json.loads(data)                                   # never hand the page half a file
        st = os.stat(REPORT_PATH)
        wrapped = b'{"file_mtime": ' + str(int(st.st_mtime)).encode() + b', "report": ' + data + b"}"
        return wrapped, True
    except (OSError, ValueError):
        msg = {"missing": True, "path": os.path.relpath(REPORT_PATH, os.path.join(HERE, ".."))}
        return json.dumps(msg).encode("utf-8"), False


DIAG_HTML = r"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"/><title>RackLift5 - Diagnostics</title>
<style>
  :root{--bg:#0f141b;--panel:#171d26;--edge:#2a3340;--text:#dde3ea;--muted:#8a96a6;--dim:#5b6676;
        --ok:#34a853;--warn:#e8a317;--bad:#d93025;--sel:#4285f4}
  *{box-sizing:border-box} body{margin:0;background:var(--bg);color:var(--text);font:13px/1.45 "IBM Plex Sans",system-ui,sans-serif}
  header{display:flex;align-items:center;gap:16px;padding:14px 20px;border-bottom:1px solid var(--edge);background:var(--panel)}
  h1{font-size:17px;letter-spacing:.12em;margin:0} .sub{color:var(--muted);font-size:12px}
  .state{margin-left:auto;display:flex;align-items:center;gap:8px;font-weight:700;letter-spacing:.1em}
  .lamp{width:12px;height:12px;border-radius:50%;background:var(--dim);display:inline-block}
  .lamp.ok{background:var(--ok)} .lamp.warn{background:var(--warn)} .lamp.bad{background:var(--bad)}
  main{display:grid;grid-template-columns:repeat(auto-fit,minmax(420px,1fr));gap:14px;padding:16px 20px}
  section{background:var(--panel);border:1px solid var(--edge);border-radius:6px;padding:12px 14px}
  section.wide{grid-column:1/-1}
  h2{font-size:11px;letter-spacing:.14em;color:var(--muted);margin:0 0 8px;display:flex;gap:8px;align-items:center}
  table{width:100%;border-collapse:collapse} td,th{padding:4px 6px;border-bottom:1px solid #212935;vertical-align:top;text-align:left}
  th{color:var(--dim);font-weight:500;font-size:11px;letter-spacing:.06em}
  .mono{font-family:"IBM Plex Mono",ui-monospace,monospace;font-size:12px}
  .pass{color:var(--ok)} .fail{color:var(--bad)} .warnc{color:var(--warn)} .muted{color:var(--muted)}
  .code{font-family:"IBM Plex Mono",monospace;font-weight:600}
  details summary{cursor:pointer;color:var(--muted);font-size:12px}
  .empty{padding:40px;text-align:center;color:var(--muted)} .empty code{color:var(--text)}
  .kv{display:grid;grid-template-columns:repeat(4,1fr);gap:8px} .kv div{background:#121821;border:1px solid #222b37;border-radius:4px;padding:6px 8px}
  .kv b{display:block;font-size:16px} .kv span{color:var(--dim);font-size:11px;letter-spacing:.06em}
</style></head>
<body>
<header><h1>RACKLIFT5 · DIAGNOSTICS</h1><span class="sub" id="src">waiting for a report…</span>
  <span class="state"><span id="stLamp" class="lamp"></span><span id="stText">—</span></span></header>
<div id="root"></div>
<script>
const esc = (s) => String(s ?? '').replace(/[&<>"]/g, (c) => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const n = (v, d = 2) => (typeof v === 'number' ? v.toFixed(d) : '—');
const pair = (a, d = 2) => Array.isArray(a) ? a.map((v) => n(v, d)).join(' / ') : '—';
let last = '';

function itemsTable(items) {
  if (!items || !items.length) return '<p class="muted">not run</p>';
  return '<table>' + items.map((it) => `<tr><td class="${it.pass ? 'pass' : 'fail'}">${it.pass ? 'PASS' : 'FAIL'}</td>` +
    `<td>${esc(it.name)}</td><td class="mono muted">${esc(it.detail)}</td></tr>`).join('') + '</table>';
}

function render(wrap) {
  const root = document.getElementById('root');
  if (wrap.missing) {
    root.innerHTML = `<div class="empty">No robot has reported yet.<br><br>Run <code>pixi run diag</code> (headless diagnostic session on the sim)
      or start the sim (<code>pixi run sim</code>, DIAG tab). The report lands in <code>${esc(wrap.path)}</code>.</div>`;
    return;
  }
  const r = wrap.report, st = r.self_test || {}, cal = r.calibration || {}, dtcs = r.dtcs || [], h = r.health || {};
  const active = dtcs.filter((d) => d.active);
  const fault = active.some((d) => d.severity === 'fault'), warn = active.length > 0;
  document.getElementById('stLamp').className = 'lamp ' + (fault ? 'bad' : warn ? 'warn' : 'ok');
  document.getElementById('stText').textContent = fault ? 'FAULT' : warn ? 'WARNING' : 'OK';
  document.getElementById('src').textContent = `${r.robot?.name || 'robot'} · source ${r.robot?.source || '?'} · report written ${new Date(wrap.file_mtime * 1000).toLocaleTimeString()}`;

  const codes = dtcs.length ? '<table><tr><th>CODE</th><th>STATE</th><th>WHAT</th><th>DO</th><th>×</th><th>FIRST t</th></tr>' +
    dtcs.slice().reverse().map((d) => {
      const c = !d.active ? 'muted' : d.severity === 'fault' ? 'fail' : 'warnc', f = d.freeze_frame || {};
      return `<tr><td class="code ${c}">${esc(d.code)}</td><td class="${c}">${d.active ? 'ACTIVE' : 'stored'} · ${esc(d.severity)}</td>` +
        `<td>${esc(d.text)}<br><span class="mono muted">${esc(d.detail)}</span>` +
        `<details><summary>freeze frame</summary><span class="mono muted">t ${n(f.t, 2)} s · x ${n(f.x, 1)} z ${n(f.z, 1)} mm · legs ${n(f.swivel, 0)}° · ` +
        `fork ${n(f.fork, 1)} mm · duty ${n(f.duty, 2)} · I ${pair(f.current_a)} A · T ${pair(f.temp_c, 0)} °C · ${n(f.supply_v, 2)} V<br>` +
        `task “${esc(f.task)}” · step “${esc(f.step)}”</span></details></td>` +
        `<td class="muted">${esc(d.action)}</td><td>${d.count}</td><td class="mono">${n(d.first_t, 1)}</td></tr>`;
    }).join('') + '</table>' : '<p class="pass">no trouble codes</p>';

  const calVals = `<table class="mono">
    <tr><th></th><th>H1</th><th>H2</th></tr>
    <tr><td>motor / encoder direction</td><td>${cal.motor_pol?.[0]} / ${cal.enc_pol?.[0]}</td><td>${cal.motor_pol?.[1]} / ${cal.enc_pol?.[1]}</td></tr>
    <tr><td>servo pulse 0° / 90° (µs)</td><td>${n(cal.servo_us0?.[0], 0)} / ${n(cal.servo_us90?.[0], 0)}</td><td>${n(cal.servo_us0?.[1], 0)} / ${n(cal.servo_us90?.[1], 0)}</td></tr>
    <tr><td>encoder counts / mm</td><td>${n(cal.counts_per_mm?.[0], 3)}</td><td>${n(cal.counts_per_mm?.[1], 3)}</td></tr>
    <tr><td>49E zero (V) · slope (V/mm)</td><td>${n(cal.hall_diff0_v?.[0], 3)} · ${n(cal.hall_slope_v_mm?.[0], 3)}</td><td>${n(cal.hall_diff0_v?.[1], 3)} · ${n(cal.hall_slope_v_mm?.[1], 3)}</td></tr>
    <tr><td>no-load current (A)</td><td>${n(cal.base_current_a?.[0], 2)}</td><td>${n(cal.base_current_a?.[1], 2)}</td></tr>
    <tr><td>fork steps / mm</td><td colspan="2">${n(cal.fork_steps_per_mm, 3)}</td></tr>
    <tr><td>load cell tare (g) · gain</td><td colspan="2">${n(cal.lc_tare_g, 1)} · ${n(cal.lc_gain, 4)}</td></tr></table>`;

  const sim = r.sim ? `<section class="wide"><h2>SIM CHECK · CALIBRATION VS THE TRUE ASSEMBLY (${esc(r.sim.fidelity)})</h2>
    <pre class="mono muted" style="margin:0 0 8px">${esc(r.sim.assembly)}</pre><table class="mono"><tr><th></th><th>NAME</th><th>FOUND</th><th>TRUE</th></tr>` +
    (r.sim.truth || []).map((t) => `<tr><td class="${t.ok ? 'pass' : 'fail'}">${t.ok ? 'OK' : 'OFF'}</td><td>${esc(t.name)}</td>` +
      `<td>${t.found.map((v) => n(v, 3)).join(' / ')}</td><td>${t.truth.map((v) => n(v, 3)).join(' / ')}</td></tr>`).join('') + '</table></section>' : '';

  root.innerHTML = `<main>
    <section class="wide"><h2>TROUBLE CODES · ${dtcs.length} (${active.length} active)</h2>${codes}</section>
    <section><h2><span class="lamp ${st.ran ? (st.pass ? 'ok' : 'bad') : ''}"></span>POWER-ON SELF-TEST ${st.ran ? '· t = ' + n(st.time_s, 1) + ' s' : ''}</h2>${itemsTable(st.items)}</section>
    <section><h2><span class="lamp ${cal.valid ? 'ok' : 'warn'}"></span>CALIBRATION CERTIFICATE · ${cal.valid ? 'VALID' : 'NOMINAL VALUES'}</h2>
      ${itemsTable(cal.items)}<details open style="margin-top:8px"><summary>stored values</summary>${calVals}</details></section>
    <section class="wide"><h2>HEALTH</h2><div class="kv">
      <div><span>RUN TIME</span><b>${n(h.run_s, 0)} s</b></div><div><span>TASKS</span><b>${h.tasks ?? 0}</b></div>
      <div><span>PICKS / PLACES</span><b>${h.picks ?? 0} / ${h.places ?? 0}</b></div><div><span>SWIVELS · FORK CYCLES</span><b>${h.swivels ?? 0} · ${h.fork_cycles ?? 0}</b></div>
      <div><span>TRAVEL H1 / H2 (m)</span><b>${pair((h.travel_mm || [0, 0]).map((v) => v / 1000), 2)}</b></div>
      <div><span>PEAK CURRENT (A)</span><b>${pair(h.peak_current_a)}</b></div><div><span>MAX MOTOR TEMP (°C)</span><b>${pair(h.max_temp_c, 0)}</b></div>
      ${h.max_board_temp_c !== undefined ? `<div><span>PEAK BOARD TEMP</span><b>${n(h.max_board_temp_c, 0)} °C (${esc(h.hottest_part || '?')})</b></div>` : ''}
      ${h.tmc_otpw_count !== undefined ? `<div><span>TMC2209 OTPW / OT</span><b>${h.tmc_otpw_count} / ${h.tmc_ot_count ?? 0}</b></div>` : ''}
      <div><span>SCHEMA</span><b class="mono" style="font-size:12px">${esc(r.schema)}</b></div></div></section>
    ${sim}</main>`;
}

async function poll() {
  if (!document.hidden) {
    try {
      const res = await fetch('/api/diag', {cache: 'no-store'});
      const txt = await res.text();
      if (txt !== last) { last = txt; render(JSON.parse(txt)); }
    } catch (e) { /* dashboard restarting: try again */ }
  }
  setTimeout(poll, 1500);
}
poll();
</script></body></html>
"""
