"""Evaluate declared conditions on matched observations. No interpretation of design prose."""

from __future__ import annotations

from collections import Counter
from operator import eq, ge, gt, le, lt, ne
from typing import Annotated, Literal, Self

from pydantic import Field, StrictBool, StringConstraints, model_validator

from funatlas.studio.project_notes import Line
from funatlas.studio.sources import Key, Record

Token = Annotated[
    str, StringConstraints(strict=True, min_length=1, max_length=80, pattern=r"^[^\x00-\x1f\x7f]+$")
]
Operation = Literal["eq", "ne", "lt", "le", "gt", "ge"]
Status = Literal["within_sample", "breach", "incomplete", "untriggered", "unmodeled"]
OPS = {"eq": eq, "ne": ne, "lt": lt, "le": le, "gt": gt, "ge": ge}


class Amount(Record):
    value: int = Field(strict=True, ge=-(2**53 - 1), le=2**53 - 1)
    unit: Key


class Input(Record):
    """Resolve a threshold from the shared, declared inputs only."""

    given: Key


Value = Amount | StrictBool | Token
State = Annotated[dict[Key, Value], Field(max_length=32)]


class Condition(Record):
    field: Key
    op: Operation
    value: Value | Input

    @model_validator(mode="after")
    def ordered_amount(self) -> Self:
        if self.op not in ("eq", "ne") and not isinstance(self.value, (Amount, Input)):
            raise ValueError("Use a quantity and an explicit unit for an ordered comparison")
        return self


class Rule(Record):
    name: Key
    text: Line
    event: Key | None = None
    when: list[Condition] = Field(default_factory=list, max_length=8)
    expect: Condition | None = None
    required: list[Key] = Field(default_factory=list, max_length=24)

    @model_validator(mode="after")
    def complete(self) -> Self:
        if self.expect is None:
            if self.event or self.when or self.required:
                raise ValueError("A rule without a measurable check takes only a name and text")
        elif not self.event:
            raise ValueError("Name the triggering event")
        if len(self.required) != len(set(self.required)):
            raise ValueError("Use unique required sample names")
        return self


class Observation(Record):
    case: Key
    event: Key
    given: State = Field(default_factory=dict)
    baseline: State = Field(default_factory=dict)
    candidate: State = Field(default_factory=dict)


class Witness(Record):
    case: Key
    event: Key
    inputs: State
    field: Key
    expected: Value
    operator: Operation
    observed: Value
    baseline: Value | None
    baseline_state: Literal["satisfied", "violated", "unknown"]


class RuleResult(Record):
    name: Key
    status: Status
    triggered: int
    outside: int
    missing_required: list[Key]
    outcomes: dict[str, int]
    inconclusive: dict[Key, str]
    example: Witness | None


class Result(Record):
    status: Status
    rules: list[RuleResult]
    scope: Literal["submitted_examples_only"] = "submitted_examples_only"


def check_value(c: Condition, fields: State, given: State) -> tuple[bool | None, str]:
    observed = fields.get(c.field)
    if observed is None:
        return None, f"missing {c.field}"
    expected = c.value
    if isinstance(expected, Input):
        if expected.given not in given:
            return None, f"missing input {expected.given}"
        expected = given[expected.given]
    if type(observed) is not type(expected):
        return None, f"type mismatch for {c.field}"
    if isinstance(observed, Amount) and isinstance(expected, Amount):
        if observed.unit != expected.unit:
            return None, f"unit mismatch for {c.field}"
        return OPS[c.op](observed.value, expected.value), ""
    if c.op not in ("eq", "ne"):
        return None, f"ordered comparison requires quantity for {c.field}"
    return OPS[c.op](observed, expected), ""


def evaluate(rule: Rule, samples: list[Observation]) -> RuleResult:
    totals: Counter[str] = Counter()
    absent = set(rule.required)
    issues: dict[str, str] = {}
    example = None
    triggered = outside = 0
    relevant = (r for r in samples if r.event == rule.event and rule.expect is not None)
    for row in relevant:
        predicates = [check_value(c, row.given, row.given) for c in rule.when]
        if any(flag is False for flag, _ in predicates):
            outside += 1
            continue
        unknown = next((why for flag, why in predicates if flag is None), None)
        if unknown:
            issues[row.case] = f"trigger {unknown}"
            continue
        triggered += 1
        condition = rule.expect
        if condition is None:
            raise ValueError("No measurable predicate")
        result, why = check_value(condition, row.candidate, row.given)
        if result is None:
            issues[row.case] = why
            continue
        absent.discard(row.case)
        old, _ = check_value(condition, row.baseline, row.given)
        prior = "satisfied" if old is True else "violated" if old is False else "unknown"
        totals[prior + "_to_" + ("satisfied" if result else "violated")] += 1
        if not result and example is None:
            target = condition.value
            example = Witness(
                case=row.case,
                event=row.event,
                inputs=row.given,
                field=condition.field,
                expected=row.given[target.given] if isinstance(target, Input) else target,
                operator=condition.op,
                observed=row.candidate[condition.field],
                baseline=row.baseline.get(condition.field),
                baseline_state=prior,
            )
    if rule.expect is None:
        status = "unmodeled"
    elif example:
        status = "breach"
    elif issues or absent:
        status = "incomplete"
    elif not triggered:
        status = "untriggered"
    else:
        status = "within_sample"
    return RuleResult(
        name=rule.name,
        status=status,
        triggered=triggered,
        outside=outside,
        missing_required=sorted(absent),
        inconclusive=issues,
        outcomes=dict(totals),
        example=example,
    )


def inspect(rules: list[Rule], samples: list[Observation]) -> Result:
    if not 1 <= len(rules) <= 16 or len(samples) > 96:
        raise ValueError("Use one to sixteen rules and at most 96 observations")
    if len({r.name for r in rules}) != len(rules) or len({s.case for s in samples}) != len(samples):
        raise ValueError("Use unique rules and sample names")
    checks = [evaluate(r, samples) for r in rules]
    present = {r.status for r in checks}
    priority = ("breach", "incomplete", "unmodeled", "untriggered", "within_sample")
    return Result(status=next(s for s in priority if s in present), rules=checks)
