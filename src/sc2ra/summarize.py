"""Cross-game aggregation: what does this player keep doing wrong?

Consumes the JSON reports produced by batch mode and tallies one player's
findings across games - per-code counts, majors, and recurring patterns
(same mistake in the same 30s window across 3+ games, e.g. "supply blocked
~0:35 in 3 games" = a build-order flaw, not an in-game slip).
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

RECURRING_BUCKET_S = 30
RECURRING_MIN_GAMES = 3
RECURRING_MIN_SHARE = 0.2   # of analyzed games, else it's just base rate
RECURRING_TOP_N = 8
EARLY_GAME_S = 180          # a fixed-window pattern this early = build-order flaw


def load_reports(reports_dir: str | Path) -> list[dict[str, Any]]:
    reports = []
    for p in sorted(Path(reports_dir).glob("*.json")):
        with p.open(encoding="utf-8") as f:
            reports.append(json.load(f))
    return reports


def _find_me(report: dict, who: str) -> dict | None:
    for p in report["players"]:
        if p["name"].lower().startswith(who.lower()):
            return p
    return None


def summarize(reports: list[dict[str, Any]], who: str,
              min_build: int | None = None) -> dict[str, Any]:
    games = 0
    wins = 0
    clean = 0
    by_code: dict[str, dict[str, Any]] = {}
    buckets: dict[tuple[str, int], list[str]] = {}

    unknown = 0
    for report in reports:
        if "players" not in report or "findings" not in report:
            continue  # not one of our report files
        if min_build is not None and (report.get("base_build") or 0) < min_build:
            continue
        me = _find_me(report, who)
        if me is None:
            continue
        games += 1
        if me["result"] == "win":
            wins += 1
        elif me["result"] == "unknown":
            unknown += 1
        mine = [f for f in report["findings"] if f["pid"] == me["pid"]]
        if not mine:
            clean += 1
        for f in mine:
            entry = by_code.setdefault(f["code"], {"count": 0, "majors": 0, "games": set()})
            entry["count"] += 1
            entry["games"].add(report["replay"])
            if f["severity"] == "major":
                entry["majors"] += 1
            bucket = (f["code"], int(f["start_s"] // RECURRING_BUCKET_S))
            buckets.setdefault(bucket, []).append(report["replay"])

    if games == 0:
        raise ValueError(f"no analyzed games found for player {who!r}")

    recurring = []
    for (code, bucket), replays in sorted(buckets.items(), key=lambda kv: -len(set(kv[1]))):
        n = len(set(replays))
        if n >= RECURRING_MIN_GAMES and n / games >= RECURRING_MIN_SHARE:
            recurring.append({
                "code": code,
                "window_start_s": bucket * RECURRING_BUCKET_S,
                "window_end_s": (bucket + 1) * RECURRING_BUCKET_S,
                "games": n,
                "share": round(n / games, 2),
            })
    recurring = recurring[:RECURRING_TOP_N]

    for entry in by_code.values():
        entry["games"] = len(entry["games"])

    return {
        "player": who,
        "games": games,
        "wins": wins,
        "unknown_results": unknown,
        "clean_games": clean,
        "by_code": dict(sorted(by_code.items(), key=lambda kv: -kv[1]["count"])),
        "recurring": recurring,
    }


def _fmt(seconds: float) -> str:
    s = int(seconds)
    return f"{s // 60}:{s % 60:02d}"


def summary_to_text(s: dict[str, Any]) -> str:
    losses = s["games"] - s["wins"] - s["unknown_results"]
    record = f"{s['wins']}W-{losses}L"
    if s["unknown_results"]:
        record += f"-{s['unknown_results']}U"
    out = [
        f"=== {s['player']}: {s['games']} games ({record}), "
        f"{s['clean_games']} with clean macro ===",
        "",
    ]
    if not s["by_code"]:
        out.append("no findings recorded")
    for code, e in s["by_code"].items():
        per_game = e["count"] / s["games"]
        out.append(f"  {code:<20} {e['count']:>3} findings in {e['games']} games "
                   f"({e['majors']} major, {per_game:.1f}/game)")
    if s["recurring"]:
        out.append("")
        out.append("recurring patterns (same window across games):")
        for p in s["recurring"]:
            line = (f"  {p['code']} around {_fmt(p['window_start_s'])}-"
                    f"{_fmt(p['window_end_s'])} in {p['games']} games "
                    f"({int(p['share'] * 100)}%)")
            if p["window_start_s"] < EARLY_GAME_S:
                line += " - likely a build-order flaw, not an in-game slip"
            out.append(line)
    return "\n".join(out)
