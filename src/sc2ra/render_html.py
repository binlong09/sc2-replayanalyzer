"""Self-contained HTML viewer for one replay report.

Purpose: let the (GM) owner eyeball data integrity - the event streams, the
metric curves, and every finding on one shared timeline. No server, no CDN;
the file works offline from disk, light and dark mode.

Chart conventions follow the dataviz method: series colors are palette slots
1-2 (validated for both modes), 2px lines with 10% area washes, hairline
grids, one axis per chart, legend + crosshair tooltip, severities use the
status palette and always carry a text label.
"""
from __future__ import annotations

import json
from typing import Any

from sc2ra.analyze import _timeseries, report_to_json_dict
from sc2ra.render import _FRIENDLY

VIEWER_SAMPLE_S = 5  # chart sampling; the coaching JSON keeps its own rate


def render_html(report: dict[str, Any]) -> str:
    payload = report_to_json_dict(report)
    if "_replay" in report:
        payload = dict(payload)
        payload["timeseries"] = _timeseries(report["_replay"], VIEWER_SAMPLE_S)
    # `</` must not terminate the <script> block (player/unit names are
    # attacker-ish input); JSON stays valid because \/ decodes to /.
    data = json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")
    friendly = json.dumps(_FRIENDLY, ensure_ascii=False).replace("</", "<\\/")
    title = f"{payload.get('map', 'replay')} - sc2ra"
    return (_TEMPLATE
            .replace("__TITLE__", title)
            .replace("__FRIENDLY_JSON__", friendly)
            .replace("__REPORT_JSON__", data))


