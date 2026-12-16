"""Public coverage checks. These tests never open Steam captures or private indexes."""

import csv
from xml.etree import ElementTree

import pytest

from scripts.studio.field import passage_report as report


@pytest.fixture(scope="module")
def rows():
    return report.read_tsv(report.DEST / "passage-depth.tsv")


def test_public_replay_and_per_game_ledger(rows):
    report.validate(rows)
    with (report.ROOT / "docs/v04/reviews.csv").open(newline="") as f:
        official = {int(r["app"]): r for r in csv.DictReader(f)}
    assert len(rows) == len(official) == 7300
    for r in rows:
        game = official[r["app"]]
        assert r["genre"] == game["genre"] and r["plan"] == game["sample"]
        assert r["captured_docs"] == int(game["review_inputs"])
        assert r["sampled_passages"] == int(game["sampled_passages"])
        assert r["retained_docs"] == int(game["steam_notes"])
        assert r["legacy_docs"] == int(game["earlier_notes"])
        assert all(isinstance(v, int) for k, v in r.items() if k not in ("genre", "plan"))
    for suffix, encode in (("svg", report.figure), ("md", report.markdown), ("tsv", report.tsv)):
        output = (report.DEST / f"passage-depth.{suffix}").read_bytes()
        assert output == encode(rows).encode()
        assert str(report.ROOT).encode() not in output


def test_capture_and_historical_intersections(rows):
    totals = {k: report.total(rows, k) for k in report.FIELDS[3:]}
    assert totals == dict(
        captured_docs=545678,
        unchanged_docs=471970,
        usable_docs=334091,
        searchable_windows=2001901,
        sampled_passages=113151,
        sampled_docs=113151,
        sampled_unchanged_docs=89669,
        sampled_usable_docs=89669,
        legacy_docs=88,
        legacy_captured_docs=88,
        legacy_sampled_docs=0,
        legacy_usable_docs=68,
        base_docs=13111,
        first_added_docs=299,
        second_added_docs=438,
        retained_docs=13848,
        retained_unchanged_docs=10556,
        retained_usable_docs=10556,
    )
    # The index and reviewed edition overlap in both directions.
    assert sum(r["retained_docs"] == 0 and r["usable_docs"] > 0 for r in rows) == 2861
    assert sum(r["retained_docs"] > 0 and r["usable_docs"] == 0 for r in rows) == 9


def test_distribution_includes_zeroes_and_uses_disjoint_ranges(rows):
    stats = report.depth(rows, "usable_docs")
    assert (stats["median"], stats["zero"], stats["ten"], stats["tail"]) == (21, 366, 4879, 866)
    for group in (
        "captured_docs",
        "unchanged_docs",
        "usable_docs",
        "sampled_docs",
        "retained_docs",
    ):
        d = report.depth(rows, group)
        assert sum(d[k] for k in ("zero", "one", "few", "middle", "tail")) == 7300
        assert d["ten"] == d["middle"] + d["tail"]
    assert report.depth(rows, "retained_docs")["median"] == 1
    assert report.depth(rows, "searchable_windows")["median"] == 136
    assert report.depth([{"n": n} for n in [0, 1, 2, 9, 10, 99, 100, 101]], "n")["median"] == 9.5


def test_legacy_and_current_aliases_count_the_same_document_once():
    sha, other = "a" * 64, "b" * 64
    alias = {"earlier-source": (7, sha)}
    keys = [
        "earlier-source-1234567890",
        f"g7-r{sha[:14]}-5678901234",
        f"g7-r{other[:14]}-1111111111",
    ]
    assert report.resolve(7, "g7", keys, {sha, other}, alias) == {sha, other}
    with pytest.raises(ValueError, match="Legacy"):
        report.resolve(8, "g8", keys, {sha, other}, alias)
    with pytest.raises(ValueError, match="Ambiguous"):
        report.resolve(7, "g7", keys, {sha, sha[:14] + other[14:]}, alias)
    with pytest.raises(ValueError, match="absent"):
        report.resolve(7, "g7", keys, {sha}, alias)


def test_chart_has_accessible_labels_and_proportional_bars(rows):
    svg = ElementTree.fromstring(report.figure(rows))
    assert svg.get("role") == "img"
    assert svg.find(f"./*[@id='{svg.get('aria-labelledby')}']").text
    description = svg.find(f"./*[@id='{svg.get('aria-describedby')}']").text
    assert "4,879" in description and "338" in description
    width, height = map(int, (svg.get("width"), svg.get("height")))
    assert width <= 960 and height <= 500
    bars = []
    for element in svg.iter():
        tag = element.tag.rsplit("}", 1)[-1]
        assert tag in {"svg", "title", "desc", "text", "rect", "g", "path"}
        x, y = float(element.get("x", 0)), float(element.get("y", 0))
        assert 0 <= x <= width and 0 <= y <= height
        if tag == "rect":
            assert x + float(element.get("width")) <= width
            assert y + float(element.get("height")) <= height
            if element.get("fill") in {"#087568", "#a74a21"}:
                bars.append(float(element.get("width")))
    expected = [
        171 * sum(r[key] >= 10 for r in games) / len(games)
        for _, games in report.cohorts(rows)
        for key in ("usable_docs", "retained_docs")
    ]
    assert len(bars) == 14 and bars == pytest.approx(expected, abs=0.00051)
