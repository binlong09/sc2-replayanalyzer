import pytest

from sc2ra.summarize import summarize, summary_to_text


_seq = 0


def _report(name="Katherine", result="win", played_at="2026-07-01T10:00:00",
            findings=None, game_length_s=600, opp_race="Zerg"):
    global _seq
    _seq += 1
    return {
        "replay": f"C:/replays/game{_seq}.SC2Replay",
        "map": "TestMap LE",
        "played_at": played_at,
        "game_length_s": game_length_s,
        "base_build": 97425,
        "winner_pid": 1 if result == "win" else 2,
        "players": [
            {"pid": 1, "name": name, "race": "Protoss", "mmr": 4500, "apm": 200, "result": result},
            {"pid": 2, "name": "Opp", "race": opp_race, "mmr": 4500, "apm": 200,
             "result": "loss" if result == "win" else "win"},
        ],
        "findings": findings if findings is not None else [],
    }


def _f(code, start_s, severity="moderate", pid=1):
    return {"code": code, "pid": pid, "start_s": start_s, "end_s": start_s + 15,
            "severity": severity, "message": f"{code} at {start_s}"}


class TestSummarize:
    def test_basic_tally(self):
        reports = [
            _report(findings=[_f("supply_block", 35), _f("worker_gap", 100, "minor")]),
            _report(result="loss", findings=[_f("supply_block", 33, "major")]),
            _report(findings=[]),
        ]
        s = summarize(reports, "Katherine")
        assert s["games"] == 3
        assert s["wins"] == 2
        assert s["by_code"]["supply_block"]["count"] == 2
        assert s["by_code"]["supply_block"]["majors"] == 1
        assert s["by_code"]["worker_gap"]["count"] == 1
        assert s["clean_games"] == 1

    def test_only_my_findings_counted(self):
        reports = [_report(findings=[_f("supply_block", 35, pid=2)])]
        s = summarize(reports, "Katherine")
        assert s["by_code"] == {}

    def test_early_supply_block_pattern(self):
        """3+ games blocked in the same 30s bucket -> recurring pattern."""
        reports = [_report(findings=[_f("supply_block", t)]) for t in (33, 35, 41)]
        s = summarize(reports, "Katherine")
        pats = s["recurring"]
        assert any(p["code"] == "supply_block" and p["games"] == 3 for p in pats)

    def test_low_share_pattern_suppressed(self):
        """3 games in the same bucket out of 30 is base rate, not a pattern."""
        reports = [_report(findings=[_f("worker_gap", 35)]) for _ in range(3)]
        reports += [_report() for _ in range(27)]
        s = summarize(reports, "Katherine")
        assert s["recurring"] == []

    def test_min_build_filter(self):
        old = _report(findings=[_f("supply_block", 35)])
        old["base_build"] = 89165
        new = _report()
        s = summarize([old, new], "Katherine", min_build=97364)
        assert s["games"] == 1
        assert s["by_code"] == {}

    def test_name_matching_case_insensitive_prefix(self):
        reports = [_report()]
        assert summarize(reports, "kath")["games"] == 1
        assert summarize(reports, "KATHERINE")["games"] == 1

    def test_player_absent_games_skipped(self):
        reports = [_report(), _report(name="SomeoneElse")]
        s = summarize(reports, "Katherine")
        assert s["games"] == 1

    def test_unknown_results_not_counted_as_losses(self):
        reports = [_report(), _report()]
        reports[1]["players"][0]["result"] = "unknown"
        reports[1]["winner_pid"] = None
        s = summarize(reports, "Katherine")
        assert s["wins"] == 1 and s["unknown_results"] == 1
        assert "1W-0L-1U" in summary_to_text(s)

    def test_foreign_json_ignored(self):
        s = summarize([_report(), {"some": "other file"}], "Katherine")
        assert s["games"] == 1

    def test_no_matching_games_raises(self):
        with pytest.raises(ValueError):
            summarize([_report()], "nobody")

    def test_text_output(self):
        reports = [
            _report(findings=[_f("supply_block", 35, "major")]),
            _report(result="loss", findings=[_f("supply_block", 36)]),
            _report(findings=[_f("supply_block", 30)]),
        ]
        text = summary_to_text(summarize(reports, "Katherine"))
        assert "3 games" in text
        assert "supply_block" in text
        assert "0:30-1:00" in text  # recurring bucket rendered as a window
