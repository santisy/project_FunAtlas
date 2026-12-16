"""Replay public fixtures only. The development supplement is a test case, never a default."""

import csv
import io
import json
from collections import Counter
from dataclasses import replace
from hashlib import sha256

import pytest

from funatlas.studio.updates import decode, digest, encode
from scripts.studio.field import edition_depth as metrics

DEVELOPMENT = metrics.HERE / "development/update.json"


@pytest.fixture(scope="module")
def state():
    return metrics.parent()


@pytest.fixture(scope="module")
def replay(state):
    return metrics.build(state, [DEVELOPMENT])


def test_frozen_denominators_include_empty_games_and_exclude_other_channels(replay):
    report, data = replay
    assert report["by_game_sha256"] == sha256(data).hexdigest()
    assert report["passage_depth_sha256"] == sha256(metrics.COVERAGE.read_bytes()).hexdigest()
    assert report["parent_searchable_records"] == 16224
    assert report["capture"] == dict(
        captured_docs=545678, unchanged_docs=471970, usable_docs=334091, sampled_docs=113151
    )
    before = report["parent"]
    assert before["docs"] == before["notes"] == before["distinct_body_hashes"] == 13848
    assert (before["english_docs"], before["schinese_docs"]) == (9095, 4753)
    assert (before["edited_docs"], before["unchanged_docs"]) == (3292, 10556)
    assert (before["unassessed_notes"], before["no_experience_notes"]) == (3743, 88)
    assert before["condition_and_response_notes"] == 591
    assert len(before["by_topic"]) == 20
    assert sum(t["notes"] for t in before["by_topic"].values()) == 13928
    assert before["depth"] == dict(
        p25=0,
        median=1,
        p75=2,
        p90=4,
        p95=9,
        maximum=63,
        games_with_reviews=4082,
        games_with_condition_and_response=478,
        games_zero=3218,
        games_one=1992,
        games_two=970,
        games_three_to_four=505,
        games_five_plus=615,
        games_ten_plus=338,
        games_ten_plus_three_topics=336,
    )


def test_baseline_only_matches_the_title_ledger_for_every_app(state):
    report, data = metrics.build(state, [])
    assert report["parent"] == report["edition"]
    assert report["added"]["depth"]["games_zero"] == 7300
    assert report["added"]["docs"] == 0 and report["updates"] == []
    with (metrics.passage.ROOT / "docs/v04/reviews.csv").open(encoding="utf-8", newline="") as f:
        official = {r["app"]: r for r in csv.DictReader(f)}
    for row in csv.DictReader(io.StringIO(data.decode()), delimiter="\t"):
        expected = official.pop(row["app"])
        assert row["edition_topics"] == expected["review_topics"]
        assert row["edition_docs"] == expected["steam_notes"]
    assert not official


def test_game_rows_genres_and_gains_reconcile_with_admitted_reviews(replay):
    report, data = replay
    rows = list(csv.DictReader(io.StringIO(data.decode()), delimiter="\t"))
    assert len(rows) == report["games"] == 7300
    assert [int(r["app"]) for r in rows] == sorted({int(r["app"]) for r in rows})
    for r in rows:
        assert int(r["edition_docs"]) == int(r["parent_docs"]) + int(r["added_docs"])
        assert int(r["edition_unchanged_docs"]) <= int(r["unchanged_docs"])
        assert int(r["edition_topics"]) == int(r["parent_topics"]) + int(r["new_topics"])
    added = report["added"]
    assert report["searchable_records"] == 16255
    assert report["edition"]["docs"] == 13879
    assert added["docs"] == added["unchanged_docs"] == added["unassessed_notes"] == 31
    assert added["depth"]["games_with_reviews"] == 30
    assert added["condition_and_response_notes"] == 10
    assert (added["report_notes"], added["reaction_notes"], added["attribution_notes"]) == (
        21,
        8,
        2,
    )
    assert added["plain_report_notes"] == 10
    assert added["english_docs"] == 23 and added["schinese_docs"] == 8
    assert len(report["by_genre"]) == 6
    for genre, group in report["by_genre"].items():
        subset = [r for r in rows if r["genre"] == genre]
        assert group["games"] == len(subset)
        for stage in metrics.STAGES:
            docs = [int(r[f"{stage}_docs"]) for r in subset]
            assert group[stage]["docs"] == sum(docs)
            assert group[stage]["depth"]["games_zero"] == docs.count(0)
    bands = report["gain_by_starting_depth"]
    assert sum(g["games"] for g in bands.values()) == 7300
    assert sum(g["added_docs"] for g in bands.values()) == 31
    assert sum(g["new_game_topic_pairs"] for g in bands.values()) == 26
    assert sum(g["games_gaining_first_condition_and_response"] for g in bands.values()) == 9
    assert bands["0"]["games_gaining_docs"] == 10
    assert bands["2"]["added_docs"] == 8 and bands["2"]["games_gaining_docs"] == 7


