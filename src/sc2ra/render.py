"""Render Event streams as human-readable text.

Line format:  <mm:ss>  <supply>  <text>
Aggregation: consecutive identical production events in the same second
collapse to "Name xN"; kills by the same unit type on the same victim type
within a 5s window collapse to "Killer killed N Victims".
"""
from __future__ import annotations

import re

from sc2ra.events import Event

# Default stream: build-order style. building_done is available in JSON but
# suppressed in text - build orders are read by start times.
DEFAULT_KINDS = ("unit", "building_started", "morph", "upgrade", "ability",
                 "kill", "supply_block")

_FRIENDLY: dict[str, str] = {
    "ChronoBoostEnergyCost": "Chrono Boost",
    "CalldownMULE": "MULE",
    "ScannerSweep": "Scan",
    "SupplyDrop": "Supply Drop",
    "SpawnLarva": "Inject",
    "NexusMassRecall": "Mass Recall",
    "BatteryOvercharge": "Battery Overcharge",
    "PunisherGrenades": "Concussive Shells",
    "ShieldWall": "Combat Shield",
    "BlinkTech": "Blink",
    "WarpGateResearch": "Warp Gate",
    "Charge": "Charge",
    "zerglingmovementspeed": "Metabolic Boost",
    "GlialReconstitution": "Glial Reconstitution",
    "InterferenceMatrix": "Interference Matrix",
}

_LEVEL_UPGRADE = re.compile(
    r"^(Protoss|Terran|Zerg)(Ground|Air|Infantry|Vehicle|VehicleAndShip|Ship|Flyer|Melee|Missile)?"
    r"(Weapons|Armors?|Plating|Attacks|Shields)Level(\d)$"
)


def pretty_name(name: str) -> str:
    if name in _FRIENDLY:
        return _FRIENDLY[name]
    m = _LEVEL_UPGRADE.match(name)
    if m:
        _, domain, kind, level = m.groups()
        domain = re.sub(r"(?<!^)(?=[A-Z])", " ", domain) + " " if domain else ""
        return f"+{level} {domain}{kind}"
    return name


def fmt_time(seconds: float) -> str:
    s = int(seconds)
    return f"{s // 60}:{s % 60:02d}"


def _plural(name: str, count: int) -> str:
    return name if count == 1 else f"{name}s"


def _agg_key(e: Event) -> tuple:
    return (e.pid, e.kind, e.name, e.target)


def _agg_window_s(e: Event) -> float:
    return 5.0 if e.kind == "kill" else 1.0


def _line_text(e: Event, count: int) -> str:
    if e.kind == "kill":
        return f"{e.name} killed {count} {_plural(e.target, count)}"
    if e.kind == "supply_block":
        dur = int(round(e.end_time_s - e.time_s))
        return f"SUPPLY BLOCKED {fmt_time(e.time_s)}-{fmt_time(e.end_time_s)} ({dur}s)"
    if e.kind == "morph":
        return f"{e.target} -> {e.name}" + (f" x{count}" if count > 1 else "")
    if e.kind == "upgrade":
        return f"{pretty_name(e.name)} (research done)"
    if e.kind == "ability":
        text = pretty_name(e.name)
        if e.target:
            text += f" -> {e.target}"
        return text + (f" x{count}" if count > 1 else "")
    if e.kind == "building_done":
        return f"{e.name} (done)" + (f" x{count}" if count > 1 else "")
    # unit / building_started
    return e.name + (f" x{count}" if count > 1 else "")


def render_stream(events: list[Event], pid: int,
                  kinds: tuple[str, ...] = DEFAULT_KINDS) -> str:
    mine = [e for e in events if e.pid == pid and e.kind in kinds]
    lines: list[str] = []
    i = 0
    while i < len(mine):
        e = mine[i]
        count = 1
        window = _agg_window_s(e)
        j = i + 1
        while (j < len(mine) and _agg_key(mine[j]) == _agg_key(e)
               and mine[j].time_s - e.time_s < window):
            count += 1
            j += 1
        supply = e.supply if e.supply is not None else 0
        lines.append(f"{fmt_time(e.time_s):>6}  {supply:>3}  {_line_text(e, count)}")
        i = j
    return "\n".join(lines)


def render_game(replay, events: list[Event], only_pid: int | None = None) -> str:
    """Full text report header + one stream section per player (or just
    `only_pid`'s)."""
    meta = replay.metadata
    out: list[str] = []
    matchup = " vs ".join(
        f"{p.name} ({p.race}{', winner' if meta.get('winner') == pid else ''})"
        for pid, p in replay.players.items()
    )
    out.append(f"{meta.get('map', '?')} - {matchup}")
    out.append(f"length {fmt_time(meta.get('game_length', 0))}, "
               f"build {meta.get('base_build', '?')}, played {meta.get('played_at', '?')}")
    for pid, p in replay.players.items():
        if only_pid is not None and pid != only_pid:
            continue
        out.append("")
        out.append(f"--- Player {pid}: {p.name} ({p.race}) ---")
        out.append(render_stream(events, pid))
    return "\n".join(out)
