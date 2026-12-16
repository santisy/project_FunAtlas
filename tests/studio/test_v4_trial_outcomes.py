"""Recount both weathers from the archived states without the tree or replay helpers."""

from itertools import product

import pytest

from scripts.studio.arena_site import read
from scripts.studio.trial4.ballots import read_inbox
from scripts.studio.trial4.domain import INPUT, REPORTS
from scripts.studio.trial4.release import outcomes_by_weather


def recount(left, right, weather, report):
    """Check all 486 actions by position, including the two-way choice at index two."""
    skies = [v["skies"][weather] for v in (left, right)]
    counts = dict(both=0, leftOnly=0, rightOnly=0, neither=0)
    for buttons in product("012", "012", "01", "012", "012", "012"):
        path = "".join(buttons)
        a, b = (nodes[path]["km"] >= 22 for nodes in skies)
        if a and b:
            counts["both"] += 1
        elif a:
            counts["leftOnly"] += 1
        elif b:
            counts["rightOnly"] += 1
        else:
            counts["neither"] += 1
    assert report["deliveries"] == counts
    replay = report["replay"]
    assert replay["changedEndings"] == counts["leftOnly"] + counts["rightOnly"]
    path = replay["path"]
    for name, chart, nodes in zip(("left", "right"), (left, right), skies, strict=True):
        assert replay[name]["km"] == nodes[path]["km"]
        assert replay[name]["fuel"] == nodes[path]["fuel"]
        assert replay[name]["sequence"] == [
            chart["cards"][nodes[path[:i]]["cards"][int(button)]]["name"]
            for i, button in enumerate(path)
        ]
    return tuple(counts.values())


@pytest.mark.parametrize(
    ("pair", "weather", "joint", "lost_gained"),
    [
        ("creation", "733", (107, 91, 129, 159), [(0, 19), (0, 63)]),
        ("creation", "1991", (85, 102, 94, 205), [(2, 16), (0, 63)]),
        ("revision", "733", (77, 57, 36, 316), [(0, 81), (6, 66)]),
        ("revision", "1991", (84, 57, 34, 311), [(0, 84), (4, 65)]),
    ],
)
def test_published_counts_cover_each_archived_weather(pair, weather, joint, lost_gained):
    study = read(REPORTS / "summary.json")["studies"][pair]
    finals = []
    for index, maker in enumerate(study["makers"]):
        root = INPUT / pair / f"slot-{index + 1}"
        assert maker["connected"] == (index == 0)
        draft, final = (read(root / stage / "chart.json") for stage in ("draft", "final"))
        finals.append(final)
        for stage in ("draft", "final"):
            routes = read(root / stage / "proof.json")["routes"]
            assert maker[stage]["rulesByWeather"] == routes
            assert maker[stage]["rules"] == routes["733"]
        changes = maker["firstToFinalByWeather"]
        assert maker["firstToFinal"] == changes["733"]["replay"]
        assert maker["changedEndings"] == maker["firstToFinal"]["changedEndings"]
        counts = recount(draft, final, weather, changes[weather])
        assert counts[1:3] == lost_gained[index]
    paired = study["pairedByWeather"]
    assert study["pairedReplay"] == paired["733"]["replay"]
    assert study["finalEndingsChangedAtSamePositions"] == study["pairedReplay"]["changedEndings"]
    assert recount(*finals, weather, paired[weather]) == joint


def test_identical_decks_allow_mechanical_checks_but_refuse_directional_tallies(tmp_path):
    base = INPUT / "revision/slot-1/draft"
    version = {"chart": read(base / "chart.json"), "proof": read(base / "proof.json")}
    outcomes = outcomes_by_weather(version, version)
    for weather, row in outcomes.items():
        counts = row["deliveries"]
        assert counts["leftOnly"] == counts["rightOnly"] == 0
        assert counts["both"] == version["proof"]["routes"][weather]["won"]
        assert counts["both"] + counts["neither"] == 486
        assert row["replay"]["firstDifference"] is None
    database = tmp_path / "private.sqlite3"
    database.touch(mode=0o600)
    arms = [{"funatlas": enabled, "sha256": version["proof"]["build"]} for enabled in (True, False)]
    with pytest.raises(ValueError, match="Ambiguous build assignment"):
        read_inbox(database, {"a" * 64: arms})
    assert database.read_bytes() == b""


def test_wrong_secondary_weather_total_fails_verification():
    base = INPUT / "creation/slot-2/final"
    version = {"chart": read(base / "chart.json"), "proof": read(base / "proof.json")}
    version["proof"]["routes"]["1991"]["won"] += 1
    with pytest.raises(ValueError, match="Delivery totals"):
        outcomes_by_weather(version, version)
