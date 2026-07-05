"""Orchestrate: parse -> events -> findings -> report (text or JSON-ready)."""
from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

from zephyrus_sc2_parser import parse_replay

from sc2ra.detect import Finding, detect_all
from sc2ra.events import Event, build_events
from sc2ra.render import fmt_time, render_game


TIMESERIES_SAMPLE_S = 30


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _timeseries(replay: Any, sample_s: float = TIMESERIES_SAMPLE_S) -> dict[int, list[dict[str, Any]]]:
    """Per-player sampled series. The genai coaching layer reads trends
    (worker curve, float curve, army value) from here instead of re-parsing;
    the HTML viewer requests a denser sampling."""
    from sc2ra.events import GAMELOOPS_PER_SECOND

    out: dict[int, list[dict[str, Any]]] = {pid: [] for pid in replay.players}
    next_sample = {pid: 0.0 for pid in replay.players}
    for tick in replay.timeline:
        for pid, ps in tick.items():
            t_s = ps["gameloop"] / GAMELOOPS_PER_SECOND
            if t_s < next_sample[pid]:
                continue
            next_sample[pid] = t_s + sample_s
            out[pid].append({
                "time_s": round(t_s, 1),
                "supply": ps["supply"],
                "supply_cap": ps["supply_cap"],
                "workers_active": ps["workers_active"],
                "minerals_floated": ps["unspent_resources"]["minerals"],
                "gas_floated": ps["unspent_resources"]["gas"],
                "mineral_income": ps["resource_collection_rate"]["minerals"],
                "gas_income": ps["resource_collection_rate"]["gas"],
                "army_value": ps["total_army_value"],
            })
    return out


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
        "replay_hash": _sha256(Path(path)),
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
        "timeseries": _timeseries(replay),
        "_replay": replay,
        "_events": events,
        "_findings": findings,
    }
    return report


def report_to_json_dict(report: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in report.items() if not k.startswith("_")}


VIEWER_SAMPLE_S = 5


def report_to_ingest_dict(report: dict[str, Any]) -> dict[str, Any]:
    """Payload for the web app: same report, denser timeseries (the web
    viewer charts want ~5s resolution, the coaching JSON keeps 30s)."""
    payload = report_to_json_dict(report)
    if "_replay" in report:
        payload = dict(payload)
        payload["timeseries"] = _timeseries(report["_replay"], VIEWER_SAMPLE_S)
    return payload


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


def resolve_player(report: dict[str, Any], who: str | None) -> int | None:
    """Resolve a --player value (pid or case-insensitive name prefix)."""
    if who is None:
        return None
    if who.isdigit() and int(who) in {p["pid"] for p in report["players"]}:
        return int(who)
    matches = [p["pid"] for p in report["players"]
               if p["name"].lower().startswith(who.lower())]
    if len(matches) != 1:
        names = ", ".join(f"{p['pid']}={p['name']}" for p in report["players"])
        raise ValueError(f"--player {who!r} does not match exactly one of: {names}")
    return matches[0]


def report_to_text(report: dict[str, Any], only_pid: int | None = None) -> str:
    replay = report["_replay"]
    stream = render_game(replay, report["_events"], only_pid=only_pid)
    findings = report["_findings"]
    if only_pid is not None:
        findings = [f for f in findings if f.pid == only_pid]
    return stream + "\n" + _findings_text(replay, findings)
