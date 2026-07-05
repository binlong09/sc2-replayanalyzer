import json

import pytest

from sc2ra.analyze import analyze_replay, report_to_json_dict, report_to_text
from tests.conftest import PVT


@pytest.fixture(scope="module")
def report():
    if not PVT.exists():
        pytest.skip("fixture replay missing")
    return analyze_replay(PVT)


def test_report_json_serializable(report):
    payload = report_to_json_dict(report)
    text = json.dumps(payload)
    assert "_replay" not in payload and "_events" not in payload
    round_tripped = json.loads(text)
    assert round_tripped["map"] == "Lost and Found LE"
    assert round_tripped["winner_pid"] == 1
    assert {p["result"] for p in round_tripped["players"]} == {"win", "loss"}


def test_report_events_and_findings_populated(report):
    assert len(report["events"]) > 100
    assert any(f["code"] == "supply_block" for f in report["findings"])
    kinds = {e["kind"] for e in report["events"]}
    assert {"unit", "building_started", "kill", "upgrade", "ability"} <= kinds


def test_text_report_structure(report):
    text = report_to_text(report)
    assert "Lost and Found LE" in text
    assert "--- Player 1: Calm (Protoss) ---" in text
    assert "=== Findings ===" in text
    assert "supply blocked" in text


def test_too_short_game_text():
    """A loading-screen leave must not read as 'clean macro game'."""
    from types import SimpleNamespace
    from sc2ra.analyze import _findings_text
    replay = SimpleNamespace(metadata={"game_length": 0}, players={})
    text = _findings_text(replay, [])
    assert "too short" in text
    assert "clean macro" not in text


def test_worker_singular_plural(report):
    text = report_to_text(report)
    assert "1 workers missed" not in text
