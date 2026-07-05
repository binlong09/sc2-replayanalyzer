"""Shared fixtures: parse real replays once per session.

Fixture replays live in the s2protocol-upstream sibling checkout (pro 1v1
games, builds 64469-71663). Parsing is deterministic, so tests may assert
exact values spot-checked by hand.
"""
from pathlib import Path

import pytest

from zephyrus_sc2_parser import parse_replay

FIXTURE_DIR = Path(__file__).resolve().parents[2] / "s2protocol-upstream" / "tests" / "s2replaystatsdata"

PVT = FIXTURE_DIR / "2018-12-01_P_Calm_VS_T_Aggression.SC2Replay"
ZVT = FIXTURE_DIR / "2018_11_20_Z_Railgan_VS_T_IIIIIIIIIIII.SC2Replay"


def _parse(path: Path):
    if not path.exists():
        pytest.skip(f"fixture replay missing: {path}")
    return parse_replay(str(path), local=True, tick=112, network=False)


@pytest.fixture(scope="session")
def pvt():
    """PvT: Calm (P, pid 1) vs Aggression (T, pid 2), 534s, winner pid 1."""
    return _parse(PVT)


@pytest.fixture(scope="session")
def zvt():
    """ZvT: Railgan (Z) vs IIIIIIIIIIII (T), 592s."""
    return _parse(ZVT)
