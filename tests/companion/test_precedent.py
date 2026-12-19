"""A comparison can add a test. It cannot supply a replacement observation."""

import json

import pytest

from scripts.companion import precedent
from scripts.companion.session import Ask, Challenge, Conversation
from tests.companion.test_conversation import SCOPE, reply

EXAMPLE = dict(
    id="R1",
    shared_decision="When can a field be used?",
    difference="The new game has one field.",
    test="Show the next planting time on half the farms.",
    reject_if="Drop this if predictions do not improve.",
)


def test_selected_statement_comes_only_from_the_returned_turn(search):
    sent = []

    def writer(stage, body):
        sent.append((stage, body))
        return reply(body, json.dumps({"example": EXAMPLE}))

    s = Conversation(search, writer=writer)
    a = s.consult(Ask(question="Automatic sowing", scope=SCOPE, purpose="precedent"))
    assert not a["writer"] and not sent and a["next_step"] == precedent.GUIDE
    b = s.consult(
        Ask(
            question="Show a planting interaction",
            scope=SCOPE,
            previous=a["turn"],
            purpose="precedent",
            send_to_flash=True,
        )
    )
    assert len(sent) == 1 and sent[0][0] == "precedent"
    assert "Automatic sowing" not in json.loads(sent[0][1]["messages"][1]["content"])["brief"]
    w = b["writer"]
    assert w["observation"] == search.card(b["references"][0]["key"])
    assert set(w["comparison"]) == set(EXAMPLE) - {"id"}
    withheld = s.challenge(
        Challenge(
            turn=b["turn"],
            key=w["observation"]["key"],
            category="scope",
            observation="My field never needs replanting.",
        )
    )["reconsider"]
    assert not withheld["writer"] and withheld["purpose"] == "precedent" and len(sent) == 1


@pytest.mark.parametrize(
    "bad",
    [
        {**EXAMPLE, "id": "R8"},
        {**EXAMPLE, "statement": "Invented."},
        {**EXAMPLE, "difference": ""},
        {},
    ],
)
def test_invalid_or_extra_claims_cannot_become_an_example(bad):
    assert precedent.parse(reply({}, json.dumps(dict(example=bad))), 2) is None
    assert precedent.parse(reply({}, '{"example":null}'), 2).example is None
    assert not precedent.parse(reply({}, '{"example":null,"example":null}'), 2)