_TEMPLATE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>__TITLE__</title>
<style>
  :root {
    --surface-1: #fcfcfb; --page: #f9f9f7;
    --ink-1: #0b0b0b; --ink-2: #52514e; --ink-3: #898781;
    --grid: #e1e0d9; --axis: #c3c2b7; --ring: rgba(11,11,11,0.10);
    --series-1: #2a78d6; --series-2: #1baf7a;
    --warning: #fab219; --serious: #ec835a; --critical: #d03b3b;
  }
  @media (prefers-color-scheme: dark) {
    :root {
      --surface-1: #1a1a19; --page: #0d0d0d;
      --ink-1: #ffffff; --ink-2: #c3c2b7; --ink-3: #898781;
      --grid: #2c2c2a; --axis: #383835; --ring: rgba(255,255,255,0.10);
      --series-1: #3987e5; --series-2: #199e70;
    }
  }
  * { box-sizing: border-box; }
  body {
    margin: 0; background: var(--page); color: var(--ink-1);
    font: 14px/1.45 system-ui, -apple-system, "Segoe UI", sans-serif;
  }
  .wrap { max-width: 1200px; margin: 0 auto; padding: 20px 24px 60px; }
  header h1 { font-size: 20px; margin: 0 0 2px; }
  header .sub { color: var(--ink-2); font-size: 13px; }
  .panel {
    background: var(--surface-1); border: 1px solid var(--ring);
    border-radius: 10px; padding: 14px 16px; margin-top: 16px;
  }
  .legend { display: flex; gap: 18px; align-items: center; flex-wrap: wrap; }
  .legend .key { display: flex; gap: 7px; align-items: center; font-size: 13px; }
  .swatch { width: 14px; height: 4px; border-radius: 2px; }
  .p1 .swatch { background: var(--series-1); } .p2 .swatch { background: var(--series-2); }
  .legend .meta { color: var(--ink-3); font-size: 12px; margin-left: auto; }
  .chart-block { margin-top: 10px; }
  .chart-title { font-size: 12px; color: var(--ink-2); margin: 8px 0 2px; font-weight: 600; }
  svg text { fill: var(--ink-3); font-size: 10px; font-family: inherit; }
  svg .grid { stroke: var(--grid); stroke-width: 1; }
  svg .axis { stroke: var(--axis); stroke-width: 1; }
  .crosshair { stroke: var(--ink-3); stroke-width: 1; opacity: 0; }
  .tooltip {
    position: fixed; pointer-events: none; z-index: 10; display: none;
    background: var(--surface-1); border: 1px solid var(--ring); border-radius: 8px;
    padding: 6px 10px; font-size: 12px; box-shadow: 0 2px 10px rgba(0,0,0,0.18);
  }
  .tooltip .t { color: var(--ink-3); }
  .tooltip .row { display: flex; gap: 6px; align-items: center; }
  .tooltip .dot { width: 8px; height: 8px; border-radius: 50%; }
  .findings-strip { position: relative; height: 26px; }
  .findings-strip .mark {
    position: absolute; top: 4px; width: 12px; height: 12px; border-radius: 50%;
    transform: translateX(-6px); cursor: pointer; border: 2px solid var(--surface-1);
  }
  .sev-minor { background: var(--warning); }
  .sev-moderate { background: var(--serious); }
  .sev-major { background: var(--critical); }
  .findings-list { margin: 6px 0 0; padding: 0; list-style: none; }
  .findings-list li {
    display: flex; gap: 10px; align-items: baseline; padding: 3px 4px;
    border-radius: 6px; cursor: pointer; font-size: 13px;
  }
  .findings-list li:hover { background: var(--page); }
  .sev-chip {
    font-size: 10px; font-weight: 700; letter-spacing: .4px; text-transform: uppercase;
    padding: 1px 7px; border-radius: 9px; color: #0b0b0b; flex: 0 0 auto;
  }
  .pdot { width: 8px; height: 8px; border-radius: 50%; flex: 0 0 auto; align-self: center; }
  .pdot.pd1 { background: var(--series-1); } .pdot.pd2 { background: var(--series-2); }
  .ftime { color: var(--ink-3); font-variant-numeric: tabular-nums; flex: 0 0 auto; }
  .filters { display: flex; gap: 14px; flex-wrap: wrap; font-size: 13px; color: var(--ink-2); }
  .filters label { display: flex; gap: 5px; align-items: center; cursor: pointer; }
  .streams { display: grid; grid-template-columns: 1fr 1fr; gap: 16px; margin-top: 10px; }
  @media (max-width: 800px) { .streams { grid-template-columns: 1fr; } }
  .stream h3 { font-size: 13px; margin: 0 0 6px; display: flex; gap: 7px; align-items: center; }
  .stream .rows {
    height: 480px; overflow-y: auto; border: 1px solid var(--ring);
    border-radius: 8px; background: var(--surface-1);
  }
  .erow {
    display: flex; gap: 8px; padding: 1px 10px; font-size: 12.5px;
    font-variant-numeric: tabular-nums;
  }
  .erow:nth-child(odd) { background: color-mix(in srgb, var(--page) 55%, var(--surface-1)); }
  .erow.flash { background: color-mix(in srgb, var(--series-1) 18%, var(--surface-1)); }
  .erow .et { color: var(--ink-3); flex: 0 0 40px; text-align: right; }
  .erow .es { color: var(--ink-3); flex: 0 0 30px; text-align: right; }
  .erow .ek { color: var(--ink-3); flex: 0 0 68px; font-size: 10.5px; align-self: center;
              text-transform: uppercase; letter-spacing: .3px; }
  .erow .etext { color: var(--ink-1); }
  .erow.kind-supply_block .etext { font-weight: 600; }
</style>
</head>
<body>
<script type="application/json" id="report-data">__REPORT_JSON__</script>
<div class="wrap">
  <header id="hdr"></header>
  <div class="panel">
    <div class="legend" id="legend"></div>
    <div class="findings-strip" id="fstrip"></div>
    <div id="charts"></div>
  </div>
  <div class="panel">
    <div class="chart-title" style="margin-top:0">Findings</div>
    <ul class="findings-list" id="flist"></ul>
  </div>
  <div class="panel">
    <div class="filters" id="filters"></div>
    <div class="streams" id="streams"></div>
  </div>
