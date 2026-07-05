import pytest

from sc2ra.events import Event, build_events


@pytest.fixture(scope="module")
def pvt_events(pvt):
    return build_events(pvt)


def _of(events, pid, kind, name=None):
    return [
        e for e in events
        if e.pid == pid and e.kind == kind and (name is None or e.name == name)
    ]


def test_events_sorted_by_gameloop(pvt_events):
    loops = [e.gameloop for e in pvt_events]
    assert loops == sorted(loops)


def test_trained_workers_present(pvt_events):
    """The sc2tc extractor bug: init_time-only extraction lost every trained
    unit. The stream must contain the probes Calm actually built."""
    probes = _of(pvt_events, 1, "unit", "Probe")
    assert len(probes) >= 40  # Calm made 70 probes total (incl. 12 starting)
    starting = [e for e in probes if e.gameloop == 0]
    assert len(starting) == 12  # 2018 replay: 12 starting workers


def test_army_units_present(pvt_events):
    marines = _of(pvt_events, 2, "unit", "Marine")
    assert len(marines) >= 10
    stalkers = _of(pvt_events, 1, "unit", "Stalker")
    assert len(stalkers) >= 5


def test_buildings_have_started_and_done(pvt_events):
    started = _of(pvt_events, 2, "building_started", "Barracks")
    done = _of(pvt_events, 2, "building_done", "Barracks")
    assert started and done
    assert min(e.gameloop for e in done) > min(e.gameloop for e in started)


def test_kills_attributed(pvt_events):
    """Spike ground truth: WidowMine kills Probes at ~249s game time."""
    kills = _of(pvt_events, 2, "kill", "WidowMine")
    probe_kills = [e for e in kills if e.target == "Probe"]
    assert len(probe_kills) >= 3
    assert any(245 <= e.time_s <= 255 for e in probe_kills)


def test_no_same_player_kills(pvt_events):
    """MULE expiry is recorded as killed_by=own OrbitalCommand; must not
    appear as a combat kill."""
    orbital_kills = [e for e in pvt_events if e.kind == "kill" and e.name == "OrbitalCommand"]
    assert orbital_kills == []


def test_no_larva_noise(pvt_events, zvt):
    """No Larva/Egg/Broodling spam in production events. Kill events are
    exempt: a Broodling killing a Marine is real combat information."""
    from sc2ra.events import build_events as be
    zvt_events = be(zvt)
    for events in (pvt_events, zvt_events):
        names = {e.name for e in events
                 if e.kind in ("unit", "building_started", "building_done", "morph")}
        assert not names & {"Larva", "Egg", "Broodling", "MULE"}


def test_upgrades_present(pvt_events):
    ups = _of(pvt_events, 2, "upgrade")
    assert "Stimpack" in {e.name for e in ups}


def test_abilities_present(pvt_events):
    mules = _of(pvt_events, 2, "ability", "CalldownMULE")
    assert len(mules) >= 5
    chronos = _of(pvt_events, 1, "ability", "ChronoBoostEnergyCost")
    assert len(chronos) >= 1


def test_ability_target_named_at_cast_time(zvt):
    """An inject cast before the Hatchery->Lair morph must say 'Hatchery',
    not the building's final name."""
    from sc2ra.events import build_events as be
    events = be(zvt)
    zerg_pid = next(pid for pid, p in zvt.players.items() if p.race == "Zerg")
    morphs = [e for e in events
              if e.pid == zerg_pid and e.kind == "morph" and e.name == "Lair"]
    assert morphs, "fixture should contain a Lair morph"
    first_lair = min(e.gameloop for e in morphs)
    early_injects = [e for e in events
                     if e.pid == zerg_pid and e.kind == "ability"
                     and e.name == "SpawnLarva" and e.gameloop < first_lair]
    assert early_injects
    assert all(e.target != "Lair" for e in early_injects)


def test_supply_block_events(pvt_events):
    """Spike ground truth: Aggression (pid 2) blocked 35s total; first two
    raw windows (21,29)+(29,36) are contiguous and must merge."""
    blocks = _of(pvt_events, 2, "supply_block")
    assert blocks
    first = blocks[0]
    assert first.time_s == pytest.approx(21, abs=2)
    assert first.end_time_s == pytest.approx(36, abs=2)


def test_supply_attached_to_unit_events(pvt_events):
    probes = _of(pvt_events, 1, "unit", "Probe")
    late = [e for e in probes if e.time_s > 300]
    assert late and all(e.supply is not None and e.supply > 40 for e in late)


def test_starting_worker_supply_backfilled(pvt_events):
    """Events before the first ~7s stats snapshot use its supply, not 0."""
    starting = [e for e in _of(pvt_events, 1, "unit", "Probe") if e.gameloop == 0]
    assert all(e.supply == 12 for e in starting)


def test_event_time_property():
    e = Event(gameloop=224, pid=1, kind="unit", name="Probe")
    assert e.time_s == pytest.approx(10.0)
