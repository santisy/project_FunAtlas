"""Published counts must match the package and the release draws."""

from pathlib import Path
from xml.etree import ElementTree

import pytest

from research.data_recovery import overview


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
    assert "docs/v05/review-pipeline.svg" in Path("README.md").read_text()
