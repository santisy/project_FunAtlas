"""Exercise the proposed edit, executable checks, receipt handling and forecast separately."""

import json
from contextlib import closing
from sqlite3 import connect

import pytest
from hypothesis import given
from hypothesis import strategies as st
from pydantic import ValidationError

from funatlas.studio import experiment_writer
from funatlas.studio.change_checks import Edit, count_copy
from funatlas.studio.design_model import DesignModel
from tests.studio.test_engine_consultation import EDIT, FORECAST, REQUEST
from tests.studio.test_v4_dialogue import Script

CONTEXT = dict(
    turn=1,
    intent="design",
    scope={},
    game=REQUEST.brief,
    prior=[],
    previous_suggestion="",
    playtest="",
    ask=REQUEST.question,
)


@pytest.mark.parametrize(
    ("limit", "text", "ok"),
    [
        ("at most 5 characters", "abcde", True),
        ("less than 5 characters", "abcde", False),
        ("over 4 characters", "abcde", True),
        ("at least 2 words", "one", False),
        ("2 words", "one two", True),
        ("exactly 2 words", "one", False),
        ("under 5 characters", "A B", True),
        ("5 characters including spaces", "A B CD", False),
        ("must begin ‘Each’", "each word", False),
        ('starts with "Use"', "Use 1 token", True),
        ("up to 3 words", " one ", False),
        ("no more than 3 words", "line\nbreak", False),
        ("10-character cap", "12345678901", False),
    ],
)
def test_copy_counts_and_explicit_prefixes(limit, text, ok):
    if ok:
        assert "characters" in count_copy(text, [limit])
    else:
        with pytest.raises(ValueError):
            count_copy(text, [limit])


@given(st.integers(min_value=3, max_value=90), st.integers(min_value=0, max_value=90))
def test_last_maker_constraint_binds_independent_of_old_bound(cap, extra):
    phrase = "A " + "x" * (1 + extra)
    rules = [
        "Keep it under 55 characters.",
        f"Our screen now fits {cap} characters including spaces.",
    ]
    if len(phrase) <= cap:
        assert count_copy(phrase, rules) == f"{len(phrase)} characters and 2 words"
    else:
        with pytest.raises(ValueError, match="length"):
            count_copy(phrase, rules)


def test_program_detects_invalid_initial_copy_and_only_valid_edit_reaches_forecast():
    context = CONTEXT | dict(
        game="Only the label may change. Use under 15 characters. Start with ‘Go’."
    )
    proposed = dict(
        permission="Only the label may change.",
        lever="ferry label",
        before="Ride",
        after="Go for a long ride",
        literal=True,
        witness="Both actions are still available.",
        checks=[],
    )
    valid = proposed | dict(after="Go by ferry")
    script = Script(proposed, valid, FORECAST)
    answer = experiment_writer.propose(script, [], context)
    assert script.calls[1][1]["warnings"] and "witness" not in script.calls[1][1]["draft"]
    assert script.calls[2][1]["edit"] == valid and proposed["after"] not in str(script.calls[2])
    assert "11 characters" in answer.experiment.change and "Go by ferry" in answer.answer


@pytest.mark.parametrize(
    "bad",
    [
        dict(permission="Invented action"),
        dict(after="4 tickets"),
        dict(checks=["5 < 3"]),
        dict(checks=["1/0 < 4"]),
        dict(checks=["foo(1) > 2"]),
        dict(checks=["print(1)"]),
        dict(checks=["3 ** 50 > 2"]),
        dict(checks=["1.0 == 1"]),
        dict(checks=["1==1"] * 6),
        dict(literal=0),
        dict(unknown="extra"),
    ],
)
def test_incomplete_authority_or_impossible_calculation_never_reaches_forecast(bad):
    script = Script(EDIT, EDIT | bad, EDIT | bad, FORECAST)
    with pytest.raises(RuntimeError, match="invalid answer"):
        experiment_writer.propose(script, [], CONTEXT)
    assert [k for k, _ in script.calls] == ["draft-edit", "check-edit", "check-edit"]


