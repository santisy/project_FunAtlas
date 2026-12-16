"""Data-only tests for explicit editions and their document and topic denominators."""

import json
from types import SimpleNamespace

import pytest

from research.data_recovery import edition, public_edition


def corpus():
    pack = SimpleNamespace(
        genres={1: "puzzle", 2: "idle"},
        catalog={1: "game", 2: "idle"},
        apps={"a": 1, "b": 1, "c": 1, "d": 2, "e": 2},
        notes={},
        sources={},
    )
    for key, digest, topics in (
        ("a", "base", ["puzzle", "clarity"]),
        ("b", "new", ["puzzle"]),
        ("c", "other", ["tempo"]),
        ("d", "neither", ["loss"]),
        ("e", "change", ["return"]),
    ):
        pack.notes[key] = SimpleNamespace(source=key, topics=topics)
        pack.sources[key] = SimpleNamespace(
            channel="review" if key != "e" else "announcement", sha256=digest
        )
    frames = [
        dict(
            app=app,
            genre=genre,
            plan="light",
            captured_docs=3,
            unchanged_docs=3,
            retained_docs=int(app == 1),
            retained_unchanged_docs=int(app == 1),
        )
        for app, genre in pack.genres.items()
    ]
    return SimpleNamespace(pack=pack), frames


def test_new_game_topic_pairs_are_unique_and_changes_do_not_count_as_reviews():
    state, frames = corpus()
    items = edition.depth(state, {"b", "c", "d"}, frames)
    summary = edition.summary(items)
    assert (summary["added"], summary["reviews"], summary["added_topics"]) == (3, 4, 2)
    assert (summary["gaining"], summary["first"], summary["topics"]) == (2, 1, 4)
    assert summary["median"] == 2 and summary["one"] == 1
    assert summary["with_new_topic"] == 2
    with pytest.raises(ValueError, match="Non-review"):
        edition.depth(state, {"b", "c", "d", "e"}, frames)


def test_a_previously_seen_document_cannot_inflate_depth():
    state, frames = corpus()
    state.pack.sources["c"].sha256 = "base"
    with pytest.raises(ValueError, match="repeated"):
        edition.depth(state, {"b", "c", "d"}, frames)
    state.pack.sources["c"].sha256 = "new"
    with pytest.raises(ValueError, match="repeated"):
        edition.depth(state, {"b", "c", "d"}, frames)


def test_editions_cannot_select_by_path_or_overwrite_a_stale_seal(tmp_path, monkeypatch):
    original = edition.location("breadth")
    meta = json.loads(original.read_bytes())
    monkeypatch.setattr(edition, "EDITIONS", tmp_path)
    for name in ("", "..", "../other", "a/b", "1-test", "x.json"):
        with pytest.raises(ValueError):
            edition.location(name)
    with pytest.raises(ValueError):
        edition.signature(("breadth-a", "breadth-a"))
    target = edition.location("breadth")
    target.write_bytes(original.read_bytes())
    assert edition.read("breadth")[1] == list(public_edition.PANELS)
    meta["stages"][-1]["sha256"] = "a" * 64
    target.write_bytes(edition.canonical(meta) + b"\n")
    with pytest.raises(ValueError, match="Changed manifest"):
        edition.read("breadth")


def test_complete_breadth_table_bins_every_game_and_matches_the_edition():
    info, stages = edition.read("breadth")
    fresh, table = edition.report("breadth", stages)
    assert fresh == info
    assert len(table.splitlines()) == 7301
    totals = info["total"]
    assert sum(totals[k] for k in ("zero", "one", "two_to_nine", "ten_plus")) == 7300
    assert totals["added"] == 415 and totals["first"] == 123 and totals["added_topics"] == 320
    assert info["searchable"] == 16639 and info["channels"]["review"] == 14263
    for key in ("added", "first", "added_topics", "gaining", "captured", "reviews", "games"):
        assert sum(group[key] for group in info["by_genre"].values()) == totals[key]