</div>
<div class="tooltip" id="tip"></div>
<script>
const R = JSON.parse(document.getElementById('report-data').textContent);
const FRIENDLY = __FRIENDLY_JSON__;
const LVL = /^(Protoss|Terran|Zerg)(Ground|Air|Infantry|Vehicle|VehicleAndShip|Ship|Flyer|Melee|Missile)?(Weapons|Armors?|Plating|Attacks|Shields)Level(\d)$/;
function pretty(n){
  if (FRIENDLY[n]) return FRIENDLY[n];
  const m = LVL.exec(n);
  if (!m) return n;
  const domain = m[2] ? m[2].replace(/(.)([A-Z])/g, '$1 $2') + ' ' : '';
  return `+${m[4]} ${domain}${m[3]}`;
}
const PIDS = R.players.map(p => p.pid);
const PCOLOR = {}; PCOLOR[PIDS[0]] = 'var(--series-1)'; PCOLOR[PIDS[1]] = 'var(--series-2)';
const PCLASS = {}; PCLASS[PIDS[0]] = 1; PCLASS[PIDS[1]] = 2;
const GAMELEN = R.game_length_s || 1;
const fmt = s => `${Math.floor(s/60)}:${String(Math.floor(s%60)).padStart(2,'0')}`;

// header + legend --------------------------------------------------------
const winner = R.players.find(p => p.pid === R.winner_pid);
document.getElementById('hdr').innerHTML =
  `<h1>${esc(R.map)}</h1><div class="sub">${R.players.map(p =>
      `${esc(p.name)} (${p.race}${p.pid===R.winner_pid?', winner':''})`).join(' vs ')}
   &middot; ${fmt(GAMELEN)} &middot; build ${R.base_build} &middot; ${esc(String(R.played_at).slice(0,16))}</div>`;
document.getElementById('legend').innerHTML = R.players.map(p =>
  `<span class="key p${PCLASS[p.pid]}"><span class="swatch"></span>${esc(p.name)}
   <span style="color:var(--ink-3)">${p.race}${p.mmr ? ' · '+p.mmr+' MMR' : ''}${p.apm ? ' · '+Math.round(p.apm)+' APM' : ''}</span></span>`
 ).join('') + `<span class="meta">crosshair: hover · jump stream: click chart</span>`;
function esc(s){ const d=document.createElement('div'); d.textContent=s??''; return d.innerHTML; }

// charts ------------------------------------------------------------------
const METRICS = [
  {key:'supply',           title:'Supply (thin line = cap, strips = supply blocked)', cap:'supply_cap'},
  {key:'workers_active',   title:'Workers active'},
  {key:'minerals_floated', title:'Minerals floated'},
  {key:'gas_floated',      title:'Gas floated'},
  {key:'army_value',       title:'Army value (resources)'},
];
const W = 1100, H = 110, PADL = 44, PADR = 10, PADT = 6, PADB = 16;
const X = t => PADL + (W - PADL - PADR) * (t / GAMELEN);
const chartsEl = document.getElementById('charts');
const charts = [];

function niceMax(v){ if (v<=0) return 1;
  const p = Math.pow(10, Math.floor(Math.log10(v))); const n = v/p;
  return (n<=1?1:n<=2?2:n<=5?5:10)*p; }

