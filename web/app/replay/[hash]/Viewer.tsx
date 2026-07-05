"use client";

import { useMemo, useRef, useState } from "react";
import { fmtTime, pretty } from "@/lib/pretty";
import type { Finding, GameEvent, Report } from "@/lib/types";

const KINDS = [
  "unit",
  "building_started",
  "building_done",
  "morph",
  "upgrade",
  "ability",
  "kill",
  "supply_block",
] as const;
const KLABEL: Record<string, string> = {
  unit: "unit",
  building_started: "build",
  building_done: "done",
  morph: "morph",
  upgrade: "upgrade",
  ability: "ability",
  kill: "kill",
  supply_block: "block",
};

const W = 1100,
  H = 110,
  PADL = 44,
  PADR = 10,
  PADT = 6,
  PADB = 16;

const METRICS: { key: keyof ReportTimeseriesRow; title: string; cap?: "supply_cap" }[] = [
  { key: "supply", title: "Supply (thin line = cap, strips = supply blocked)", cap: "supply_cap" },
  { key: "workers_active", title: "Workers active" },
  { key: "minerals_floated", title: "Minerals floated" },
  { key: "gas_floated", title: "Gas floated" },
  { key: "army_value", title: "Army value (resources)" },
];
type ReportTimeseriesRow = Report["timeseries"][string][number];

function niceMax(v: number): number {
  if (v <= 0) return 1;
  const p = Math.pow(10, Math.floor(Math.log10(v)));
  const n = v / p;
  return (n <= 1 ? 1 : n <= 2 ? 2 : n <= 5 ? 5 : 10) * p;
}

function lineText(e: GameEvent): string {
  if (e.kind === "kill") return `${e.name} killed ${e.target}`;
  if (e.kind === "supply_block")
    return `SUPPLY BLOCKED ${fmtTime(e.time_s)}-${fmtTime(e.end_time_s ?? e.time_s)}`;
  if (e.kind === "morph") return `${e.target} -> ${e.name}`;
  if (e.kind === "ability")
    return e.target ? `${pretty(e.name)} -> ${e.target}` : pretty(e.name);
  if (e.kind === "upgrade") return `${pretty(e.name)} (research done)`;
  if (e.kind === "building_done") return `${e.name} (done)`;
  return e.name;
}

