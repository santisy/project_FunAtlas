"""Only ungraded, incomplete records can be analyzed as missing structure."""

import json
from types import SimpleNamespace

import pytest

from research.data_recovery import format_trial as trial
from research.data_recovery import news_changes
from research.data_recovery.reading import Item
from research.data_recovery.transport import Unresolved

CARD = dict(topic="controls", phase="input", operator="layout")
VALID = dict.fromkeys(news_changes.CRITERIA, "yes")
RULE = "the bridge toll falls to 2 coins during fog"
TEXT = "When it is foggy you pay just 2 coins to cross this bridge."


def test_an_echo_counts_only_as_an_error():
    for k in CARD:
        check = dict(VALID, **{k: CARD[k]})
        assert trial.echo(json.dumps(check), CARD)
        assert trial.checklist(json.dumps(check)) == ("review-schema", {})
        for wrong in ["no", "unclear", "topic", 0, None]:
            assert not trial.echo(json.dumps(dict(check, limits=wrong)), CARD)
    assert not trial.echo(json.dumps(VALID), CARD)
    assert not trial.echo("[]", CARD)


def test_every_numbered_question_is_binding():
    obj = {f"q{i}": "yes" for i in range(1, 8)}
    assert trial.checklist(json.dumps(obj)) == ("supported", VALID)
    for i, label in enumerate(news_changes.CRITERIA, 1):
        assert trial.checklist(json.dumps(dict(obj, **{f"q{i}": "unclear"})))[0] == label
    assert trial.checklist(json.dumps(dict(obj, q8="yes")))[0] == "review-schema"
    assert trial.checklist(json.dumps(dict(obj, q7="layout")))[0] == "review-schema"


@pytest.mark.parametrize(
    "raw",
    [
        '{"rule":"a","rule":"b"}',
        "[]",
        "null",
        '{"rule":5}',
        '{"rule":"a","skip":false}',
        '{"rule":" "}',
    ],
)
def test_exact_partial_shape(raw):
    assert trial.single_rule(raw) is None


def test_only_prior_clause_and_new_original_substrings():
    raw = json.dumps(dict(rule=RULE))
    clause = trial.single_rule(raw)
    item = Item("key", TEXT)
    data = dict(
        topic="economy",
        mechanic="bridge toll",
        operation="cross this bridge",
        consequence="2 coins",
    )
    card, code, cues = trial.complete(item, clause, json.dumps(data))
    assert code == "proposed" and len(cues) == 2
    assert card.statement == "One player says that " + RULE + "."
    assert trial.complete(item, clause, json.dumps(dict(data, rule="replacement")))[1] == "schema"
    assert (
        trial.complete(item, clause, json.dumps(dict(data, operation="my bridge")))[1] == "witness"
    )
    assert trial.complete(item, clause, '{"skip":true}')[1] == "skipped"


def test_transport_holds_are_ineligible(monkeypatch):
    monkeypatch.setattr(trial, "payload", lambda *a, **k: {})

    def failure(stage, body):
        raise Unresolved(stage, "9" * 64, "unsettled")

    result = trial.fill(
        SimpleNamespace(get=failure), Item("key", TEXT), dict(rule=RULE, screen="s", original="o")
    )
    assert result["outcome"] == "transport" and result["hold"]["request"] == "9" * 64
