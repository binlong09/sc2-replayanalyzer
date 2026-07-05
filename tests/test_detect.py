import pytest

from sc2ra.detect import (
    Finding,
    detect_all,
    detect_floating,
    detect_supply_blocks,
    detect_worker_gaps,
)

GL = 22.4  # gameloops per second


def _snap(t_s, minerals, gas=0, supply=50):
    return {"gameloop": int(t_s * GL),
            "unspent_resources": {"minerals": minerals, "gas": gas},
            "supply": supply}


def _timeline(snaps, pid=1):
    return [{pid: s} for s in snaps]


class TestFloating:
    def test_sustained_float_flagged(self):
        snaps = [_snap(t, 300) for t in range(0, 120, 7)]
        snaps += [_snap(t, 900) for t in range(120, 200, 7)]
        snaps += [_snap(t, 200) for t in range(200, 260, 7)]
        f = detect_floating(_timeline(snaps), 1, game_length_s=260)
        assert len(f) == 1
        assert f[0].code == "floating_resources"
        assert f[0].start_s == pytest.approx(120, abs=8)
        assert f[0].end_s == pytest.approx(196, abs=8)
        assert f[0].data["peak_minerals"] == 900

    def test_brief_spike_not_flagged(self):
        """Banking for an expansion for a few seconds is normal."""
        snaps = [_snap(t, 300) for t in range(0, 120, 7)]
        snaps += [_snap(t, 700) for t in range(120, 135, 7)]  # ~15s spike
        snaps += [_snap(t, 200) for t in range(135, 200, 7)]
        assert detect_floating(_timeline(snaps), 1, game_length_s=200) == []

    def test_low_economy_never_flagged(self):
        snaps = [_snap(t, 450) for t in range(0, 300, 7)]
        assert detect_floating(_timeline(snaps), 1, game_length_s=300) == []

    def test_endgame_float_ignored(self):
        """Everyone floats while the game is being decided; skip the tail."""
        snaps = [_snap(t, 300) for t in range(0, 280, 7)]
        snaps += [_snap(t, 2000) for t in range(280, 300, 7)]
        assert detect_floating(_timeline(snaps), 1, game_length_s=300) == []

    def test_severity_scales_with_peak(self):
        snaps = [_snap(t, 1600) for t in range(60, 180, 7)]
        f = detect_floating(_timeline(snaps), 1, game_length_s=400)
        assert f[0].severity == "major"


class TestWorkerGaps:
    def test_steady_production_clean(self):
        births = [12 * i for i in range(50)]  # a worker every 12s to 9:48
        assert detect_worker_gaps(births, pid=1, race="Protoss",
                                  game_length_s=620) == []

    def test_stopping_workers_entirely_is_flagged(self):
        """The classic mistake: last probe at 5:00, none after, game runs on.
        There is no successor birth, so a pairwise-gap-only scan misses it."""
        births = [12 * i for i in range(26)]  # last birth at 5:00
        f = detect_worker_gaps(births, pid=1, race="Protoss", game_length_s=900)
        assert len(f) == 1
        assert f[0].code == "worker_gap"
        assert f[0].start_s == pytest.approx(300)
        assert f[0].severity == "major"
        assert "stopped" in f[0].message

    def test_gap_flagged(self):
        births = [12 * i for i in range(10)] + [108 + 60 + 12 * i for i in range(35)]
        f = detect_worker_gaps(births, pid=1, race="Protoss", game_length_s=600)
        assert len(f) == 1
        assert f[0].code == "worker_gap"
        assert f[0].start_s == pytest.approx(108)
        assert f[0].data["gap_s"] == pytest.approx(60)
        assert f[0].data["missed_workers"] == 4

    def test_zerg_batches_use_looser_threshold(self):
        """Zerg builds drones in larva batches; 30s between batches is fine."""
        births = []
        for batch_start in range(0, 580, 35):
            births += [batch_start, batch_start + 0.5, batch_start + 1]
        assert detect_worker_gaps(births, pid=1, race="Zerg",
                                  game_length_s=600) == []

    def test_saturation_stops_analysis(self):
        """After ~70 workers, stopping worker production is correct play."""
        births = [8 * i for i in range(72)]  # saturated by 9:36
        f = detect_worker_gaps(births, pid=1, race="Terran", game_length_s=1400)
        assert f == []

    def test_endgame_cut_ignored(self):
        births = [12 * i for i in range(20)]  # stops at 3:48, game ends 4:30
        f = detect_worker_gaps(births, pid=1, race="Protoss", game_length_s=270)
        assert f == []


class TestIntegration:
    def test_supply_blocks_from_fixture(self, pvt):
        """Aggression (pid 2) had a ~14s block at 0:21 and a ~21s one at 6:40."""
        f = detect_supply_blocks(pvt.players[2], game_length_s=534)
        assert all(isinstance(x, Finding) and x.code == "supply_block" for x in f)
        starts = [round(x.start_s) for x in f]
        assert any(19 <= s <= 23 for s in starts)
        assert any(398 <= s <= 402 for s in starts)
        # short 7s blips are not findings
        assert all(x.end_s - x.start_s >= 8 for x in f)

    def test_detect_all_runs_on_fixture(self, pvt):
        from sc2ra.events import build_events
        findings = detect_all(pvt, build_events(pvt))
        assert findings == sorted(findings, key=lambda f: (f.start_s, f.pid))
        codes = {f.code for f in findings}
        assert "supply_block" in codes
        for f in findings:
            assert f.severity in ("minor", "moderate", "major")
            assert f.message
