// Port of src/sc2ra/summarize.py - keep thresholds in sync with detect.py's
// philosophy: recurring = same code in the same 30s window across >= 3 games
// AND >= 20% of games (below that it's base rate, not a pattern).
import type { FindingRow } from "./db";
import type { GameRow } from "./types";

export const RECURRING_BUCKET_S = 30;
export const RECURRING_MIN_GAMES = 3;
export const RECURRING_MIN_SHARE = 0.2;
export const RECURRING_TOP_N = 8;
export const EARLY_GAME_S = 180;
export const LIVE_MIN_BUILD = 97364;

export interface CodeStat {
  code: string;
  count: number;
  majors: number;
  games: number;
}

export interface RecurringPattern {
  code: string;
  windowStartS: number;
  windowEndS: number;
  games: number;
  share: number;
}

export interface Summary {
  player: string;
  games: number;
  wins: number;
  losses: number;
  unknown: number;
  cleanGames: number;
  byCode: CodeStat[];
  recurring: RecurringPattern[];
}

export function mainPlayerName(games: GameRow[]): string | null {
  const counts = new Map<string, number>();
  for (const g of games)
    for (const p of g.players)
      counts.set(p.name, (counts.get(p.name) ?? 0) + 1);
  let best: string | null = null;
  for (const [name, n] of counts)
    if (best === null || n > (counts.get(best) ?? 0)) best = name;
  return best;
}

export function summarize(
  games: GameRow[],
  findings: FindingRow[],
  player: string,
  minBuild: number | null,
): Summary | null {
  const inScope = games.filter(
    (g) =>
      (minBuild === null || (g.base_build ?? 0) >= minBuild) &&
      g.players.some((p) => p.name === player),
  );
  if (!inScope.length) return null;
  const hashes = new Set(inScope.map((g) => g.hash));
  const pidByHash = new Map<string, number>();
  let wins = 0,
    unknown = 0;
  for (const g of inScope) {
    const me = g.players.find((p) => p.name === player)!;
    pidByHash.set(g.hash, me.pid);
    if (me.result === "win") wins++;
    else if (me.result === "unknown") unknown++;
  }

  const mine = findings.filter(
    (f) => hashes.has(f.replay_hash) && f.pid === pidByHash.get(f.replay_hash),
  );
  const gamesWithFindings = new Set(mine.map((f) => f.replay_hash));

  const byCodeMap = new Map<string, { count: number; majors: number; games: Set<string> }>();
  const buckets = new Map<string, Set<string>>();
  for (const f of mine) {
    const e = byCodeMap.get(f.code) ?? { count: 0, majors: 0, games: new Set() };
    e.count++;
    if (f.severity === "major") e.majors++;
    e.games.add(f.replay_hash);
    byCodeMap.set(f.code, e);
    const key = `${f.code}:${Math.floor(f.start_s / RECURRING_BUCKET_S)}`;
    (buckets.get(key) ?? buckets.set(key, new Set()).get(key)!).add(f.replay_hash);
  }

  const recurring: RecurringPattern[] = [...buckets.entries()]
    .map(([key, replays]) => {
      const [code, bucket] = [key.slice(0, key.lastIndexOf(":")), Number(key.slice(key.lastIndexOf(":") + 1))];
      return {
        code,
        windowStartS: bucket * RECURRING_BUCKET_S,
        windowEndS: (bucket + 1) * RECURRING_BUCKET_S,
        games: replays.size,
        share: replays.size / inScope.length,
      };
    })
    .filter((p) => p.games >= RECURRING_MIN_GAMES && p.share >= RECURRING_MIN_SHARE)
    .sort((a, b) => b.games - a.games)
    .slice(0, RECURRING_TOP_N);

  return {
    player,
    games: inScope.length,
    wins,
    losses: inScope.length - wins - unknown,
    unknown,
    cleanGames: inScope.length - gamesWithFindings.size,
    byCode: [...byCodeMap.entries()]
      .map(([code, e]) => ({ code, count: e.count, majors: e.majors, games: e.games.size }))
      .sort((a, b) => b.count - a.count),
    recurring,
  };
}