export default function Viewer({ report }: { report: Report }) {
  const R = report;
  const pids = R.players.map((p) => p.pid);
  const gameLen = R.game_length_s || 1;
  const pcolor = (pid: number) =>
    pid === pids[0] ? "var(--series-1)" : "var(--series-2)";
  const pclass = (pid: number) => (pid === pids[0] ? 1 : 2);
  const X = (t: number) => PADL + (W - PADL - PADR) * (t / gameLen);

  const [cursorT, setCursorT] = useState<number | null>(null);
  const [tip, setTip] = useState<{ x: number; y: number; metric: number } | null>(null);
  const [on, setOn] = useState<Set<string>>(
    () => new Set(KINDS.filter((k) => k !== "building_done")),
  );
  const [flashT, setFlashT] = useState<number | null>(null);
  const streamRefs = useRef<Record<number, HTMLDivElement | null>>({});

  const charts = useMemo(
    () =>
      METRICS.map((m) => {
        let max = 0;
        for (const pid of pids)
          for (const r of R.timeseries[String(pid)] ?? [])
            max = Math.max(max, Number(r[m.key]) || 0, m.cap ? r[m.cap] || 0 : 0);
        return { metric: m, max: niceMax(max) };
      }),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [R],
  );

  function tAt(svg: SVGSVGElement, clientX: number): number {
    const r = svg.getBoundingClientRect();
    const x = ((clientX - r.left) / r.width) * W;
    return Math.max(0, Math.min(gameLen, ((x - PADL) / (W - PADL - PADR)) * gameLen));
  }

  function nearestRow(pid: number, t: number): ReportTimeseriesRow | null {
    let best: ReportTimeseriesRow | null = null;
    for (const r of R.timeseries[String(pid)] ?? [])
      if (best === null || Math.abs(r.time_s - t) < Math.abs(best.time_s - t)) best = r;
    return best;
  }

  function scrollStreamsTo(t: number) {
    setFlashT(t);
    for (const pid of pids) {
      const rows = streamRefs.current[pid];
      if (!rows) continue;
      let target: HTMLElement | null = null;
      for (const d of rows.children) {
        const dt = Number((d as HTMLElement).dataset.t);
        if (dt <= t) target = d as HTMLElement;
        else break;
      }
      if (target)
        rows.scrollTop = target.offsetTop - rows.offsetTop - rows.clientHeight / 3;
    }
  }

  const tickEvery = gameLen > 900 ? 120 : 60;
  const ticks: number[] = [];
  for (let t = 0; t <= gameLen; t += tickEvery) ticks.push(t);

  return (
    <>
      <div className="panel">
        <div className="legend">
          {R.players.map((p) => (
            <span className="key" key={p.pid}>
              <span className="swatch" style={{ background: pcolor(p.pid) }} />
              {p.name}{" "}
              <span className="muted">
                {p.race}
                {p.mmr ? ` · ${p.mmr} MMR` : ""}
                {p.apm ? ` · ${Math.round(p.apm)} APM` : ""}
              </span>
            </span>
          ))}
          <span className="muted" style={{ marginLeft: "auto", fontSize: 12 }}>
            crosshair: hover · jump stream: click chart
          </span>
        </div>

        <div className="findings-strip">
          {R.findings.map((f, i) => (
            <div
              key={i}
              className={`mark sev-${f.severity}`}
              style={{ left: `${(X(f.start_s) / W) * 100}%` }}
              title={`[${f.severity}] ${f.message}`}
              onClick={() => scrollStreamsTo(f.start_s)}
            />
          ))}
        </div>

        <div
          onMouseLeave={() => {
            setCursorT(null);
            setTip(null);
          }}
        >
          {charts.map((c, ci) => {
            const Y = (v: number) => PADT + (H - PADT - PADB) * (1 - v / c.max);
            return (
              <div className="chart-block" key={c.metric.key}>
                <div className="chart-title">{c.metric.title}</div>
                <svg
                  viewBox={`0 0 ${W} ${H}`}
                  width="100%"
                  onMouseMove={(ev) => {
                    const t = tAt(ev.currentTarget, ev.clientX);
                    setCursorT(t);
                    setTip({
                      x: Math.min(ev.clientX, window.innerWidth - 200),
                      y: ev.clientY,
                      metric: ci,
                    });
                  }}
                  onClick={(ev) => scrollStreamsTo(tAt(ev.currentTarget, ev.clientX))}
                >
                  {[0, 0.5, 1].map((f) => (
                    <g key={f}>
                      <line className="grid" x1={PADL} x2={W - PADR} y1={Y(c.max * f)} y2={Y(c.max * f)} />
                      <text x={PADL - 6} y={Y(c.max * f) + 3} textAnchor="end">
                        {Math.round(c.max * f)}
                      </text>
                    </g>
                  ))}
                  {ticks.map((t) => (
                    <text key={t} x={X(t)} y={H - 3} textAnchor="middle">
                      {fmtTime(t)}
                    </text>
                  ))}
                  <line className="axis" x1={PADL} x2={W - PADR} y1={Y(0)} y2={Y(0)} />
                  {pids.map((pid) => {
                    const rows = R.timeseries[String(pid)] ?? [];
                    if (!rows.length) return null;
                    const pts = rows
                      .map((r) => `${X(r.time_s)},${Y(Math.min(Number(r[c.metric.key]) || 0, c.max))}`)
                      .join(" ");
                    return (
                      <g key={pid}>
                        <polygon
                          points={`${X(rows[0].time_s)},${Y(0)} ${pts} ${X(rows[rows.length - 1].time_s)},${Y(0)}`}
                          fill={pcolor(pid)}
                          opacity="0.10"
                        />
                        <polyline
                          points={pts}
                          fill="none"
                          stroke={pcolor(pid)}
                          strokeWidth="2"
                          strokeLinejoin="round"
                          strokeLinecap="round"
                        />
                        {c.metric.cap && (
                          <polyline
                            points={rows
                              .map((r) => `${X(r.time_s)},${Y(Math.min(r.supply_cap || 0, c.max))}`)
                              .join(" ")}
                            fill="none"
                            stroke={pcolor(pid)}
                            strokeWidth="1"
                            opacity="0.55"
                          />
                        )}
                      </g>
                    );
                  })}
                  {c.metric.key === "supply" &&
                    R.events
                      .filter((e) => e.kind === "supply_block")
                      .map((e, i) => (
                        <rect
                          key={i}
                          x={X(e.time_s)}
                          y={pclass(e.pid) === 1 ? PADT : PADT + 6}
                          width={Math.max(2, X(e.end_time_s ?? e.time_s) - X(e.time_s))}
                          height="4"
                          rx="1"
                          fill={pcolor(e.pid)}
                          opacity="0.8"
                        />
                      ))}
                  {cursorT !== null && (
                    <line
                      x1={X(cursorT)}
                      x2={X(cursorT)}
                      y1={PADT}
                      y2={H - PADB}
                      stroke="var(--ink-3)"
                      strokeWidth="1"
                    />
                  )}
                </svg>
              </div>
            );
          })}
        </div>
      </div>

      {tip && cursorT !== null && (
        <div
          className="tooltip"
          style={{ left: Math.min(tip.x + 14, 99999), top: tip.y + 12 }}
        >
          <div className="muted">{fmtTime(cursorT)}</div>
          {R.players.map((p) => {
            const row = nearestRow(p.pid, cursorT);
            const m = charts[tip.metric].metric;
            const v = row ? row[m.key] : "-";
            const cap = m.cap && row ? ` / ${row.supply_cap}` : "";
            return (
              <div className="row" key={p.pid}>
                <span className="dot" style={{ background: pcolor(p.pid) }} />
                {p.name}: <b>{String(v)}{cap}</b>
              </div>
            );
          })}
        </div>
      )}

      <div className="panel">
        <h2>Findings</h2>
        <ul className="findings-list">
          {!R.findings.length && <li className="muted">none</li>}
          {R.findings.map((f: Finding, i) => (
            <li key={i} onClick={() => scrollStreamsTo(f.start_s)}>
              <span className={`pdot pd${pclass(f.pid)}`} style={{ alignSelf: "center" }} />
              <span className={`sev-chip sev-${f.severity}`}>{f.severity}</span>
              <span className="ftime">{fmtTime(f.start_s)}</span>
              <span>{f.message}</span>
            </li>
          ))}
        </ul>
      </div>

      <div className="panel">
        <div className="filters">
          {KINDS.map((k) => (
            <label key={k}>
              <input
                type="checkbox"
                checked={on.has(k)}
                onChange={() =>
                  setOn((prev) => {
                    const next = new Set(prev);
                    if (next.has(k)) next.delete(k);
                    else next.add(k);
                    return next;
                  })
                }
              />
              {k}
            </label>
          ))}
        </div>
        <div className="streams">
          {R.players.map((p) => (
            <div className="stream" key={p.pid}>
              <h3>
                <span className={`pdot pd${pclass(p.pid)}`} />
                {p.name} ({p.race})
              </h3>
              <div
                className="rows"
                ref={(el) => {
                  streamRefs.current[p.pid] = el;
                }}
              >
                {R.events
                  .filter((e) => e.pid === p.pid && on.has(e.kind))
                  .map((e, i) => (
                    <div
                      key={i}
                      className={`erow kind-${e.kind}${
                        flashT !== null && Math.abs(e.time_s - flashT) < 0.5 ? " flash" : ""
                      }`}
                      data-t={e.time_s}
                    >
                      <span className="et">{fmtTime(e.time_s)}</span>
                      <span className="es">{e.supply ?? ""}</span>
                      <span className="ek">{KLABEL[e.kind]}</span>
                      <span className="etext">{lineText(e)}</span>
                    </div>
                  ))}
              </div>
            </div>
          ))}
        </div>
      </div>
    </>
  );
}
