"""Scripted writer checks exercise the production serializer and validation path offline."""

import json
from datetime import UTC, datetime
from typing import Any

import pytest

from funatlas.flash import MODEL, Completion, Usage, request_digest
from funatlas.studio.design_dialogue import Decision, writer_input
from funatlas.studio.design_evidence import Scope
from funatlas.studio.engine import RETRY, Receipt, Request
from funatlas.studio.rule_writer import PROMPT, REPAIR, propose


class Script:
    def __init__(self, *replies: dict[str, Any] | str) -> None:
        self.replies = iter(replies)
        self.calls: list[tuple[str, dict[str, Any]]] = []

    def __call__(self, stage: str, body: dict[str, Any]) -> Completion:
        self.calls.append((stage, body))
        reply = next(self.replies)
        return Completion(
            input_sha256=request_digest(body),
            requested_at=datetime.now(UTC),
            model=MODEL,
            fingerprint=None,
            ms=2,
            finish="stop",
            usage=Usage(prompt_tokens=270, completion_tokens=55),
            content=reply if isinstance(reply, str) else json.dumps(reply),
        )


REQUEST = Request(
    brief=(
        "Couriers can walk or take the ferry at the crossing. They carry 7 tickets and must "
        "keep 2 for delivery. The ferry costs 4 tickets. Walking is slower and free."
    ),
    observation="Two couriers chose to walk.",
    question="Change only the ferry fare. Can we distinguish thrift from a preference for walking?",
)
CONTEXT = writer_input(
    REQUEST, [], "design", [], Scope(apps=[], channels=[], unresolved=[], excluded_pins=[]), None
)
PRIMARY = {
    "motive": "Couriers might walk to save tickets.",
    "direction": "up",
    "why": "Walking saves more tickets at the new fare.",
}
RIVAL = {
    "motive": "Couriers might prefer the walk itself.",
    "direction": "stable",
    "why": "The walk has not changed.",
}
PROPOSAL: dict[str, Any] = {
    "rule_source": "Change only the ferry fare.",
    "lever": "the ferry fare",
    "before": "4 tickets",
    "after": "5 tickets",
    "fixed": "Keep the starting tickets, delivery reserve and route times fixed.",
    "feasibility": "Both fares leave enough tickets for delivery. Walking spends none.",
    "checks": ["7 - 4 >= 2", "7 - 5 >= 2"],
    "action_source": "chose to walk",
    "action": "walk",
    "other": "take the ferry",
    "eligible": "Include only crossings reached with all seven tickets.",
    "tradeoff": "The higher fare tests whether saving tickets outweighs faster travel.",
    "assumption": "Couriers know the fare before committing to a route.",
    "experience": "Keeping extra tickets might feel reassuring.",
    "primary": PRIMARY,
    "rival": RIVAL,
}


def test_only_maker_words_reach_one_bounded_writer_and_one_decision() -> None:
    script = Script(PROPOSAL)
    receipts: list[Receipt] = []
    context = CONTEXT | {"scope": {"unresolved": ["private selection"]}, "memory": "old guess"}
    result = propose(script, receipts, context)
    assert isinstance(result, Decision)
    assert result.status == "proposal" and not result.references and not result.revision
    assert result.mechanism and result.experiment and result.contrast
    change = "Change the ferry fare from 4 tickets to 5 tickets."
    assert result.mechanism.rule == result.experiment.change == change
    assert result.answer.startswith(change) and "7 - 5 >= 2 (2 >= 2)" in result.answer
    assert result.contrast.hold_fixed == PROPOSAL["fixed"]
    assert "walk or take the ferry" in result.mechanism.behavior
    assert result.mechanism.alternative == RIVAL["motive"]
    assert result.experiment.observe.startswith(PROPOSAL["eligible"])
    assert "decisions to walk by all matched opportunities" in result.experiment.observe
    assert len(script.calls) == len(receipts) == 1
    stage, body = script.calls[0]
    assert stage == receipts[0].stage == "answer"
    assert receipts[0].input_sha256 == request_digest(body)
    assert body["max_tokens"] == 1700 and body["thinking"] == {"type": "disabled"}
    assert body["messages"][0]["content"] == PROMPT
    assert json.loads(body["messages"][1]["content"]) == {
        "game": REQUEST.brief,
        "playtest": REQUEST.observation,
        "ask": REQUEST.question,
    }


@pytest.mark.parametrize(
    ("first", "second", "expected", "contrary", "reverse"),
    [
        ("up", "stable", "rises", "stays similar", "does not rise"),
        ("down", "stable", "falls", "stays similar", "does not fall"),
        ("down", "up", "falls", "rises", "rises"),
        ("up", "down", "rises", "falls", "falls"),
        ("stable", "up", "stays similar", "rises", "rises"),
        ("stable", "down", "stays similar", "falls", "falls"),
    ],
)
def test_each_falsifier_uses_the_same_action_as_both_predictions(
    first: str, second: str, expected: str, contrary: str, reverse: str
) -> None:
    fields = {"primary": PRIMARY | {"direction": first}, "rival": RIVAL | {"direction": second}}
    result = propose(Script(PROPOSAL | fields), [], CONTEXT)
    assert result.contrast and result.experiment
    assert f"choosing to walk {expected}" in result.contrast.prediction
    assert f"choosing to walk {contrary}" in result.contrast.rival_prediction
    assert f"choosing to walk {reverse}" in result.experiment.reconsider


