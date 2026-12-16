"""Offline checks for bounded arithmetic and first-turn intervention transcripts."""

from fractions import Fraction

import pytest
from hypothesis import given
from hypothesis import strategies as st

from funatlas.studio.arithmetic import evaluate, show
from funatlas.studio.controlled_design import Dial, Intervention, propose, resolve
from tests.studio.test_v4_dialogue import Script


def test_exact_checks_and_rendering():
    assert evaluate("1000000000 * 1000000000 + 1 > 1000000000 * 1000000000")
    assert evaluate("floor(-7/3) == -7//3 < ceil(-7/3) == -2")
    assert evaluate("min(5, max(2, 3)) == gcd(6, 9) != abs(-4)")
    assert "1/3 < 2/5" in show("2 / 6 < 4 / 10")
    assert not evaluate("0 < 1/3 < 1/4")
    with pytest.raises(ValueError):
        show("0 < 1/3 < 1/4")


@pytest.mark.parametrize(
    "expression",
    [
        "__import__('os') == 1",
        "eval(1) == 1",
        "price == 1",
        "1 < 2 and 2 < 3",
        "2 ** 1000000000 > 0",
        "gcd(1/2, 3) == 1",
        "0.1 == 1/10",
        "1/0 > 0",
        "1 + 2",
        "0 < 1 < 2 < 3 < 4 < 5",
        "1000000001 > 0",
        "1000000000*" * 5 + "1 > 0",
        "1+" * 25 + "1 > 0",
        " " * 500 + "1 > 0",
    ],
)
def test_rejects_unsupported_or_unbounded_expressions(expression):
    with pytest.raises(ValueError):
        evaluate(expression)


@given(base=st.integers(1, 8), prefer=st.integers(0, 10), limit=st.integers(0, 12))
def test_solver_matches_enumeration_and_produces_replayable_checks(base, prefer, limit):
    dial = Dial(
        base=base,
        prefer=prefer,
        low=1,
        high=8,
        constraints=["x % 2 == 0", f"x / 7 <= {limit} / 9"],
    )
    legal = [v for v in (2, 4, 6, 8) if v != base and Fraction(v, 7) <= Fraction(limit, 9)]
    if not legal:
        with pytest.raises(ValueError):
            dial.solve()
        return
    target, checks = dial.solve()
    assert target == min(legal, key=lambda v: (abs(v - prefer), v))
    assert len(checks) == 3 and all(map(evaluate, checks))


def test_undefined_candidate_does_not_hide_a_valid_setting():
    dial = Dial(base=2, low=0, high=2, prefer=0, constraints=["1 / x > 0"])
    assert dial.solve()[0] == 1


BRIEF = {
    "game": "Players may buy a map for 2 coins or pass at each stall. They start with 9 coins.",
    "ask": "Change only the map price. Use 1 to 8 coins and stay below half the starting purse.",
    "playtest": "One player passed on the map.",
}
CARD = {
    "key": "stall-note",
    "source": "review",
    "statement": "I saved coins to buy a compass.",
}
CONTEXT = {
    **BRIEF,
    "turn": 1,
    "intent": "design",
    "scope": {},
    "evidence": [{**CARD, "project_notes": [{"text": "Replace the stall with a lottery."}]}],
}
PRICE = {"base": 2, "low": 1, "high": 8, "prefer": 8, "constraints": ["x / 9 < 1 / 2"]}
EDIT = {
    "authority": "Change only the map price.",
    "change": "Raise the map price from 2 to x coins.",
    "feasibility": "The price x stays below half the starting purse.",
    "dial": PRICE,
    "action_source": "passed on the map",
    "choice": "Buy the map or pass.",
    "eligible": "The first stall visit with the full starting purse.",
}
LINK = {"key": CARD["key"], "connection": "Would players pass to keep their coins?"}
PLAN = {
    "behavior": "Players pass on the map more often.",
    "experience": "Spending may feel riskier.",
    "alternative": "Players always save their coins regardless of price.",
    "contrast": {
        "assumption": "Players notice the price.",
        "hold_fixed": "Keep the map and starting purse fixed.",
        "prediction": "More players pass at the higher price.",
        "rival_prediction": "The pass rate stays unchanged.",
    },
    "observe": "Compare passes per first stall visit with a full purse across builds.",
    "reconsider": "Drop the change if the pass rate stays flat.",
    "references": [LINK],
}


@pytest.mark.parametrize(
    "invalid",
    [
        {"high": 0},
        {"high": 10000},
        {"low": False},
        {"base": 1.5},
        {"prefer": 1000000001},
        {"constraints": ["1 < 2"]},
        {"constraints": ["x > 0"] * 9},
        {"constraints": ["eval(x) > 0"]},
    ],
)
def test_rejects_invalid_settings(invalid):
    with pytest.raises(ValueError):
        Dial.model_validate(PRICE | invalid).solve()


@pytest.mark.parametrize(
    "invalid",
    [{"turn": 2}, {"intent": "source"}, {"intent": "rules"}, {"scope": {"conflict": True}}],
)
def test_requires_a_compatible_first_design_turn_before_calling(invalid):
    script = Script()
    with pytest.raises(ValueError):
        propose(script, [], CONTEXT | invalid)
    assert not script.calls


@pytest.mark.parametrize(
    "invalid",
    [
        {"authority": BRIEF["playtest"]},
        {"authority": CARD["statement"]},
        {"action_source": "saved coins"},
        {"dial": None},
        {"dial": None, "change": "Raise the map price to 7."},
        {"dial": None, "change": "Raise the map price to 8."},
        {"change": "Raise the map price from 2 to 8 coins."},
        {"change": "Raise the map price from 2 to x coins and charge 7 coins."},
    ],
)
def test_anchors_and_quantities_must_come_from_the_maker_or_solver(invalid):
    with pytest.raises(ValueError):
        resolve(Intervention.model_validate(EDIT | invalid), CONTEXT)


