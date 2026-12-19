"""Test the blind presentations, attribution checks and mixed grades on synthetic examples."""

import json

from research.companion import comparison as cm
from tests.companion.test_conversation import reply
from tests.companion.test_precedent import EXAMPLE


def test_equal_question_and_presentation_never_show_ids_or_fields_to_the_rater():
    c = dict(
        id="fake",
        text="Should I show which field goes next?",
        batch="a",
        notes=[dict(game="Hidden Name", text="A player waits until a field is empty.", id="R1")],
    )
    data = dict(edition="fake", rows=[c])
    calls = {}
    for stage, slot, body in cm.writers(data):
        assert body["max_tokens"] == 550
        expected = stage == "cm-library"
        user = json.loads(body["messages"][1]["content"])
        assert user["brief"] == c["text"] and bool(user["references"]) == expected
        ex = EXAMPLE.copy()
        if not expected:
            del ex["id"]
            ex.update(game="Hidden Name", statement=c["notes"][0]["text"])
        calls[stage, slot] = reply({}, json.dumps(dict(example=ex)))
    criteria = dict.fromkeys(cm.Rating.model_fields, True)
    tasks = list(cm.judges(data, calls))
    assert len(tasks) == 6
    texts = set()
    for stage, slot, body in tasks:
        user = body["messages"][1]["content"]
        assert all(s not in user for s in ["R1", "Hidden Name", "library", "memory"])
        texts.add(user)
        value = {"supported": stage.endswith("0")} if "attribution" in stage else criteria
        calls[stage, slot] = reply({}, json.dumps(value))
    assert len(texts) == 1
    totals = cm.summarize(data, calls)
    assert totals["totals"]["library"]["useful"] == 1
    assert totals["totals"]["library"]["useful_and_supported"] == 0
    assert totals["contrast"]["net"] == 0
    del calls["cm-fit-1-memory", "fake"]
    assert not cm.rate(c, "memory", calls)["useful"]


def test_invalid_choice_gets_no_grade_and_no_credit():
    c = dict(id="fake", batch="b", text="What can I try?", notes=[{"id": "R1", "text": "Text"}])
    calls = {("cm-library", "fake"): reply({}, json.dumps(dict(example={**EXAMPLE, "id": "R2"})))}
    assert not list(cm.judges(dict(rows=[c]), calls))
    assert cm.rate(c, "library", calls)["status"] == "invalid"
    assert not cm.rate(c, "library", calls)["supported"]


def test_recovering_valid_content_never_awards_an_unobserved_grade():
    from research.companion.sensitivity import audit

    summary = audit()
    assert summary == cm.read(cm.HERE / "sensitivity.json")
    lo, hi = summary["difference_in_passing_counts"]
    assert lo < 0 < hi
    assert summary["complete_pairs"] == dict(n=61, memory=59, library=52, useful_and_supported=40)
