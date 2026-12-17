"""Regression checks for the separation between retrieval, selection and support."""

import json

import pytest

from research.evidence_loop.relevance import label
from research.maker_workflows.effects import consumer, score_search, verify


def test_direct_agreement_cannot_cross_two_players():
    first = {("q", "one"): "direct", ("q", "two"): "partial"}
    second = {("q", "one"): "partial", ("q", "two"): "direct"}
    groups = {"sample": {"q": ["one", "two"], "unanswered": []}}
    marks = score_search.compare(groups, score_search.joint(first, second))["sample"]
    assert marks["n"] == 2
    assert marks["totals"]["direct_any"] == 0
    assert marks["totals"]["related_three"] == 1
    with pytest.raises(ValueError, match="Unpaired"):
        score_search.joint(first, {("q", "one"): "direct"})


def test_multiple_hits_count_once_and_a_missing_list_is_a_miss():
    groups = {"sample": {"q": ["one", "two"], "miss": []}}
    marks = score_search.compare(groups, {("q", k): "direct" for k in ["one", "two"]})["sample"]
    assert marks["n"] == 2 and marks["totals"]["direct_any"] == 1
    assert marks["cases"]["miss"]["direct_rank"] is None
    assert marks["cases"]["q"]["direct_rank"] == 1
    with pytest.raises(ValueError, match="Duplicate"):
        score_search.compare({"sample": {"q": ["one", "one"]}}, {("q", "one"): "direct"})


@pytest.mark.parametrize(
    "rows",
    [
        [],
        [("x", "direct"), ("x", "partial")],
        [("x", "direct"), ("y", "partial"), ("z", "none")],
        [("y", "none"), ("x", "direct")],
        [("x", "unsupported"), ("y", "none")],
    ],
)
def test_invalid_ballots_cannot_change_the_denominator(rows):
    keys = ("x", "y")
    raw = json.dumps({"items": [{"id": k} for k in keys]}).encode()
    votes = "id\tfit\treason\n" + "".join(
        f"{k}\t{fit}\tNo hint use was reported.\n" for k, fit in rows
    )
    with pytest.raises(ValueError):
        score_search.parse(raw, votes.encode(), {k: [["q", k]] for k in keys})


def test_selected_direct_claim_does_not_grade_itself():
    windows = {"q": {a: {"offered": ["a", "b"], "cited": ["a"]} for a in consumer.CONDITIONS}}
    votes = {("q", "fixed"): (1, "direct"), ("q", "expanded"): (2, "partial")}
    a, b = (("q", label("q", k)) for k in ("a", "b"))
    first = {a: "direct", b: "direct"}
    second = {a: "partial", b: "direct"}
    result = consumer.evaluate(windows, votes, first, second)
    arms = result["arms"]
    assert arms["fixed"]["totals"]["maker"] == 0
    assert arms["fixed"]["totals"]["writer"] == 0
    assert arms["fixed"]["totals"]["unconfirmed"] == 1
    assert arms["expanded"]["totals"]["maker"] == 1
    assert arms["expanded"]["totals"]["claimed"] == 0
    with pytest.raises(ValueError, match="Missing secondary"):
        consumer.evaluate(windows, votes, first, {b: "direct"})


@pytest.mark.parametrize(
    ("slot", "fit"), [(0, "direct"), (1, "none"), (-1, "partial"), (2, "direct")]
)
def test_reject_inconsistent_or_nonexistent_slots(slot, fit):
    raw = f"id\tslot\tfit\treason\nu\t{slot}\t{fit}\tThe player reports finding a hint.\n"
    with pytest.raises(ValueError):
        consumer.parse({"u": ("q", "fixed")}, raw.encode(), {"q": {"fixed": {"offered": ["one"]}}})


def test_archive_verifier_rejects_a_rating_from_the_wrong_question(tmp_path, monkeypatch):
    monkeypatch.setattr(verify, "DATA", tmp_path)
    packet = {
        "id": "q",
        "question": "What happened?",
        "criterion": "A voluntary choice.",
        "items": [{"id": "one", "game": "Example", "statement": "An action."}],
    }
    (tmp_path / "panel.jsonl").write_text(json.dumps(packet))
    (tmp_path / "votes.tsv").write_text("question\tid\tfit\nother\tone\tdirect\n")
    with pytest.raises(ValueError, match="Mismatched"):
        verify.ballot_index("panel.jsonl", "votes.tsv")
