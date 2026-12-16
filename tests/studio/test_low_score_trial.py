"""Low-score diagnostics must retain the original sample, grades, source text boundary and failures."""

import csv
import json
from collections import Counter
from pathlib import Path

import pytest

from research.data_recovery import expansion, low_score_trace, low_score_trial, tail_sample
from research.data_recovery.queue import file_hash
from research.data_recovery.reading import Item


def test_reasoning_comparison_never_sees_voting_labels_or_prior_text():
    item = Item("source-1", "When I undo a move, both arrows return to their original positions.")
    original = low_score_trial.writer(item, "literal")[1]
    reason = low_score_trial.writer(item, "reason")[1]
    compact = low_score_trial.writer(item, "compact")[1]
    assert original["messages"] == reason["messages"]
    assert original["thinking"]["type"] == compact["thinking"]["type"] == "disabled"
    assert reason["thinking"]["type"] == "enabled" and reason["reasoning_effort"] == "low"
    assert original["messages"][0] != compact["messages"][0]
    for body in (original, reason, compact):
        assert len(body["messages"]) == 2
        assert json.loads(body["messages"][1]["content"]) == {"passage": item.passage}
    with pytest.raises(ValueError):
        low_score_trial.writer(
            Item("source-2", item.passage, "Earlier annotation of a particular game."), "reason"
        )
    with pytest.raises(ValueError):
        low_score_trial.writer(item, "another")


def test_published_passage_vote_totals_and_all_160_control_outcomes():
    root = expansion.PUBLIC
    grades = json.loads((root / "low-score-results.json").read_bytes())
    with (root / "low-score.tsv").open() as f:
        reader = csv.reader(f, delimiter="\t")
        assert next(reader) == ["id", "route", "a", "b"]
        raw = list(reader)
    assert len(raw) == 160
    assert grades["votes"] == file_hash(root / "low-score.tsv")
    assert grades["sample"] == file_hash(root / "low-score.json")
    for group, actual in tail_sample.summarize(raw).items():
        assert grades[group] == actual
    assert grades["audit"]["both_useful"]["count"] == 2
    assert grades["retain"]["both_useful"]["count"] == 26
    trace = json.loads(low_score_trace.DEST.read_bytes())
    assert trace["votes"] == grades["votes"]
    assert trace["complete"]["n"] == 1334
    assert trace["complete"]["passed"] == 1
    ids = [k for k, _, a, b in raw if a == b == "useful"]
    assert sum(trace["results"][k] == "skipped" for k in ids) == 25
    assert not any(trace["results"][k] == "supported" for k in ids)


def test_independent_diagnostic_keeps_every_passage_and_both_prior_ratings():
    root = expansion.PUBLIC
    path = root / "low-score-categories.tsv"
    assert file_hash(path) == "f4188a79500be706880cc80c43f70d12ceab51ad4f66f7da84ab35234ea6d508"
    with path.open() as f:
        categories = {r["id"]: r["category"] for r in csv.DictReader(f, delimiter="\t")}
    with (root / "low-score.tsv").open() as f:
        votes = {r["id"]: r for r in csv.DictReader(f, delimiter="\t")}
    assert list(categories) == list(votes) and len(votes) == 160
    positive = [k for k, r in votes.items() if r["a"] == r["b"] == "useful"]
    assert Counter(categories[k] for k in positive) == Counter(
        link=4, judgment=11, feature=9, broad=3, outside=1
    )
    rows = json.loads(low_score_trial.SUMMARY.read_bytes())["rows"]
    direct = [k for k in positive if categories[k] in ("link", "judgment")]
    outcomes = Counter(rows[k]["compact"]["outcome"] for k in direct)
    assert (outcomes["topic"], outcomes["skipped"]) == (7, 4)


def test_all_writer_variants_include_noise_and_held_cases():
    data = json.loads(low_score_trial.SUMMARY.read_bytes())
    rows = data["rows"]
    assert data["baseline"] == file_hash(low_score_trace.DEST)
    assert data["plan"] == file_hash(low_score_trial.PLAN)
    assert data["workflow"] == file_hash(Path(low_score_trial.__file__))
    with (expansion.PUBLIC / "low-score.tsv").open() as f:
        ratings = {r["id"]: r for r in csv.DictReader(f, delimiter="\t")}
    assert data["results"] == low_score_trial.report(rows, ratings)
    assert [
        data["results"][k]["overall"]["stages"]["proposed"] for k in low_score_trial.METHODS
    ] == [4, 9, 31]
    assert all(v["overall"]["stages"]["passed"] == 0 for v in data["results"].values())
    rows.pop(next(iter(rows)))
    with pytest.raises(ValueError, match="Incomplete paired"):
        low_score_trial.report(rows, ratings)
