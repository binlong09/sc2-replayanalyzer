"""Rule-based macro-mistake detection.

Every detector is deterministic and threshold-driven; thresholds are module
constants so the GM owner can tune them. Detectors return Findings - the
"what went wrong, when" layer. Coaching prose on top of findings is a later,
genai-driven phase.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from sc2ra.events import GAMELOOPS_PER_SECOND, Event, merge_windows

# -- thresholds (seconds / resources) ---------------------------------------

SUPPLY_BLOCK_MIN_S = 8          # blocks shorter than this are noise
SUPPLY_BLOCK_MODERATE_S = 12
SUPPLY_BLOCK_MAJOR_S = 20

FLOAT_MINERALS = 600            # unspent minerals considered "floating"
FLOAT_GAS = 600
FLOAT_MIN_DURATION_S = 25       # must be sustained this long
FLOAT_MAJOR_PEAK = 1200
FLOAT_MODERATE_PEAK = 800
ENDGAME_SKIP_S = 30             # everyone floats while the game is decided

WORKER_GAP_S = {"Protoss": 25, "Terran": 25, "Zerg": 40}
WORKER_BUILD_S = 12
WORKER_SATURATION_COUNT = 66    # ~3 bases fully saturated
WORKER_ANALYSIS_END_S = 600     # macro phase; late-game cuts are strategy


@dataclass(frozen=True, slots=True)
class Finding:
    code: str
    pid: int
    start_s: float
    end_s: float
    severity: str               # 'minor' | 'moderate' | 'major'
    message: str
    data: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "pid": self.pid,
            "start_s": round(self.start_s, 1),
            "end_s": round(self.end_s, 1),
            "severity": self.severity,
            "message": self.message,
            **({"data": self.data} if self.data else {}),
        }


def _fmt(seconds: float) -> str:
    s = int(seconds)
    return f"{s // 60}:{s % 60:02d}"


# -- supply blocks -----------------------------------------------------------

def detect_supply_blocks(player: Any, game_length_s: float) -> list[Finding]:
    findings = []
    windows = getattr(player, "_supply_blocks", None) or []
    for start_gl, end_gl in merge_windows(windows):
        start_s = start_gl / GAMELOOPS_PER_SECOND
        end_s = end_gl / GAMELOOPS_PER_SECOND
        duration = end_s - start_s
        if duration < SUPPLY_BLOCK_MIN_S:
            continue
        if duration >= SUPPLY_BLOCK_MAJOR_S:
            severity = "major"
        elif duration >= SUPPLY_BLOCK_MODERATE_S:
            severity = "moderate"
        else:
            severity = "minor"
        findings.append(Finding(
            "supply_block", player.player_id, start_s, end_s, severity,
            f"supply blocked for {int(round(duration))}s "
            f"({_fmt(start_s)}-{_fmt(end_s)})",
            {"duration_s": round(duration, 1)},
        ))
    return findings


# -- floating resources -------------------------------------------------------

def _player_snapshots(timeline: list[dict], pid: int) -> list[dict]:
    return [tick[pid] for tick in timeline if tick.get(pid)]


def detect_floating(timeline: list[dict], pid: int,
                    game_length_s: float) -> list[Finding]:
    """Sustained windows of unspent minerals or gas above threshold."""
    cutoff_s = game_length_s - ENDGAME_SKIP_S
    findings: list[Finding] = []
    run: list[dict] = []

    def close_run():
        if not run:
            return
        start_s = run[0]["gameloop"] / GAMELOOPS_PER_SECOND
        end_s = run[-1]["gameloop"] / GAMELOOPS_PER_SECOND
        if end_s - start_s < FLOAT_MIN_DURATION_S:
            return
        peak_m = max(s["unspent_resources"]["minerals"] for s in run)
        peak_g = max(s["unspent_resources"]["gas"] for s in run)
        peak = max(peak_m, peak_g)
        if peak >= FLOAT_MAJOR_PEAK:
            severity = "major"
        elif peak >= FLOAT_MODERATE_PEAK:
            severity = "moderate"
        else:
            severity = "minor"
        what = []
        if peak_m >= FLOAT_MINERALS:
            what.append(f"{peak_m} minerals")
        if peak_g >= FLOAT_GAS:
            what.append(f"{peak_g} gas")
        findings.append(Finding(
            "floating_resources", pid, start_s, end_s, severity,
            f"floated up to {' and '.join(what)} for "
            f"{int(round(end_s - start_s))}s ({_fmt(start_s)}-{_fmt(end_s)})",
            {"peak_minerals": peak_m, "peak_gas": peak_g},
        ))

    for snap in _player_snapshots(timeline, pid):
        t_s = snap["gameloop"] / GAMELOOPS_PER_SECOND
        res = snap["unspent_resources"]
        floating = res["minerals"] >= FLOAT_MINERALS or res["gas"] >= FLOAT_GAS
        if floating and t_s <= cutoff_s:
            run.append(snap)
        else:
            close_run()
            run = []
    close_run()
    return findings


# -- worker production gaps ----------------------------------------------------

def detect_worker_gaps(worker_birth_s: list[float], pid: int, race: str,
                       game_length_s: float) -> list[Finding]:
    """Gaps between consecutive worker completions during the macro phase.

    Analysis stops at saturation (~66 workers), at WORKER_ANALYSIS_END_S, and
    before the game's final stretch - a worker cut at the end is strategy,
    not a mistake.
    """
    threshold = WORKER_GAP_S.get(race, 25)
    births = sorted(worker_birth_s)[:WORKER_SATURATION_COUNT]
    end_of_analysis = min(WORKER_ANALYSIS_END_S, game_length_s - threshold)

    findings = []
    for prev, nxt in zip(births, births[1:]):
        if prev > end_of_analysis:
            break
        gap = min(nxt, end_of_analysis + threshold) - prev
        if gap < threshold:
            continue
        missed = int(gap // WORKER_BUILD_S) - 1
        findings.append(Finding(
            "worker_gap", pid, prev, nxt,
            "major" if missed >= 4 else "moderate" if missed >= 2 else "minor",
            f"no worker finished for {int(round(gap))}s after {_fmt(prev)} "
            f"(~{missed} worker{'s' if missed != 1 else ''} missed)",
            {"gap_s": round(gap, 1), "missed_workers": missed},
        ))

    # Tail: production stopped entirely. The last birth has no successor, so
    # the pairwise scan above cannot see this - the most classic macro
    # mistake of all.
    if births and len(births) < WORKER_SATURATION_COUNT:
        last = births[-1]
        tail = end_of_analysis - last
        if tail >= threshold and last <= end_of_analysis:
            missed = int(tail // WORKER_BUILD_S) - 1
            findings.append(Finding(
                "worker_gap", pid, last, end_of_analysis,
                "major" if missed >= 4 else "moderate" if missed >= 2 else "minor",
                f"stopped worker production at {_fmt(last)} "
                f"(~{missed} worker{'s' if missed != 1 else ''} missed by {_fmt(end_of_analysis)})",
                {"gap_s": round(tail, 1), "missed_workers": missed, "tail": True},
            ))
    return findings


# -- orchestration ---------------------------------------------------------------

WORKER_NAMES = frozenset({"Probe", "SCV", "Drone"})


def detect_all(replay: Any, events: list[Event]) -> list[Finding]:
    game_length_s = replay.metadata.get("game_length", 0)
    findings: list[Finding] = []
    for pid, player in replay.players.items():
        findings += detect_supply_blocks(player, game_length_s)
        findings += detect_floating(replay.timeline, pid, game_length_s)
        worker_births = [e.time_s for e in events
                         if e.pid == pid and e.kind == "unit" and e.name in WORKER_NAMES]
        findings += detect_worker_gaps(worker_births, pid, player.race, game_length_s)
    findings.sort(key=lambda f: (f.start_s, f.pid))
    return findings