for (const m of METRICS) {
  let max = 0;
  for (const pid of PIDS) for (const r of (R.timeseries[pid]||[]))
    max = Math.max(max, r[m.key]||0, m.cap ? (r[m.cap]||0) : 0);
  max = niceMax(max);
  const ns = 'http://www.w3.org/2000/svg';
  const svg = document.createElementNS(ns, 'svg');
  svg.setAttribute('viewBox', `0 0 ${W} ${H}`);
  svg.setAttribute('width', '100%');
  const Y = v => PADT + (H - PADT - PADB) * (1 - v / max);
  let g = '';
  for (const f of [0, .5, 1])
    g += `<line class="grid" x1="${PADL}" x2="${W-PADR}" y1="${Y(max*f)}" y2="${Y(max*f)}"></line>`
       + `<text x="${PADL-6}" y="${Y(max*f)+3}" text-anchor="end">${Math.round(max*f)}</text>`;
  const tickEvery = GAMELEN > 900 ? 120 : 60;
  for (let t = 0; t <= GAMELEN; t += tickEvery)
    g += `<text x="${X(t)}" y="${H-3}" text-anchor="middle">${fmt(t)}</text>`;
  g += `<line class="axis" x1="${PADL}" x2="${W-PADR}" y1="${Y(0)}" y2="${Y(0)}"></line>`;
  for (const pid of PIDS) {
    const rows = R.timeseries[pid]||[];
    const pts = rows.map(r => `${X(r.time_s)},${Y(Math.min(r[m.key]||0, max))}`).join(' ');
    const col = PCOLOR[pid];
    if (rows.length) {
      g += `<polygon points="${X(rows[0].time_s)},${Y(0)} ${pts} ${X(rows[rows.length-1].time_s)},${Y(0)}"
             fill="${col}" opacity="0.10"></polygon>`;
      g += `<polyline points="${pts}" fill="none" stroke="${col}" stroke-width="2"
             stroke-linejoin="round" stroke-linecap="round"></polyline>`;
      if (m.cap) {
        const cpts = rows.map(r => `${X(r.time_s)},${Y(Math.min(r[m.cap]||0, max))}`).join(' ');
        g += `<polyline points="${cpts}" fill="none" stroke="${col}" stroke-width="1"
               opacity="0.55"></polyline>`;
      }
    }
  }
  if (m.key === 'supply') {
    for (const e of R.events) if (e.kind === 'supply_block') {
      const lane = PCLASS[e.pid] === 1 ? PADT : PADT + 6;
      g += `<rect x="${X(e.time_s)}" y="${lane}" width="${Math.max(2, X(e.end_time_s)-X(e.time_s))}"
             height="4" rx="1" fill="${PCOLOR[e.pid]}" opacity="0.8"></rect>`;
    }
  }
  g += `<line class="crosshair" y1="${PADT}" y2="${H-PADB}" x1="0" x2="0"></line>`;
  svg.innerHTML = g;
  const block = document.createElement('div');
  block.className = 'chart-block';
  block.innerHTML = `<div class="chart-title">${m.title}</div>`;
  block.appendChild(svg);
  chartsEl.appendChild(block);
  charts.push({svg, metric: m, max});
}

// crosshair + tooltip (synced across charts) -----------------------------
const tip = document.getElementById('tip');
function tAt(svg, clientX){
  const r = svg.getBoundingClientRect();
  const x = (clientX - r.left) / r.width * W;
  return Math.max(0, Math.min(GAMELEN, (x - PADL) / (W - PADL - PADR) * GAMELEN));
}
function nearestRow(pid, t){
  const rows = R.timeseries[pid]||[]; let best = null;
  for (const r of rows) if (best===null || Math.abs(r.time_s-t) < Math.abs(best.time_s-t)) best = r;
  return best;
}
chartsEl.addEventListener('mousemove', ev => {
  const over = ev.target.closest('svg'); if (!over) return;
  const t = tAt(over, ev.clientX);
  for (const c of charts) {
    const line = c.svg.querySelector('.crosshair');
    line.setAttribute('x1', X(t)); line.setAttribute('x2', X(t));
    line.style.opacity = 1;
  }
  const c = charts.find(c => c.svg === over);
  let html = `<div class="t">${fmt(t)}</div>`;
  for (const p of R.players) {
    const row = nearestRow(p.pid, t);
    const v = row ? row[c.metric.key] : '-';
    const cap = (c.metric.cap && row) ? ` / ${row[c.metric.cap]}` : '';
    html += `<div class="row"><span class="dot" style="background:${PCOLOR[p.pid]}"></span>
             ${esc(p.name)}: <b>${v}${cap}</b></div>`;
  }
  tip.innerHTML = html; tip.style.display = 'block';
  tip.style.left = Math.min(window.innerWidth - 190, ev.clientX + 14) + 'px';
  tip.style.top = (ev.clientY + 12) + 'px';
});
chartsEl.addEventListener('mouseleave', () => {
  tip.style.display = 'none';
  for (const c of charts) c.svg.querySelector('.crosshair').style.opacity = 0;
});
chartsEl.addEventListener('click', ev => {
  const over = ev.target.closest('svg'); if (!over) return;
  scrollStreamsTo(tAt(over, ev.clientX));
});

