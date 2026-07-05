import re

import pytest

from sc2ra.events import build_events
from sc2ra.render import fmt_time, pretty_name, render_stream


@pytest.fixture(scope="module")
def pvt_streams(pvt):
    events = build_events(pvt)
    return {pid: render_stream(events, pid) for pid in (1, 2)}


def test_fmt_time():
    assert fmt_time(0) == "0:00"
    assert fmt_time(69.6) == "1:09"
    assert fmt_time(600) == "10:00"


def test_pretty_name_upgrades():
    assert pretty_name("ProtossGroundWeaponsLevel1") == "+1 Ground Weapons"
    assert pretty_name("TerranInfantryArmorsLevel3") == "+3 Infantry Armors"
    assert pretty_name("PunisherGrenades") == "Concussive Shells"
    assert pretty_name("ProtossShieldsLevel1") == "+1 Shields"
    assert pretty_name("ChronoBoostEnergyCost") == "Chrono Boost"
    assert pretty_name("CalldownMULE") == "MULE"
    assert pretty_name("Stimpack") == "Stimpack"


def test_stream_lines_have_time_and_supply(pvt_streams):
    line_re = re.compile(r"^\s*\d+:\d{2}\s+\d+\s+\S")
    lines = [l for l in pvt_streams[1].splitlines() if l.strip()]
    assert len(lines) > 30
    assert all(line_re.match(l) for l in lines), [l for l in lines if not line_re.match(l)][:3]


def test_starting_workers_aggregated(pvt_streams):
    """12 starting probes on one line, not 12 lines."""
    assert re.search(r"0:00\s+\d+\s+Probe x12", pvt_streams[1])
    assert pvt_streams[1].count("Probe x12") == 1


def test_kills_aggregated(pvt_streams):
    """The widow mine hit at ~4:09 killed 5 probes in one shot."""
    assert re.search(r"WidowMine killed 5 Probes", pvt_streams[2])


def test_supply_block_rendered(pvt_streams):
    """Two contiguous ~7s raw windows must merge into one ~14s block line
    starting at 0:21, with no separate block starting at ~0:29."""
    assert re.search(r"SUPPLY BLOCKED 0:21-0:3[56] \(1[45]s\)", pvt_streams[2])
    assert "BLOCKED 0:29" not in pvt_streams[2]


def test_building_shown_at_start_time(pvt_streams):
    # Aggression's first depot starts before 0:25 in this replay
    m = re.search(r"(\d+):(\d{2})\s+\d+\s+SupplyDepot", pvt_streams[2])
    assert m, "no SupplyDepot line"
    assert int(m.group(1)) * 60 + int(m.group(2)) < 25


def test_no_building_done_lines_by_default(pvt_streams):
    assert "(done)" not in pvt_streams[1]


def test_chrono_and_mule_rendered(pvt_streams):
    assert "Chrono Boost" in pvt_streams[1]
    assert "MULE" in pvt_streams[2]
