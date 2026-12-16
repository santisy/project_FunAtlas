"""Published counts must match the package and the release draws."""

import csv
import json
import struct
from pathlib import Path
from xml.etree import ElementTree

import pytest

from research.data_recovery import overview, source_figure, title_counts


@pytest.fixture(scope="module")
def data():
    return overview.overview()


def test_public_overview_is_current_and_reproducible(data):
    home = Path("README.md").read_text()
    assert overview.readme(home, data) == home
    assert (overview.ROOT / "overview.md").read_text() == overview.render(data)
    chart = (overview.ROOT / "review-coverage.svg").read_text()
    assert overview.svg(data) == chart
    texts = list(ElementTree.fromstring(chart).itertext())
    for key in (
        "games",
        "captured",
        "reviews",
        "with_reviews",
        "zero",
        "one",
        "two_to_nine",
        "ten_plus",
    ):
        assert any(f"{data['total'][key]:,}" in label for label in texts)
    assert sum(r["reviews"] for r in data["genres"].values()) == data["total"]["reviews"]
    assert sum(row["released"] for row in data["phases"]) == data["total"]["added"]
    assert data["searchable"] == data["stats"]["anchors"] + data["listings"]
    assert data["total"]["with_reviews"] != data["total"]["reviews"]


def test_readme_posters_have_a_common_dataset_and_distinct_units(data):
    home = Path("README.md").read_text()
    values = json.loads((overview.ROOT / "poster-data.json").read_bytes())
    assert values == overview.poster_data(data)
    assert values["archive"] >= values["queue"] >= values["players"]["total"]
    assert values["reviews"] == values["players"]["indexed"]
    assert values["before"] + values["added"] == values["searchable"] == data["searchable"]
    assert values["added"] == values["players"]["released"] + values["updates"]["released"]
    for name, height in (("archive", 945), ("release", 753)):
        path = overview.ROOT / f"{name}.png"
        assert f"]({path})" in home
        raw = path.read_bytes()
        assert raw[:8] == b"\x89PNG\r\n\x1a\n"
        assert struct.unpack(">II", raw[16:24]) == (1800, height)
    for key in ("games", "archive", "queue", "reviews", "searchable"):
        assert f"{values[key]:,}" in home


def test_a_missing_or_misordered_section_does_not_drop_documentation(data):
    for text in ("No markers", "<!-- /v05-headline --><!-- v05-headline -->"):
        with pytest.raises(ValueError, match="one README section"):
            overview.readme(text, data)


def test_cannot_add_a_draw_twice():
    covered = overview.Counter()
    result = overview.phase("breadth-a", covered)
    assert result["total"] == 2358 and result["control"] == 1334
    assert result["checked"] == result["released"] == 48
    with pytest.raises(ValueError, match="overlap"):
        overview.phase("breadth-a", covered)


def test_processing_chart_matches_the_release_and_archive(data):
    chart = overview.pipeline_figure
    flow = chart.measures()
    assert chart.CHART.read_text() == chart.svg(flow)
    labels = list(ElementTree.fromstring(chart.CHART.read_bytes()).itertext())
    for field in ("drawn", "draft", "reread", "scope", "approved", "released"):
        assert f"{flow[field]:,}" in labels
    assert flow["released"] == sum(p["released"] for p in data["phases"] if p["name"] in chart.WAVE)
    assert flow["drawn"] == sum(p["total"] for p in data["phases"] if p["name"] in chart.WAVE)
    assert flow["archive"]["cumulative_captured"] >= data["total"]["captured"]
    assert flow["archive"]["previous_captured"] >= flow["queued"] >= flow["frame"]
    for n in (
        flow["queued"],
        flow["combined"],
        flow["archive"]["eligible"],
        flow["frame"] - flow["drawn"] - flow["seen"],
        flow["draft"] - flow["reread"],
        flow["reread"] - flow["scope"],
    ):
        assert any(f"{n:,}" in label for label in labels)
    assert "docs/v05/review-pipeline.svg" in Path("README.md").read_text()
    assert "docs/v05/publication.svg" in Path("README.md").read_text()


def test_collection_keeps_the_archive_and_published_input_distinct():
    flow = overview.pipeline_figure.measures()
    total = flow["archive"]
    assert flow["combined"] == sum(r["eligible"] for r in flow["groups"].values()) + flow["queued"]
    before = "\n".join(overview.collection(flow, total["previous_captured"]))
    after = "\n".join(overview.collection(flow, total["cumulative_captured"]))
    assert "original" in before and "No observation" in before
    assert "both sets" in after and "No observation" not in after
    for values in flow["groups"].values():
        assert f"{values['added']:,}" in before
    with pytest.raises(ValueError, match="Unknown release input"):
        overview.collection(flow, total["previous_captured"] + 1)


