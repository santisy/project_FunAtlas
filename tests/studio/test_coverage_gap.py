"""Public review coverage must include every game, even those with no returned rows."""

import json
import re
import socket
import sqlite3
from pathlib import Path

import pytest

from research.data_recovery import coverage_gap as gap


@pytest.fixture(scope="module")
def games():
    original = Path.open

    def public_only(path, *args, **kwargs):
        assert ".cache" not in path.parts
        return original(path, *args, **kwargs)

    def blocked(*args, **kwargs):
        pytest.fail("Public replay attempted network or database access")

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(Path, "open", public_only)
        patch.setattr(socket.socket, "connect", blocked)
        patch.setattr(sqlite3, "connect", blocked)
        return gap.replay("reach")


@pytest.fixture(scope="module")
def report(games):
    return gap.aggregate("reach", games)


def test_every_grouping_reconciles_to_the_same_titles_and_notes(report):
    total = report["total"]
    assert total["games"] == 7300
    assert (total["parent_notes"], total["notes"]) == (13848, 14907)
    for name in ("by_genre", "by_supply", "by_capture", "by_parent_notes", "by_plan"):
        groups = report[name].values()
        for key, count in total.items():
            assert sum(g[key] for g in groups) == count, (name, key)
        for g in groups:
            assert g["zero"] + g["one"] + g["two_to_nine"] + g["ten_plus"] == g["games"]
            assert g["parent_zero"] - g["zero"] == g["first"]
            assert g["usable_zero"] <= g["unchanged_zero"] <= g["zero"]
    info, _ = gap.edition.read("reach")
    for k, g in report["by_genre"].items():
        expected = info["by_genre"][k]
        for field in ("games", "captured", "unchanged", "first", "zero", "one", "ten_plus"):
            assert g[field] == expected[field]
        assert g["new_topic"] == expected["with_new_topic"]
        assert g["notes"] == expected["reviews"]


def test_empty_capture_edited_only_and_index_eligibility_are_distinct(report):
    total = report["total"]
    assert (total["no_raw"], total["no_capture"], total["no_unchanged"]) == (235, 236, 281)
    assert (total["edited"], total["edited_notes"]) == (73708, 3292)
    assert (total["parent_unchanged_zero"], total["unchanged_zero"]) == (2943, 2666)
    assert (total["usable_zero"], total["ten_usable_zero"], total["ten_usable_one"]) == (
        2584,
        1219,
        1404,
    )
    supply = report["by_supply"]
    assert supply["edited_only"]["games"] == 45
    assert supply["edited_only"]["parent_zero"] == 39
    assert supply["no_passage"]["games"] == 85
    assert supply["no_passage"]["zero"] == 82
    assert [supply[k]["zero"] for k in gap.SUPPLY] == [235, 1, 39, 82, 152, 1958, 474]
    assert [report["by_capture"][k]["games"] for k in ("0", "1", "2–9", "10–99", "100+")] == [
        236,
        287,
        1315,
        3297,
        2165,
    ]


def test_study_exclusions_partition_passages_and_use_the_study_window(report):
    s = report["empty_study"]
    assert (s["no_capture"], s["no_candidate"], s["no_draw"], s["drawn"]) == (236, 71, 127, 2507)
    assert sum(s[k] for k in ("no_capture", "no_candidate", "no_draw", "drawn")) == 2941
    assert sum(s["outcomes"].values()) == s["draws"] == 11627
    assert s["outcomes"]["published"] == 0
    assert s["outcomes"]["filtered"] == 4858


def test_reports_are_a_subset_of_notes_and_new_topic_counts_are_per_game(report):
    total = report["total"]
    assert (total["parent_with_report"], total["with_report"]) == (2304, 2727)
    assert total["with_report_or_new_topic"] == 2886
    assert (total["gain"], total["first"], total["gained_report"]) == (948, 277, 676)
    assert (total["new_topic"], total["new_pairs"], total["gained_report_or_topic"]) == (
        757,
        808,
        892,
    )
    first = report["by_parent_notes"]["0"]
    assert (first["one"], first["two_to_nine"], first["new_topic"]) == (253, 24, 277)
    assert first["gained_report"] == 195


def test_lookup_only_emits_counts_and_group_labels(games, monkeypatch, capsys):
    app = next(k for k, g in games.items() if not g.notes and g.study_draws)
    monkeypatch.setattr(gap, "replay", lambda name: games)
    gap.main(["reach", "--app", str(app)])
    result = json.loads(capsys.readouterr().out)
    assert result["notes"] == 0
    assert sum(result["study_outcomes"].values()) == result["study_draws"] > 0
    assert result["supply"] in gap.SUPPLY
    assert {k for k, v in result.items() if type(v) is not int} == {
        "supply",
        "genre",
        "plan",
        "study_outcomes",
    }
    assert "app" not in result
    with pytest.raises(SystemExit):
        gap.main(["reach", "--app", "-1"])


def test_report_reproduces_and_links_to_public_inputs(report):
    text = gap.render(report)
    assert text.encode() == gap.REPORT.read_bytes()
    for target in re.findall(r"\]\(([^)]+)\)", text):
        assert (gap.REPORT.parent / target).exists()


def test_aggregate_json_contains_only_counts_and_group_labels(games, report, monkeypatch, capsys):
    monkeypatch.setattr(gap, "replay", lambda name: games)
    gap.main(["reach", "--json"])
    public = json.loads(capsys.readouterr().out)
    assert public == report
    for k, rows in public.items():
        if k.startswith("by_"):
            assert all(type(v) is int for row in rows.values() for v in row.values())
            assert all("app" not in row for row in rows.values())


def test_another_named_edition_keeps_the_parent_supply(report):
    earlier = gap.aggregate("breadth", gap.replay("breadth"))
    assert earlier["total"]["first"] == 123
    assert earlier["total"]["zero"] == 3095
    for name, values in earlier["by_supply"].items():
        assert values["parent_zero"] == report["by_supply"][name]["parent_zero"]
    assert "editions/breadth.json" in gap.render(earlier)


def test_modified_study_ledger_is_rejected(monkeypatch):
    monkeypatch.setattr(gap.capture_depth, "BASELINE_SHA256", "0" * 64)
    with pytest.raises(ValueError, match="Changed study ledger"):
        gap.study()
