"""Independent comparisons on integers and boundary tests on malformed or absent observations."""

from decimal import Decimal
from typing import Any

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from pydantic import ValidationError

from .checks import OPS, Amount, Condition, Input, Observation, Rule, check_value, inspect

COUNT = Amount(value=1, unit="orders")
WHEN = Condition(field="is-open", op="eq", value=True)
ONE = Condition(field="served", op="le", value=COUNT)
LIMIT = Rule(
    name="limit", text="Serve at most one customer.", event="finish", when=[WHEN], expect=ONE
)
SAMPLE = Observation(
    case="one",
    event="finish",
    given={"is-open": True},
    baseline={"served": COUNT},
    candidate={"served": COUNT},
)


def change(row, **fields):
    return Observation.model_validate(row.model_dump() | fields)


@settings(max_examples=400, deadline=None, derandomize=True)
@given(
    st.sampled_from(list(OPS)),
    st.integers(-(2**53 - 1), 2**53 - 1),
    st.integers(-(2**53 - 1), 2**53 - 1),
    st.booleans(),
)
def test_values(op, x, y, reference):
    a, b = Amount(value=x, unit="ticks"), Amount(value=y, unit="ticks")
    target = Input(given="limit") if reference else b
    c = Condition(field="spent", op=op, value=target)
    flag, why = check_value(c, {"spent": a}, {"limit": b})
    compare = int(Decimal(x).compare(Decimal(y)))
    accepted = {"lt": (-1,), "eq": (0,), "ne": (-1, 1), "gt": (1,), "le": (-1, 0), "ge": (0, 1)}
    assert flag == (compare in accepted[op])
    assert why == ""


@pytest.mark.parametrize("value", [False, None, "8", 8.0, 2**53, -(2**53)])
def test_amount_is_a_bounded_integer(value: Any):
    with pytest.raises(ValidationError):
        Amount(value=value, unit="coins")


def test_inputs_preserve_units_and_types():
    assert check_value(WHEN, {"is-open": "true"}, {})[0] is None
    assert check_value(ONE, {"served": Amount(value=1, unit="minutes")}, {})[0] is None
    assert check_value(ONE, {}, {"served": COUNT})[0] is None
    c = Condition(field="a", op="gt", value=Input(given="b"))
    assert check_value(c, {"a": "4"}, {"b": "3"})[0] is None
    assert check_value(c, {"a": COUNT, "b": COUNT}, {})[0] is None
    with pytest.raises(ValidationError):
        Condition(field="a", op="gt", value="3")
    with pytest.raises(ValidationError):
        Observation(case="bad", event="turn", candidate={"v": 3})
    with pytest.raises(ValidationError):
        Observation(
            case="bad", event="turn", candidate={"v": {"value": 1, "unit": "a", "url": "invalid"}}
        )


def test_trigger_absence_and_unknown_are_distinct():
    for rows in [[], [change(SAMPLE, event="start")], [change(SAMPLE, given={"is-open": False})]]:
        assert inspect([LIMIT], rows).status == "untriggered"
    assert inspect([LIMIT], [change(SAMPLE, given={})]).status == "incomplete"
    assert inspect([LIMIT], [change(SAMPLE, candidate={})]).status == "incomplete"
    assert inspect([Rule(name="unknown", text="Keep the rhythm.")], [SAMPLE]).status == "unmodeled"
    two = LIMIT.model_copy(update={"when": [WHEN, Condition(field="staff", op="eq", value="open")]})
    # One false condition excludes that example even when another field is absent.
    assert inspect([two], [change(SAMPLE, given={"is-open": False})]).status == "untriggered"


def test_failed_required_case_and_untested_condition_cannot_disappear():
    only = LIMIT.model_copy(update={"required": ["one", "two"]})
    observed = inspect([only], [SAMPLE, change(SAMPLE, case="two", given={"is-open": False})])
    assert observed.status == "incomplete"
    assert observed.rules[0].missing_required == ["two"]
    assert observed.rules[0].outside == 1
    bare = Rule(name="taste", text="Keep the same mood.")
    assert inspect([LIMIT, bare], [SAMPLE]).status == "unmodeled"
    assert inspect([LIMIT], [SAMPLE]).status == "within_sample"
    assert inspect([LIMIT], [change(SAMPLE, baseline={})]).rules[0].outcomes == {
        "unknown_to_satisfied": 1
    }


def test_first_real_breach_wins_over_earlier_missing_values():
    double = {"served": {"value": 2, "unit": "orders"}}
    submitted = [
        change(SAMPLE, candidate={}),
        change(SAMPLE, case="two", candidate=double),
        change(SAMPLE, case="three", baseline=double, candidate=double),
        change(SAMPLE, case="four", baseline=double),
    ]
    result = inspect([LIMIT], submitted)
    assert result.status == "breach"
    rule = result.rules[0]
    assert rule.example and rule.example.case == "two"
    assert rule.example.baseline_state == "satisfied" and rule.example.observed != COUNT
    assert rule.outcomes == dict(
        satisfied_to_violated=1, violated_to_violated=1, violated_to_satisfied=1
    )
    assert rule.inconclusive == {"one": "missing served"}


def test_collisions_and_unknown_operators_are_rejected():
    with pytest.raises(ValueError):
        inspect([LIMIT], [SAMPLE, SAMPLE])
    with pytest.raises(ValueError):
        inspect([LIMIT, LIMIT], [SAMPLE])
    with pytest.raises(ValueError):
        inspect([], [])
    with pytest.raises(ValueError):
        inspect([LIMIT], [SAMPLE] * 97)
    with pytest.raises(ValidationError):
        Rule(name="broken", text="No trigger.", expect=ONE)
    with pytest.raises(ValidationError):
        Rule(name="broken", text="Missing predicate.", event="score")
    with pytest.raises(ValidationError):
        Condition.model_validate(dict(field="q", op="execute", value=True))