def test_lookup_matches_every_source_and_both_new_review_audit_statuses(data):
    games = data["games"]
    assert title_counts.GAMES.read_bytes() == title_counts.table(games).encode()
    with title_counts.GAMES.open(newline="") as stream:
        rows = list(csv.DictReader(stream))
    assert len(rows) == len({r["app"] for r in rows}) == data["total"]["games"]
    for r in rows:
        assert int(r["previous_notes"]) + int(r["added_paired"]) + int(r["added_cohort"]) == int(
            r["review_notes"]
        )
        assert not r["title"].lstrip().startswith(("=", "+", "-", "@"))
    for field, public in (
        ("announcements", "changes"),
        ("discussions", "discussion_notes"),
        ("wiki_rules", "wiki_rules"),
        ("review_notes", "steam_reviews"),
    ):
        assert sum(int(row[field]) for row in rows) == data["stats"][public]
    assert sum(int(row["added_paired"]) for row in rows) == sum(
        p["checked"] for p in data["phases"]
    )
    assert title_counts.CHART.read_text() == title_counts.svg(games)
    svg = ElementTree.fromstring(title_counts.CHART.read_bytes())
    assert title_counts.caption(games) in svg.findtext("{http://www.w3.org/2000/svg}desc")
    assert [sum(c) for c in zip(*title_counts.matrix(games), strict=True)] == [
        data["total"][key] for key in ("zero", "one", "two_to_nine", "ten_plus")
    ]


def test_lookup_heatmap_preserves_zero_and_band_edges():
    rows = [
        dict(review_texts=n, review_notes=r)
        for n, r in (
            (0, 0),
            (1, 1),
            (9, 9),
            (10, 0),
            (49, 1),
            (50, 2),
            (99, 0),
            (100, 10),
            (499, 9),
            (500, 11),
        )
    ]
    assert title_counts.matrix(rows) == [
        [1, 0, 0, 0],
        [0, 1, 1, 0],
        [1, 1, 0, 0],
        [1, 0, 1, 0],
        [0, 0, 1, 1],
        [0, 0, 0, 1],
    ]
    with pytest.raises(ValueError, match="one note"):
        title_counts.matrix([dict(review_texts=1, review_notes=2)])


def test_compare_announcements_and_reviews(data):
    reviews, changes = source_figure.releases(data)
    assert reviews["released"] == data["total"]["added"]
    assert (
        changes["released"] == changes["checked"] == data["stats"]["changes"] - data["earlier_news"]
    )
    svg = source_figure.svg(data)
    assert source_figure.CHART.read_text() == svg
    labels = list(ElementTree.fromstring(svg).itertext())
    for path in (reviews, changes):
        for k in ("total", "candidate", "released"):
            assert f"{path[k]:,}" in labels
    with pytest.raises(ValueError, match="Source totals"):
        source_figure.releases(dict(data, searchable=data["searchable"] + 1))
    with pytest.raises(ValueError, match="Unknown announcement"):
        source_figure.releases(dict(data, news="unreleased"))


def test_incomplete_forms_add_no_new_inputs_to_the_news_chart(data):
    if data["news"] != "recheck":
        pytest.skip("No announcement recheck in this edition")
    extra = source_figure.recoveries()
    stats = dict(data["stats"])
    stats["changes"] -= extra["published"]
    _, before = source_figure.releases(
        dict(
            data,
            stats=stats,
            news="confirmation",
            searchable=data["searchable"] - extra["published"],
        )
    )
    _, after = source_figure.releases(data)
    assert before["total"] == after["total"] == 4343
    assert after["candidate"] - before["candidate"] == extra["approved"]
    assert after["released"] - before["released"] == extra["published"]


def test_news_recovery_requires_the_original_confirmation_and_an_independent_pin(monkeypatch):
    from research.data_recovery import news_recheck, snapshot

    def load(state, name):
        assert name == "confirmation" and state == "review"
        return "previous"

    monkeypatch.setattr(news_recheck, "replay", lambda state: state + "-supplement")
    assert snapshot.with_announcements("review", "recheck", load) == "previous-supplement"
    monkeypatch.setattr(news_recheck, "MANIFEST_SHA", None)
    with pytest.raises(ValueError, match="Unpinned"):
        snapshot.with_announcements("review", "recheck", load)
    assert snapshot.with_announcements("review", "confirmation", load) == "previous"
