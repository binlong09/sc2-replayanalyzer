"""Build a flat, chronological Event stream from a parsed Zephyrus replay.

Zephyrus does not retain a queryable event log; the parse results live as
mutations on Player/GameObj (birth_time, death_time, killed_by,
abilities_used, _name_history, upgrades, _supply_blocks). This module
re-linearizes them into atomic Events. Rendering/aggregation is render.py's
job; detectors consume both Events and the timeline.

Times are gameloops (22.4 per in-game second).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

GAMELOOPS_PER_SECOND = 22.4

# Transient objects that would only be noise in a build/army stream.
NOISE_NAMES: frozenset[str] = frozenset({
    "Larva", "Egg", "Broodling", "BroodlingEscort", "Locust", "LocustMP",
    "LocustMPFlying", "AdeptPhaseShift", "KD8Charge", "AutoTurret",
    "ParasiticBombDummy", "MULE", "Interceptor",
})

# Kill lines where the victim is one of these are noise, not combat info.
NOISE_VICTIMS: frozenset[str] = NOISE_NAMES | frozenset({"MULE"})

EVENT_KINDS = (
    "unit",              # trained/warped unit completed (gameloop = birth)
    "building_started",  # construction began (init_time)
    "building_done",     # construction finished (birth_time)
    "morph",             # structure/unit changed identity (Gateway->WarpGate)
    "upgrade",           # research completed
    "ability",           # macro ability cast (chrono / MULE / scan / inject)
    "kill",              # pid's `name` killed opponent's `target`
    "supply_block",      # merged window; end_gameloop set
)


@dataclass(frozen=True, slots=True)
class Event:
    gameloop: int
    pid: int
    kind: str
    name: str
    target: str | None = None
    end_gameloop: int | None = None
    supply: int | None = None
    extra: dict[str, Any] = field(default_factory=dict)

    @property
    def time_s(self) -> float:
        return self.gameloop / GAMELOOPS_PER_SECOND

    @property
    def end_time_s(self) -> float | None:
        if self.end_gameloop is None:
            return None
        return self.end_gameloop / GAMELOOPS_PER_SECOND

    def to_dict(self) -> dict[str, Any]:
        d = {
            "time_s": round(self.time_s, 1),
            "gameloop": self.gameloop,
            "pid": self.pid,
            "kind": self.kind,
            "name": self.name,
        }
        if self.target is not None:
            d["target"] = self.target
        if self.end_gameloop is not None:
            d["end_time_s"] = round(self.end_time_s, 1)
        if self.supply is not None:
            d["supply"] = self.supply
        if self.extra:
            d.update(self.extra)
        return d


def _name_at(obj: Any, gameloop: int) -> str:
    """Object name at a gameloop; falls back to the final name."""
    try:
        name = obj.name_at_gameloop(gameloop)
    except Exception:
        name = None
    return name or obj.name


class _SupplyLookup:
    """Most-recent player supply at-or-before a gameloop, from the timeline."""

    def __init__(self, timeline: list[dict], pid: int):
        self._points: list[tuple[int, int]] = []
        for tick in timeline:
            ps = tick.get(pid)
            if not ps:
                continue
            # The gameloop-0 snapshot predates the first stats event and
            # reports supply 0; real supply is never 0, so drop such leaders.
            if not self._points and ps["supply"] == 0:
                continue
            self._points.append((ps["gameloop"], ps["supply"]))

    def at(self, gameloop: int) -> int | None:
        if not self._points:
            return None
        # Before the first stats snapshot (~7s) the starting supply hasn't
        # changed yet, so the first snapshot is the correct backfill.
        best = self._points[0][1]
        for gl, supply in self._points:
            if gl <= gameloop:
                best = supply
            else:
                break
        return best


def _is_building(obj: Any) -> bool:
    return "BUILDING" in obj.type


def _object_events(player: Any, supply: _SupplyLookup) -> list[Event]:
    events: list[Event] = []
    pid = player.player_id
    for obj in player.objects.values():
        birth = obj.birth_time
        init = obj.init_time
        first_name = _name_at(obj, init if init is not None else (birth or 0))

        if first_name in NOISE_NAMES:
            continue

        if _is_building(obj):
            if init is not None:
                events.append(Event(init, pid, "building_started", first_name,
                                    supply=supply.at(init)))
            if birth is not None:
                events.append(Event(birth, pid, "building_done",
                                    _name_at(obj, birth), supply=supply.at(birth)))
        elif birth is not None:
            events.append(Event(birth, pid, "unit", _name_at(obj, birth),
                                supply=supply.at(birth)))

        # Identity changes (Gateway->WarpGate, CC->Orbital, Lair->Hive, ...).
        # _name_history[0] is the original name; later entries are morphs.
        history = getattr(obj, "_name_history", None) or []
        for prev, entry in zip(history, history[1:]):
            if entry.name in NOISE_NAMES or _is_cosmetic_morph(prev.name, entry.name):
                continue
            events.append(Event(entry.gameloop, pid, "morph", entry.name,
                                target=prev.name, supply=supply.at(entry.gameloop)))
    return events


# Mode toggles that are gameplay micro, not build-order identity changes.
_COSMETIC_PAIRS: frozenset[frozenset[str]] = frozenset({
    frozenset(p) for p in (
        ("SupplyDepot", "SupplyDepotLowered"),
        ("WidowMine", "WidowMineBurrowed"),
        ("SiegeTank", "SiegeTankSieged"),
        ("Liberator", "LiberatorAG"),
        ("Hellion", "HellionTank"),
        ("VikingFighter", "VikingAssault"),
        ("Observer", "ObserverSiegeMode"),
        ("Overseer", "OverseerSiegeMode"),
    )
})


def _is_cosmetic_morph(a: str, b: str) -> bool:
    if frozenset((a, b)) in _COSMETIC_PAIRS:
        return True
    # Flying/landed toggles and burrow toggles collapse to the same base name.
    strip = lambda n: n.removesuffix("Flying").removesuffix("Burrowed")
    return strip(a) == strip(b)


# Mode-variant names -> the name a player would say ("WidowMineBurrowed"
# killed a probe reads as "WidowMine").
_MODE_VARIANTS: dict[str, str] = {
    "SupplyDepotLowered": "SupplyDepot",
    "SiegeTankSieged": "SiegeTank",
    "LiberatorAG": "Liberator",
    "VikingAssault": "VikingFighter",
    "ObserverSiegeMode": "Observer",
    "OverseerSiegeMode": "Overseer",
}


def normalize_name(name: str) -> str:
    name = name.removesuffix("Burrowed").removesuffix("Flying")
    return _MODE_VARIANTS.get(name, name)


def _kill_events(players: dict[int, Any], supply_by_pid: dict[int, _SupplyLookup]) -> list[Event]:
    """One event per attributed death: pid = killer's owner.

    Same-player 'kills' (MULE expiry credited to its Orbital, self-destructs)
    are excluded; unattributed deaths (killed_by=None) have no killer to
    credit and are skipped.
    """
    # killer GameObjs live in their owner's objects dict; build id->pid map.
    owner_of: dict[int, int] = {}
    for pid, player in players.items():
        for obj in player.objects.values():
            owner_of[id(obj)] = pid

    events: list[Event] = []
    for victim_pid, player in players.items():
        for obj in player.objects.values():
            killer = getattr(obj, "killed_by", None)
            if killer is None or obj.death_time is None:
                continue
            killer_pid = owner_of.get(id(killer))
            if killer_pid is None or killer_pid == victim_pid:
                continue
            victim_name = normalize_name(_name_at(obj, obj.death_time))
            if victim_name in NOISE_VICTIMS:
                continue
            events.append(Event(
                obj.death_time, killer_pid, "kill",
                normalize_name(_name_at(killer, obj.death_time)), target=victim_name,
                supply=supply_by_pid[killer_pid].at(obj.death_time),
            ))
    return events


def _ability_events(player: Any, supply: _SupplyLookup) -> list[Event]:
    events: list[Event] = []
    pid = player.player_id
    for obj in player.objects.values():
        for ability, target, gameloop in getattr(obj, "abilities_used", []):
            ability_name = getattr(ability, "name", str(ability))
            # Use the target's name at cast time: an inject at 3:04 targeted
            # a Hatchery even if that building is a Lair by game end.
            target_name = None
            if target is not None:
                target_name = _name_at(target, gameloop) if hasattr(target, "name") else None
            events.append(Event(gameloop, pid, "ability", ability_name,
                                target=target_name, supply=supply.at(gameloop),
                                extra={"caster": _name_at(obj, gameloop)}))
    return events


def _upgrade_events(player: Any, supply: _SupplyLookup) -> list[Event]:
    events: list[Event] = []
    for up in player.upgrades:
        try:
            gameloop = int(up.completed_at)
        except (TypeError, ValueError):
            continue
        events.append(Event(gameloop, player.player_id, "upgrade", up.name,
                            supply=supply.at(gameloop)))
    return events


def merge_windows(windows: list[dict], max_gap: int = 8) -> list[tuple[int, int]]:
    """Merge adjacent {'start','end'} gameloop windows.

    Zephyrus emits one window per ~7s stats interval, so a single sustained
    block arrives as contiguous chunks: (470,650),(650,806) -> (470,806).
    """
    merged: list[tuple[int, int]] = []
    for w in sorted(windows, key=lambda w: w["start"]):
        start, end = w["start"], w["end"]
        if end is None:
            continue
        if merged and start <= merged[-1][1] + max_gap:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return merged


def _supply_block_events(player: Any, supply: _SupplyLookup) -> list[Event]:
    windows = getattr(player, "_supply_blocks", None) or []
    return [
        Event(start, player.player_id, "supply_block", "SupplyBlock",
              end_gameloop=end, supply=supply.at(start))
        for start, end in merge_windows(windows)
    ]


def build_events(replay: Any) -> list[Event]:
    """All events for both players, sorted chronologically."""
    supply_by_pid = {pid: _SupplyLookup(replay.timeline, pid) for pid in replay.players}
    events: list[Event] = []
    for pid, player in replay.players.items():
        supply = supply_by_pid[pid]
        events += _object_events(player, supply)
        events += _ability_events(player, supply)
        events += _upgrade_events(player, supply)
        events += _supply_block_events(player, supply)
    events += _kill_events(replay.players, supply_by_pid)
    events.sort(key=lambda e: (e.gameloop, e.pid, e.kind, e.name))
    return events