def test_multiple_notes_topics_and_identical_bodies_across_games():
    observation = decode(DEVELOPMENT.read_bytes()).observations[0]
    source, note = observation.source, observation.note
    x = note.experience.model_copy(update={"condition": "After a turn", "response": None})
    y = x.model_copy(update={"condition": None, "response": "They stopped"})
    first = note.model_copy(update={"topics": ["draw", "loss"], "experience": x})
    second = note.model_copy(update={"key": "other", "topics": ["loss"], "experience": y})
    third = note.model_copy(update={"key": "older", "topics": ["loss"], "experience": None})
    items = [
        metrics.Review(1, first, source),
        metrics.Review(1, second, source),
        metrics.Review(2, third, source),
    ]
    counts = metrics._counts(items)
    assert counts["docs"] == counts["topics"] == 2 and counts["notes"] == 3
    assert counts["condition_and_response_notes"] == 0  # Never pair fields across notes.
    assert counts["unassessed_notes"] == 2 and counts["no_experience_notes"] == 1
    by_topic = metrics._by_topic(items, ["draw", "loss", "tempo"])
    assert by_topic["loss"] == dict(games=2, docs=2, notes=3, condition_and_response_notes=0)
    assert by_topic["draw"]["docs"] == 1 and by_topic["tempo"]["docs"] == 0


def test_multiple_updates_are_ordered_and_an_app_may_gain_in_both(state, replay, tmp_path):
    delta = decode(DEVELOPMENT.read_bytes())
    repeated = Counter(o.app for o in delta.observations).most_common(1)[0][0]
    row = next(o for o in delta.observations if o.app == repeated)

    def part(rows, parent):
        return delta.model_copy(
            update={
                "parent": parent,
                "observations": rows,
                "windows": [w for w in delta.windows if w.app in {o.app for o in rows}],
                "screening": {o.note.key: delta.screening[o.note.key] for o in rows},
            }
        )

    first = part([row], delta.parent)
    second = part([o for o in delta.observations if o != row], digest(first))
    paths = [tmp_path / "first.json", tmp_path / "second.json"]
    for path, update in zip(paths, (first, second), strict=True):
        path.write_bytes(encode(update))
    report, data = metrics.build(state, paths)
    assert data == replay[1]
    assert report["added"] == replay[0]["added"]
    assert report["revision"] == digest(second)
    assert [item["notes"] for item in report["updates"]] == [1, 30]
    assert sum(item["games"] for item in report["updates"]) == 31
    assert state.pack.revision == delta.parent and len(state.pack.apps) == 16224
    with pytest.raises(ValueError, match="parent revision"):
        metrics.build(state, paths[::-1])


def test_reject_modified_parent_malformed_or_incompatible_updates(state, tmp_path):
    with pytest.raises(ValueError, match="frozen"):
        metrics.build(replace(state, pack=replace(state.pack, revision="0" * 64)), [])
    path = tmp_path / "input.json"
    path.write_bytes(DEVELOPMENT.read_bytes() + b"\n")
    with pytest.raises(ValueError, match="canonical"):
        metrics.build(state, [path])
    delta = decode(DEVELOPMENT.read_bytes())
    current = delta.model_copy(update={"format": "funatlas-steam-update-1", "screening": None})
    path.write_bytes(encode(current))
    with pytest.raises(ValueError, match="historical Steam"):
        metrics.build(state, [path])
    duplicate = delta.model_copy(update={"parent": digest(delta)})
    path.write_bytes(encode(duplicate))
    with pytest.raises(ValueError, match="Duplicate observation"):
        metrics.build(state, [DEVELOPMENT, path])


def test_reject_per_game_capture_drift():
    o = decode(DEVELOPMENT.read_bytes()).observations[0]
    item = metrics.Review(o.app, o.note, o.source)
    groups = {"parent": {}, "added": {o.app: [item]}, "edition": {o.app: [item]}}
    capture = dict(
        app=o.app,
        genre="puzzle",
        plan="light",
        captured_docs=1,
        unchanged_docs=0,
        usable_docs=0,
        sampled_docs=0,
        retained_docs=0,
        retained_unchanged_docs=0,
    )
    with pytest.raises(ValueError, match="exceed"):
        metrics._game(capture, groups)
    with pytest.raises(ValueError, match="Parent disagrees"):
        metrics._game({**capture, "retained_docs": 1}, groups)


def test_cli_writes_and_checks_both_files_without_local_paths(state, replay, tmp_path, monkeypatch):
    monkeypatch.setattr(metrics, "parent", lambda: state)
    args = ["--out", str(tmp_path / "reports"), str(DEVELOPMENT)]
    metrics.main(["--write", *args])
    out = tmp_path / "reports"
    assert json.loads((out / "depth.json").read_bytes()) == replay[0]
    assert (out / "by-game.tsv").read_bytes() == replay[1]
    assert str(DEVELOPMENT).encode() not in (out / "depth.json").read_bytes()
    monkeypatch.setattr(metrics, "build", lambda *_: replay)
    metrics.main(args)
    for name in ("depth.json", "by-game.tsv"):
        path = out / name
        original = path.read_bytes()
        path.write_bytes(b"changed")
        with pytest.raises(SystemExit, match="2"):
            metrics.main(args)
        assert path.read_bytes() == b"changed"
        path.write_bytes(original)