def test_qualitative_edit_with_no_observation_anchors_to_a_rule() -> None:
    context = CONTEXT | {
        "game": REQUEST.brief + " The sign lists the ferry first.",
        "ask": "Only swap the order on the sign.",
        "playtest": "",
    }
    fields = PROPOSAL | {
        "rule_source": "Only swap the order on the sign.",
        "lever": "the route order on the sign",
        "before": "ferry first",
        "after": "walking first",
        "fixed": "Keep the fares, crossing and sign text fixed.",
        "feasibility": "Both routes stay available at their original fares.",
        "checks": [],
        "action_source": "walk or take the ferry",
        "primary": {
            "motive": "Couriers might use the first listed route.",
            "direction": "up",
            "why": "Walking becomes the first route they see.",
        },
        "tradeoff": "Changing the order isolates salience while preserving the faster ride.",
        "assumption": "The sign is visible at the choice.",
        "experience": "A first suggestion might feel reassuring.",
    }
    result = propose(Script(fields), [], context)
    assert "from ferry first to walking first" in result.answer
    assert "arithmetic" not in result.answer


def test_only_rules_can_supply_baseline_numbers_including_number_words() -> None:
    context = CONTEXT | {
        "game": REQUEST.brief.replace("4 tickets", "four tickets"),
        "playtest": REQUEST.observation + " A courier said the fare was 6 tickets.",
    }
    script = Script(PROPOSAL | {"before": "6 tickets"}, PROPOSAL)
    result = propose(script, [], context)
    assert len(script.calls) == 2
    assert "from 4 tickets to 5 tickets" in result.answer


@pytest.mark.parametrize(
    "invalid",
    [
        {"rule_source": REQUEST.observation},
        {"action_source": "buy tickets"},
        {"before": "5 TICKETS."},
        {"other": "Walk."},
        {"checks": []},
        {"checks": ["7 - 6 >= 2"]},
        {"checks": ["7 - 5 > 2"]},
        {"checks": ["5 / 0 > 2"]},
        {"checks": ["abs(5) = 5"]},
        {"checks": ["5 >= 1"] * 7},
        {"rival": RIVAL | {"direction": PRIMARY["direction"]}},
        {"rival": RIVAL | {"motive": PRIMARY["motive"]}},
        {"rival": RIVAL | {"why": PRIMARY["why"]}},
        {"references": [{"key": "offered-nowhere"}]},
        {"experiment": {"change": "Add a free ride."}},
        {"reason": "A correction is needed."},
    ],
)
def test_one_retry_uses_identical_maker_data_and_no_discarded_text(
    invalid: dict[str, Any],
) -> None:
    script = Script(PROPOSAL | invalid, PROPOSAL)
    receipts: list[Receipt] = []
    result = propose(script, receipts, CONTEXT)
    assert result.status == "proposal"
    assert [receipt.stage for receipt in receipts] == ["answer", "answer"]
    original, retry = [body["messages"] for _, body in script.calls]
    assert original[1] == retry[1]
    assert retry[0]["content"] == PROMPT + RETRY + REPAIR


def test_bad_format_twice_fails_without_a_third_attempt_or_partial_advice() -> None:
    script = Script('{"reason":"bad","reason":"again"}', PROPOSAL | {"checks": ["5 < 1"]})
    receipts: list[Receipt] = []
    with pytest.raises(RuntimeError, match="invalid answer"):
        propose(script, receipts, CONTEXT)
    assert len(script.calls) == len(receipts) == 2


def test_provider_failure_is_never_retried_as_a_schema_error() -> None:
    calls = []
    receipts: list[Receipt] = []

    def unavailable(stage: str, body: dict[str, Any]) -> Completion:
        calls.append(stage)
        raise RuntimeError("Provider unavailable")

    with pytest.raises(RuntimeError, match="Provider unavailable"):
        propose(unavailable, receipts, CONTEXT)
    assert calls == ["answer"] and not receipts


@pytest.mark.parametrize(
    "invalid",
    [
        {"turn": 2},
        {"intent": "source"},
        {"intent": "rules"},
        {"game": " "},
        {"evidence": [{"statement": "Unrelated source."}]},
        {"pins": ["old"]},
        {"previous_suggestion": "Add a free ride."},
        {"prior": ["old"]},
        {"scope": {"conflict": "conflicting filters"}},
        {"payment": {}},
        {"calculation": {}},
    ],
)
def test_unsupported_context_never_reaches_writer(invalid: dict[str, Any]) -> None:
    script = Script()
    with pytest.raises(ValueError, match="new design brief"):
        propose(script, [], CONTEXT | invalid)
    assert not script.calls


def test_missing_rule_and_irreconcilable_limits_cannot_carry_an_experiment() -> None:
    reason = {"reason": "The fare is fixed and only the fare may change."}
    question = {"question": "May the fare change?"}
    script = Script(reason, reason | question)
    blocked = propose(script, [], CONTEXT)
    clarify = propose(script, [], CONTEXT)
    assert blocked.status == "insufficient" and not blocked.question
    assert clarify.status == "clarify" and clarify.question == question["question"]
    for result in (blocked, clarify):
        assert not (result.mechanism or result.experiment or result.contrast or result.references)
