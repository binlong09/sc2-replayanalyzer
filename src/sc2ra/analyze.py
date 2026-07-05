"""Orchestrate: parse -> events -> findings -> report (text or JSON-ready)."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from zephyrus_sc2_parser import parse_replay

from sc2ra.detect import Finding, detect_all
from sc2ra.events import Event, build_events
from sc2ra.render import fmt_time, render_game


def analyze_replay(path: str | Path, *, network: bool = False) -> dict[str, Any]:
    """Full analysis of one replay. Returns a JSON-serializable report plus
    the live objects under private keys for text rendering."""
    replay = parse_replay(str(path), local=True, tick=112, network=network)
    events = build_events(replay)
    findings = detect_all(replay, events)

    meta = replay.metadata
    played_at = meta.get("played_at")
    report: dict[str, Any] = {
        "replay": str(path),
        "map": meta.get("map"),
        "played_at": played_at.isoformat() if hasattr(played_at, "isoformat") else str(played_at),
        "game_length_s": meta.get("game_length"),
        "base_build": meta.get("base_build"),
        "winner_pid": meta.get("winner"),
        "players": [
            {
                "pid": pid,
                "name": p.name,
                "race": p.race,
                "mmr": (replay.summary.get("mmr") or {}).get(pid),
                "apm": (replay.summary.get("apm") or {}).get(pid),
                "result": ("win" if meta.get("winner") == pid
                           else "loss" if meta.get("winner") is not None else "unknown"),
            }
            for pid, p in replay.players.items()
        ],
        "events": [e.to_dict() for e in events],
        "findings": [f.to_dict() for f in findings],
        "_replay": replay,
        "_events": events,
        "_findings": findings,
    }
    return report


def report_to_json_dict(report: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in report.items() if not k.startswith("_")}


MIN_ANALYSIS_S = 60  # below this, "no findings" means "nothing to analyze"


def _findings_text(replay: Any, findings: list[Finding]) -> str:
    out = ["", "=== Findings ==="]
    game_length_s = replay.metadata.get("game_length") or 0
    if not findings and game_length_s < MIN_ANALYSIS_S:
        out.append(f"(game too short to analyze - {fmt_time(game_length_s)})")
    elif not findings:
        out.append("(none - clean macro game)")
    for pid, player in replay.players.items():
        mine = [f for f in findings if f.pid == pid]
        if not mine:
            continue
        out.append(f"\nPlayer {pid}: {player.name} ({player.race})")
        for f in mine:
            out.append(f"  [{f.severity:<8}] {fmt_time(f.start_s):>6}  {f.message}")
    return "\n".join(out)


def report_to_text(report: dict[str, Any]) -> str:
    replay = report["_replay"]
    stream = render_game(replay, report["_events"])
    return stream + "\n" + _findings_text(replay, report["_findings"])
