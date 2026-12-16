"""Checks for assignment, masks, failures, scoring and archived evidence integrity."""

from collections import Counter

import pytest

from .run import ARMS, GROUPS, MODES, pairs, questions, searches
from .score import ANSWER, ROUTES, SOURCE, aggregate, grade, mask, ratings


def test_assignment_and_scope():
    items = questions()
    turns = list(pairs(items))
    assert len(turns) == 40
    assert Counter((t["request"]["genre"], t["arm"]) for t in turns[::2]) == {
        (group, arm): 2 for group in GROUPS for arm in ARMS
    }
    for offset in (0, 2):
        assert Counter(t["arm"] for t in turns[offset::4]) == {"base": 5, "update": 5}
    local = list(searches(items))
    for i, q in enumerate(items):
        a, b = turns[2 * i : 2 * i + 2]
        assert {a["arm"], b["arm"]} == set(ARMS)
        assert (
            a["request"]
            == b["request"]
            == dict(question=q["question"], genre=q["genre"], channel="players", new_project=True)
        )
        assert local[2 * i : 2 * i + 2] == [
            dict(
                id=q["id"],
                filters=dict(
                    query=q["question"], genre=q["genre"], channel="players", match=m, limit=3
                ),
            )
            for m in MODES
        ]


def test_mask_removes_identifiers_and_deduplicates(monkeypatch):
    from types import SimpleNamespace

    from . import score

    item = questions()[0]
    name = item["id"]
    note = dict(game="Sample", statement="A public observation", version=None, limit="One account")
    monkeypatch.setattr(score, "cite", lambda pack, key: SimpleNamespace(**note))
    paths = {name: {method: ["K-SECRET"] for method in ROUTES}}
    body = dict(
        retrieved=["K-SECRET"],
        edition="E-SECRET",
        answer="See K-SECRET",
        question="E-SECRET?",
        sources=[dict(**note, key="K-SECRET")],
    )
    answers = {(name, arm): dict(response=body) for arm in ARMS}
    panels, labels = mask([item], "seed", paths, answers, None)
    assert (panels, labels) == mask([item], "seed", paths, answers, None)
    assert "SECRET" not in str(panels)
    assert panels["sources"][0]["records"] == [dict(slot=1, **note)]
    assert set(labels["answers"].values()) == set(answers)
    assert labels["sources"] == {("1", "1"): (name, "K-SECRET")}


def mark(level="direct", grounded="1", boundary="0"):
    return dict(
        panel="1",
        side="left",
        support=level,
        grounded=grounded,
        boundary=boundary,
        reason="A reason in plain English.",
    )


@pytest.mark.parametrize(
    "wrong",
    [
        [],
        [mark(), mark()],
        [mark("close")],
        [mark(grounded="yes")],
        [dict(mark(), side="right")],
        [dict(mark(), reason="x")],
    ],
)
def test_bad_judgments(wrong):
    with pytest.raises(ValueError):
        ratings(wrong, {("1", "left"): ("m02", "update")}, ANSWER)


def test_source_labels_are_bound_to_question_and_slot():
    row = dict(panel="4", slot="3", support="partial", reason="Matched a misclick only.")
    mapping = {("4", "3"): ("m01", "key")}
    assert ratings([row], mapping, SOURCE) == {("m01", "key"): row}
    with pytest.raises(ValueError):
        ratings([dict(row, slot="4")], mapping, SOURCE)


def test_inspections_and_unknown_failures():
    full = dict(response=dict(references=[{}]), inspection="proof")
    assert grade(full, mark())["passed"]
    assert not grade(full, mark(grounded="0"))["useful"]
    assert not grade(dict(full, failure="transport"), mark())["passed"]
    assert not grade(dict(response=full["response"]), mark())["passed"]
    assert not grade(dict(response=dict(references=[])), mark())["passed"]
    with pytest.raises(ValueError):
        grade(dict(failure="stopped"), mark())
    assert not grade(dict(failure="stopped"), mark("none", "0"))["delivered"]


def test_counts_analogies_separately_and_keeps_all_slots():
    full = dict(response=dict(references=[{}]), inspection="proof")
    good = grade(full, mark())
    weak = grade(full, mark("partial", boundary="1"))
    empty = grade(dict(failure="budget"), mark("none", "0"))
    bad = grade(full, mark(grounded="0"))
    evidence = dict(anchored="none", semantic="partial", window="direct", citations="partial")
    rows = [
        dict(id="m01", base=good, update=weak, routes=evidence),
        dict(id="m02", base=empty, update=good, routes=dict(evidence, citations="direct")),
        dict(id="m03", base=weak, update=bad, routes=dict(evidence, citations="direct")),
    ]
    result = aggregate(rows)
    assert result["n"] == 3
    assert result["gains"] == ["m02"] and result["losses"] == ["m01"]
    assert result["missed"] == ["m01", "m03"] and result["uncited"] == ["m01"]
    assert result["base"]["failures"] == {"budget": 1}
    assert result["update"]["boundaries"] == result["update"]["nondirect"] == 1
    assert result["update"]["ungrounded"] == result["update"]["passed"] == 1
    assert result["update"]["useful"] == 2
    assert result["routes"]["semantic"] == {"direct": 0, "related": 3}