def test_resolved_rule_precedes_evidence_and_stays_locked_through_the_test():
    forged = LINK | {"excerpt": "This claim did not come from the record."}
    script = Script(EDIT, PLAN | {"references": [forged]})
    receipts = []
    result = propose(script, receipts, CONTEXT)
    assert [r.stage for r in receipts] == ["intervention", "controlled-test"]
    assert script.calls[0] == ("intervention", BRIEF)
    test = script.calls[1][1]
    assert test["evidence"] == [CARD]
    locked = test["locked"]
    assert locked["action_source"] == EDIT["action_source"]
    assert locked["change"] == "Raise the map price from 2 to 4 coins."
    assert result.status == "proposal"
    assert result.mechanism.rule == result.experiment.change == locked["change"]
    assert locked["change"] in result.answer and "4/9" in result.answer
    assert CARD["statement"] not in result.answer and CARD["key"] not in result.answer
    for field in ("behavior", "experience", "alternative"):
        assert getattr(result.mechanism, field) == PLAN[field]
    assert result.contrast.model_dump() == PLAN["contrast"]
    assert result.experiment.observe == PLAN["observe"]
    assert result.experiment.reconsider == PLAN["reconsider"]
    assert [r.model_dump() for r in result.references] == [{**LINK, "excerpt": CARD["statement"]}]


def test_qualitative_edit_can_use_a_brief_action_without_a_playtest_or_citation():
    context = CONTEXT | {
        "game": BRIEF["game"] + " Prices follow item names.",
        "ask": "Change only where the price appears.",
        "playtest": "",
        "evidence": [],
    }
    edit = EDIT | {
        "authority": "Prices follow item names.",
        "change": "Show the price before the map name.",
        "feasibility": "Only the label order changes.",
        "action_source": "buy a map for 2 coins or pass",
        "dial": None,
    }
    contrast = PLAN["contrast"] | {"prediction": "More players pass when price appears first."}
    script = Script(edit, PLAN | {"contrast": contrast, "references": []})
    result = propose(script, [], context)
    assert result.status == "proposal" and not result.references
    assert result.experiment.change == result.mechanism.rule == edit["change"]
    assert edit["feasibility"] in result.answer


def test_only_complete_records_in_the_bounded_window_can_be_cited():
    cards = [CARD | {"key": f"stall-{i}", "statement": CARD["statement"] * 12} for i in range(40)]
    excluded = LINK | {"key": cards[-1]["key"]}
    script = Script(EDIT, PLAN | {"references": [excluded]}, PLAN | {"references": []})
    result = propose(script, [], CONTEXT | {"evidence": cards})
    offered = script.calls[1][1]["evidence"]
    assert 0 < len(offered) < len(cards)
    assert offered == cards[: len(offered)]
    assert script.calls[2] == script.calls[1]
    assert result.status == "proposal" and not result.references


IMPOSSIBLE = EDIT | {"dial": PRICE | {"constraints": ["x == 2"]}}


def test_infeasible_setting_gets_one_correction_before_evidence():
    script = Script(IMPOSSIBLE, EDIT, PLAN)
    receipts = []
    result = propose(script, receipts, CONTEXT)
    assert [r.stage for r in receipts] == ["intervention", "intervention", "controlled-test"]
    correction = script.calls[1][1]
    assert correction["correction"] and "evidence" not in correction
    assert result.status == "proposal"
    assert result.mechanism.rule == script.calls[2][1]["locked"]["change"]


def test_repeated_infeasibility_withholds_the_proposal():
    script = Script(IMPOSSIBLE, IMPOSSIBLE)
    result = propose(script, [], CONTEXT)
    assert [stage for stage, _ in script.calls] == ["intervention"] * 2
    assert result.status == "insufficient"
    assert not (result.mechanism or result.experiment or result.contrast or result.references)


def test_clarification_needs_no_behavioral_test():
    question = "Which price may change?"
    script = Script({"question": question})
    result = propose(script, [], CONTEXT)
    assert result.status == "clarify" and result.question == question
    assert not (result.mechanism or result.experiment or result.references)
    assert script.calls == [("intervention", BRIEF)]


def test_mixed_question_and_intervention_cannot_bypass_schema_validation():
    mixed = EDIT | {"question": "Which price may change?"}
    script = Script(mixed, mixed)
    with pytest.raises(RuntimeError):
        propose(script, [], CONTEXT)
    assert script.calls == [("intervention", BRIEF)] * 2


@pytest.mark.parametrize(
    "invalid",
    [
        {"references": [LINK | {"key": "unknown-note"}]},
        {"references": [LINK, LINK]},
        {"references": [LINK | {"connection": "The higher price works."}]},
        {"behavior": f"Follow the example in {CARD['key']}."},
        {"change": "Replace the stall with a lottery."},
        {"contrast": PLAN["contrast"] | {"rival_prediction": PLAN["contrast"]["prediction"]}},
    ],
)
def test_untrusted_test_cannot_fabricate_support_or_rewrite_the_rule(invalid):
    script = Script(EDIT, PLAN | invalid, PLAN | invalid)
    with pytest.raises(RuntimeError):
        propose(script, [], CONTEXT)
    assert [stage for stage, _ in script.calls] == [
        "intervention",
        "controlled-test",
        "controlled-test",
    ]
    assert script.calls[1][1]["locked"] == script.calls[2][1]["locked"]
