import json
import re

import pytest

from sc2ra.analyze import analyze_replay
from sc2ra.render_html import render_html
from tests.conftest import PVT


@pytest.fixture(scope="module")
def report():
    if not PVT.exists():
        pytest.skip("fixture replay missing")
    return analyze_replay(PVT)


@pytest.fixture(scope="module")
def html(report):
    return render_html(report)


def test_selfcontained(html):
    """No CDN scripts/styles/fonts/fetches - the file must work offline.
    (The SVG xmlns constant is an identifier, not a network request.)"""
    assert re.search(r'(src|href)\s*=\s*["\']https?://', html) is None
    assert "fetch(" not in html
    assert "@import" not in html


def test_embedded_data_parses(html):
    m = re.search(r'id="report-data"[^>]*>(.*?)</script>', html, re.S)
    assert m, "embedded report JSON missing"
    data = json.loads(m.group(1))
    assert data["map"] == "Lost and Found LE"
    assert {p["pid"] for p in data["players"]} == {1, 2}
    assert len(data["timeseries"]["1"]) > 50, "viewer needs dense sampling"
    assert data["events"]
    assert data["findings"]


def test_players_and_findings_present(html):
    assert "Calm" in html and "Aggression" in html
    assert "supply blocked" in html


def test_no_script_injection_from_names(report):
    """Player names and unit names land inside JSON in a <script> block; a
    name containing </script> must not terminate the block early. The
    invariant: no literal '</' inside the JSON body."""
    hostile = {**report, "players": [dict(p) for p in report["players"]]}
    hostile["players"][0]["name"] = "evil</script><script>alert(1)"
    out = render_html(hostile)
    m = re.search(r'id="report-data"[^>]*>(.*?)</script>', out, re.S)
    body = m.group(1)
    assert "</" not in body
    data = json.loads(body)
    assert data["players"][0]["name"] == "evil</script><script>alert(1)"


def test_dark_mode_and_palette_roles(html):
    assert "prefers-color-scheme: dark" in html
    for token in ("--series-1", "--series-2", "--surface-1", "--critical"):
        assert token in html, token