def test_only_numerical_audit_requests_reasoning_and_repair_is_bounded():
    requests = []
    script = Script(EDIT, EDIT | dict(checks=["1 > 4"]), EDIT, FORECAST)

    def model(stage, body):
        requests.append((stage, body["thinking"]["type"], body["max_tokens"]))
        return script(stage, body)

    answer = experiment_writer.propose(model, [], CONTEXT)
    assert answer.status == "proposal"
    assert requests == [
        ("draft-edit", "disabled", 950),
        ("check-edit", "enabled", 2600),
        ("check-edit", "disabled", 980),
        ("forecast", "disabled", 980),
    ]


def test_metered_output_limit_charged_without_using_truncated_text(tmp_path):
    script = Script(EDIT, {}, EDIT, FORECAST)

    class Provider:
        def complete(self, body):
            reply = script("fake", body)
            if body["thinking"]["type"] == "enabled":
                return reply.model_copy(update={"finish": "length", "content": "DO-NOT-USE"})
            return reply

    path = tmp_path / "meter.sqlite"
    call = DesignModel(Provider(), path=path)
    receipts = []
    result = experiment_writer.propose(call, receipts, CONTEXT)
    assert result.status == "proposal" and "DO-NOT-USE" not in result.model_dump_json()
    assert [r.stage for r in receipts] == [
        "draft-edit",
        "check-edit-limit",
        "check-edit",
        "forecast",
    ]
    assert len({r.input_sha256 for r in receipts}) == 4
    with closing(connect(path)) as db:
        rows = db.execute("select digest,finish,amount from requests order by rowid").fetchall()
    assert [r[0] for r in rows] == [r.input_sha256 for r in receipts]
    assert [r[1] for r in rows] == ["stop", "length", "stop", "stop"] and all(
        r[2] > 0 for r in rows
    )


@pytest.mark.parametrize("field", ["pins", "payment", "calculation", "evidence"])
def test_no_private_or_specialized_context_enters_experiment(field):
    with pytest.raises(ValueError, match="unpinned"):
        experiment_writer.propose(Script(), [], CONTEXT | {field: ["secret"]})


@pytest.mark.parametrize(
    "item",
    [
        dict(action=FORECAST["alternative"]),
        dict(down=FORECAST["up"]),
        dict(revision="A prior turn"),
        dict(eligible="e" * 320, compare="m" * 320),
        dict(compare=""),
        dict(rogue="new setting"),
    ],
)
def test_empty_or_incoherent_forecast_is_rejected(item):
    with pytest.raises(ValidationError):
        experiment_writer.Forecast.model_validate(FORECAST | item, context=CONTEXT)


def test_question_and_observation_have_distinct_authority():
    assert Edit(**EDIT).validate_change(CONTEXT)
    with pytest.raises(ValueError, match="maker"):
        Edit(**EDIT).validate_change(CONTEXT | dict(game="A game", playtest=REQUEST.brief))
    assert Edit(**EDIT).validate_change(
        CONTEXT | dict(game="A game", prior=[dict(field="question", text=REQUEST.brief)])
    )
    with pytest.raises(ValueError, match="maker"):
        Edit(**EDIT).validate_change(
            CONTEXT | dict(game="A game", prior=[dict(field="observation", text=REQUEST.brief)])
        )


def test_no_intervention_needed_and_optional_repair_must_be_explicit():
    clarification = dict(
        answer="The fare is missing.", question="What should the fare be?", revision=None
    )
    answer = experiment_writer.propose(Script(clarification), [], CONTEXT)
    assert answer.status == "clarify" and answer.question and not answer.experiment
    explanation = dict(answer="The two settings are identical.", question=None, revision=None)
    answer = experiment_writer.propose(Script(EDIT, explanation), [], CONTEXT)
    assert answer.status == "explanation" and not answer.experiment
    prompt = []

    def collect(stage, body):
        prompt.append(json.loads(body["messages"][1]["content"]))
        raise RuntimeError("transport interrupted")

    with pytest.raises(RuntimeError, match="transport"):
        experiment_writer.propose(collect, [], CONTEXT)
    assert len(prompt) == 1
