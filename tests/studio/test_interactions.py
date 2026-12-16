"""Exact note offsets, direction, and a second reading in the original language."""

import json
from types import SimpleNamespace

import pytest

from research.data_recovery import interactions as trial

NOTE = "One player says holding the lantern open for two beats sometimes reveals a hidden path."
PAIR = dict(
    cue="holding the lantern open for two beats",
    result="sometimes reveals a hidden path",
    type="system",
)
TASK = dict(
    key="k", note=NOTE, passage="Keeping the lantern open for two beats can show a hidden path."
)


def test_offsets_are_in_the_paraphrase_and_expand_exactly():
    result = trial.parse(NOTE, json.dumps(PAIR))
    assert result["outcome"] == "proposed"
    assert trial.expand(NOTE, result["link"]) == PAIR
    assert trial.span("the why of why", "why") is None
    assert trial.span("an uneven surface", "even") is None
    assert trial.span("试验 a switch", "a switch") == [3, 11]


@pytest.mark.parametrize(
    "edit",
    [
        {"type": "cause"},
        {"cue": "One player says"},
        {"cue": "hidden path"},
        {"cue": "holding it"},
        {"result": " hidden path"},
        {"result": ["path"]},
        {"cause": True},
        {"result": "den path"},
        {"cue": "lantern", "result": "the lantern"},
    ],
)
def test_rejects_unbound_or_overlapping_highlights(edit):
    assert "link" not in trial.parse(NOTE, json.dumps(dict(PAIR, **edit)))


@pytest.mark.parametrize("value", ["{}", '{"skip":1}', '{"skip":true,"skip":true}', "[]", "false"])
def test_ambiguous_reply_is_a_hold(value):
    assert trial.parse(NOTE, value) == dict(outcome="schema")


class Reader:
    def __init__(self, draft, verdict):
        self.draft = draft
        self.verdict = verdict
        self.calls = []

    def get(self, stage, body):
        data = json.loads(body["messages"][1]["content"])
        self.calls.append((stage, data))
        answer = self.draft if len(self.calls) == 1 else self.verdict
        return SimpleNamespace(content=json.dumps(answer), input_sha256=stage, finish="stop")


def test_first_model_never_sees_the_source_or_candidate_id():
    reader = Reader(PAIR, dict.fromkeys(trial.CHECKS, "yes"))
    assert trial.examine(reader, TASK)["outcome"] == "supported"
    assert reader.calls[0][1] == {"note": NOTE}
    assert reader.calls[1][1] == dict(note=NOTE, original=TASK["passage"], **PAIR)


def test_author_refusal_does_not_trigger_a_reader():
    reader = Reader({"skip": True}, None)
    assert trial.examine(reader, TASK)["outcome"] == "skipped"
    assert len(reader.calls) == 1


@pytest.mark.parametrize("field", trial.CHECKS)
def test_a_single_inferred_field_withholds_the_entire_link(field):
    values = dict.fromkeys(trial.CHECKS, "yes")
    values[field] = "unclear"
    assert trial.examine(Reader(PAIR, values), TASK)["outcome"] == field