// findings ----------------------------------------------------------------
const strip = document.getElementById('fstrip');
const flist = document.getElementById('flist');
if (!R.findings.length) flist.innerHTML = '<li style="color:var(--ink-3)">none</li>';
R.findings.forEach((f, i) => {
  const mk = document.createElement('div');
  mk.className = `mark sev-${f.severity}`;
  mk.style.left = `calc(${(PADL + (W-PADL-PADR)*(f.start_s/GAMELEN)) / W * 100}% )`;
  mk.title = `[${f.severity}] ${f.message}`;
  mk.onclick = () => scrollStreamsTo(f.start_s);
  strip.appendChild(mk);
  const li = document.createElement('li');
  li.innerHTML = `<span class="pdot pd${PCLASS[f.pid]}"></span>
    <span class="sev-chip sev-${f.severity}">${f.severity}</span>
    <span class="ftime">${fmt(f.start_s)}</span><span>${esc(f.message)}</span>`;
  li.onclick = () => scrollStreamsTo(f.start_s);
  flist.appendChild(li);
});

// streams -----------------------------------------------------------------
const KINDS = ['unit','building_started','building_done','morph','upgrade','ability','kill','supply_block'];
const DEFAULT_ON = new Set(KINDS.filter(k => k !== 'building_done'));
const KLABEL = {unit:'unit', building_started:'build', building_done:'done', morph:'morph',
                upgrade:'upgrade', ability:'ability', kill:'kill', supply_block:'block'};
const filtersEl = document.getElementById('filters');
for (const k of KINDS) {
  const lab = document.createElement('label');
  lab.innerHTML = `<input type="checkbox" data-kind="${k}" ${DEFAULT_ON.has(k)?'checked':''}> ${k}`;
  filtersEl.appendChild(lab);
}
filtersEl.addEventListener('change', renderStreams);

const streamsEl = document.getElementById('streams');
function lineText(e){
  if (e.kind === 'kill') return `${e.name} killed ${e.target}`;
  if (e.kind === 'supply_block') return `SUPPLY BLOCKED ${fmt(e.time_s)}-${fmt(e.end_time_s)}`;
  if (e.kind === 'morph') return `${e.target} -> ${e.name}`;
  if (e.kind === 'ability') return e.target ? `${pretty(e.name)} -> ${e.target}` : pretty(e.name);
  if (e.kind === 'upgrade') return `${pretty(e.name)} (research done)`;
  if (e.kind === 'building_done') return `${e.name} (done)`;
  return e.name;
}
function renderStreams(){
  const on = new Set([...filtersEl.querySelectorAll('input:checked')].map(i => i.dataset.kind));
  streamsEl.innerHTML = '';
  for (const p of R.players) {
    const div = document.createElement('div');
    div.className = 'stream';
    div.innerHTML = `<h3><span class="pdot pd${PCLASS[p.pid]}"></span>${esc(p.name)} (${p.race})</h3>`;
    const rows = document.createElement('div');
    rows.className = 'rows'; rows.dataset.pid = p.pid;
    for (const e of R.events) {
      if (e.pid !== p.pid || !on.has(e.kind)) continue;
      const d = document.createElement('div');
      d.className = `erow kind-${e.kind}`;
      d.dataset.t = e.time_s;
      d.innerHTML = `<span class="et">${fmt(e.time_s)}</span><span class="es">${e.supply??''}</span>
        <span class="ek">${KLABEL[e.kind]}</span><span class="etext">${esc(lineText(e))}</span>`;
      rows.appendChild(d);
    }
    div.appendChild(rows);
    streamsEl.appendChild(div);
  }
}
renderStreams();
function scrollStreamsTo(t){
  for (const rows of streamsEl.querySelectorAll('.rows')) {
    let target = null;
    for (const d of rows.children)
      if (+d.dataset.t <= t) target = d; else break;
    if (target) {
      rows.scrollTop = target.offsetTop - rows.offsetTop - rows.clientHeight/3;
      for (const d of rows.querySelectorAll('.flash')) d.classList.remove('flash');
      target.classList.add('flash');
    }
  }
}
</script>
</body>
</html>
"""
