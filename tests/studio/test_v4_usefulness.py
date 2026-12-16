"""Keep alternative evidence separate from a hit on the designated key."""

import json
from types import SimpleNamespace

import pytest

from scripts.studio.field import usefulness as study


def test_same_reading_once_per_question_and_never_reveal_arm(monkeypatch):
    questions = {"q08": {"question": "Can I undo spending?"}, "q11": {"question": "What is free?"}}
    one = {"legacy": ["undo"], "scoped": ["undo", "refund"]}
    pool = {"q08": one, "q11": {"legacy": ["undo"], "scoped": []}}
    labels = study.mask(pool)
    assert len(labels) == 3
    assert labels == study.mask(dict(reversed(list(pool.items()))))
    assert labels["q08", "undo"] != labels["q11", "undo"]
    record = SimpleNamespace(
        kind="lead", statement="Undo rolls back a purchase.", limit="Store claim."
    )
    monkeypatch.setattr(study, "cite", lambda pack, key: record)
    panels = study.presentation(SimpleNamespace(notes={}), questions, labels)
    assert all(
        set(json.loads(row)) == {"id", "question", "channel", "kind", "statement", "limit"}
        for row in panels.splitlines()
    )
    assert b"scoped" not in panels and b"q08" not in panels


def test_alternatives_and_empty_slots():
    questions = {"q08": {"key": "a"}, "q11": {"key": "b"}}
    pool = {
        "q08": {"legacy": ["a"], "scoped": ["a", "c"]},
        "q11": {"legacy": ["d", "e"], "scoped": []},
    }
    labels = study.mask(pool)
    marks = {
        label: "direct" if key in ("c", "d") else "partial" for (_, key), label in labels.items()
    }
    summary = study.results(pool, questions, labels, marks)["measures"]
    assert summary["legacy"] == {
        "questions": 2,
        "with_direct": 1,
        "only_arm_with_direct": 1,
        "slots": 10,
        "empty": 7,
        "direct": 1,
        "partial": 2,
        "target_misses": 1,
        "misses_with_direct": 1,
    }
    assert summary["scoped"] == dict(summary["legacy"], empty=8, partial=1, misses_with_direct=0)


def test_no_swapped_or_selectively_dropped_questions():
    items = [
        dict(id=f"q{i:02d}", key=str(i), question="A question?", history="") for i in range(1, 73)
    ]
    rows = [
        dict(id=r["id"], target=r["key"], rankings=dict(legacy=list("abcdef"), scoped=[]))
        for r in items
    ]
    pool = study.select(items, rows)
    assert len(pool) == 12 and list(pool)[:2] == ["q08", "q11"]
    assert pool["q08"]["legacy"] == list("abcde")
    with pytest.raises(ValueError, match="72"):
        study.select(items, rows[1:])
    with pytest.raises(ValueError, match="Wrong"):
        study.select(items, rows[::-1])
    rows[7]["rankings"]["legacy"].insert(0, "a")
    with pytest.raises(ValueError, match="Duplicate"):
        study.select(items, rows)


@pytest.mark.parametrize("bad", ["", "unknown", "direct"])
def test_review_checks_completeness_and_reason(tmp_path, bad):
    path = tmp_path / "marks.tsv"
    path.write_text(f"id\tmark\treason\nr001\t{bad}\tToo short.\n")
    labels = {("q11", "k"): "r001"}
    with pytest.raises(ValueError, match="Incomplete"):
        study.grades(path, labels)
    path.write_text("id\tmark\treason\nr001\tdirect\tIt specifies a resource cost.\n")
    assert study.grades(path, labels) == {"r001": "direct"}
