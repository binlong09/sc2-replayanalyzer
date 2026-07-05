import { createClient, type Client } from "@libsql/client";
import type { Finding, GameRow, PlayerInfo, Report } from "./types";

// Local dev: a file DB in web/ (gitignored). Deploy: set TURSO_DATABASE_URL
// (+ TURSO_AUTH_TOKEN) and the same code talks to Turso.
const url = process.env.TURSO_DATABASE_URL ?? "file:sc2ra.db";
const authToken = process.env.TURSO_AUTH_TOKEN;

declare global {
  var __sc2raDb: { client: Client; ready: Promise<void> } | undefined;
}

const SCHEMA = [
  `CREATE TABLE IF NOT EXISTS replays (
     hash TEXT PRIMARY KEY,
     map TEXT,
     played_at TEXT,
     game_length_s INTEGER,
     base_build INTEGER,
     winner_pid INTEGER,
     filename TEXT,
     report_json TEXT NOT NULL,
     ingested_at TEXT DEFAULT (datetime('now'))
   )`,
  `CREATE TABLE IF NOT EXISTS players (
     replay_hash TEXT NOT NULL REFERENCES replays(hash) ON DELETE CASCADE,
     pid INTEGER NOT NULL,
     name TEXT, race TEXT, mmr INTEGER, apm REAL, result TEXT,
     PRIMARY KEY (replay_hash, pid)
   )`,
  `CREATE TABLE IF NOT EXISTS findings (
     replay_hash TEXT NOT NULL REFERENCES replays(hash) ON DELETE CASCADE,
     pid INTEGER, code TEXT, severity TEXT,
     start_s REAL, end_s REAL, message TEXT
   )`,
  `CREATE INDEX IF NOT EXISTS idx_findings_replay ON findings(replay_hash)`,
  `CREATE INDEX IF NOT EXISTS idx_players_name ON players(name)`,
  `CREATE INDEX IF NOT EXISTS idx_replays_played ON replays(played_at)`,
];

function getDb(): { client: Client; ready: Promise<void> } {
  if (!globalThis.__sc2raDb) {
    const client = createClient({ url, authToken });
    const ready = (async () => {
      for (const stmt of SCHEMA) await client.execute(stmt);
    })();
    globalThis.__sc2raDb = { client, ready };
  }
  return globalThis.__sc2raDb;
}

export async function db(): Promise<Client> {
  const { client, ready } = getDb();
  await ready;
  return client;
}

export async function upsertReport(report: Report): Promise<void> {
  const client = await db();
  const hash = report.replay_hash;
  await client.batch(
    [
      { sql: "DELETE FROM findings WHERE replay_hash = ?", args: [hash] },
      { sql: "DELETE FROM players WHERE replay_hash = ?", args: [hash] },
      {
        sql: `INSERT INTO replays (hash, map, played_at, game_length_s, base_build,
                winner_pid, filename, report_json)
              VALUES (?, ?, ?, ?, ?, ?, ?, ?)
              ON CONFLICT(hash) DO UPDATE SET
                map=excluded.map, played_at=excluded.played_at,
                game_length_s=excluded.game_length_s, base_build=excluded.base_build,
                winner_pid=excluded.winner_pid, filename=excluded.filename,
                report_json=excluded.report_json, ingested_at=datetime('now')`,
        args: [
          hash,
          report.map,
          report.played_at,
          report.game_length_s,
          report.base_build,
          report.winner_pid,
          report.replay,
          JSON.stringify(report),
        ],
      },
      ...report.players.map((p) => ({
        sql: `INSERT INTO players (replay_hash, pid, name, race, mmr, apm, result)
              VALUES (?, ?, ?, ?, ?, ?, ?)`,
        args: [hash, p.pid, p.name, p.race, p.mmr, p.apm, p.result],
      })),
      ...report.findings.map((f) => ({
        sql: `INSERT INTO findings (replay_hash, pid, code, severity, start_s, end_s, message)
              VALUES (?, ?, ?, ?, ?, ?, ?)`,
        args: [hash, f.pid, f.code, f.severity, f.start_s, f.end_s, f.message],
      })),
    ],
    "write",
  );
}

export async function listGames(): Promise<GameRow[]> {
  const client = await db();
  const games = await client.execute(
    `SELECT hash, map, played_at, game_length_s, base_build, winner_pid
     FROM replays ORDER BY played_at DESC`,
  );
  const players = await client.execute(
    `SELECT replay_hash, pid, name, race, mmr, apm, result FROM players`,
  );
  const counts = await client.execute(
    `SELECT replay_hash, severity, COUNT(*) AS n FROM findings
     GROUP BY replay_hash, severity`,
  );

  const byHash = new Map<string, GameRow>();
  for (const r of games.rows) {
    byHash.set(String(r.hash), {
      hash: String(r.hash),
      map: String(r.map ?? "?"),
      played_at: String(r.played_at ?? ""),
      game_length_s: Number(r.game_length_s ?? 0),
      base_build: r.base_build === null ? null : Number(r.base_build),
      winner_pid: r.winner_pid === null ? null : Number(r.winner_pid),
      players: [],
      findingCounts: {},
    });
  }
  for (const p of players.rows) {
    byHash.get(String(p.replay_hash))?.players.push({
      pid: Number(p.pid),
      name: String(p.name ?? "?"),
      race: String(p.race ?? "?"),
      mmr: p.mmr === null ? null : Number(p.mmr),
      apm: p.apm === null ? null : Number(p.apm),
      result: (p.result ?? "unknown") as PlayerInfo["result"],
    });
  }
  for (const c of counts.rows) {
    const g = byHash.get(String(c.replay_hash));
    if (g) g.findingCounts[String(c.severity)] = Number(c.n);
  }
  for (const g of byHash.values()) g.players.sort((a, b) => a.pid - b.pid);
  return [...byHash.values()];
}

export async function getReport(hash: string): Promise<Report | null> {
  const client = await db();
  const res = await client.execute({
    sql: "SELECT report_json FROM replays WHERE hash = ?",
    args: [hash],
  });
  if (!res.rows.length) return null;
  return JSON.parse(String(res.rows[0].report_json)) as Report;
}

export interface FindingRow extends Finding {
  replay_hash: string;
  base_build: number | null;
  player_name: string;
}

export async function allFindingsWithContext(): Promise<FindingRow[]> {
  const client = await db();
  const res = await client.execute(
    `SELECT f.replay_hash, f.pid, f.code, f.severity, f.start_s, f.end_s, f.message,
            r.base_build, p.name AS player_name
     FROM findings f
     JOIN replays r ON r.hash = f.replay_hash
     JOIN players p ON p.replay_hash = f.replay_hash AND p.pid = f.pid`,
  );
  return res.rows.map((r) => ({
    replay_hash: String(r.replay_hash),
    pid: Number(r.pid),
    code: String(r.code),
    severity: String(r.severity) as Finding["severity"],
    start_s: Number(r.start_s),
    end_s: Number(r.end_s),
    message: String(r.message),
    base_build: r.base_build === null ? null : Number(r.base_build),
    player_name: String(r.player_name),
  }));
}
