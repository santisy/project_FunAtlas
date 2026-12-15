"""Exact first-hand feasibility under uniform sampling without replacement.

A flex card fills one role. Counting the presence of two tags on the same physical card as two
plays is a common error. Conditional fixed cards occupy hand space and leave the random pool.
"""

from itertools import product
from math import comb
from typing import Annotated, Literal, Self

from pydantic import Field, model_validator

from .sources import Record

Count = Annotated[int, Field(strict=True, ge=0, le=500)]
Cost = Annotated[int, Field(strict=True, ge=0, le=100)]
Counts = tuple[int, int, int, int]


class Fixed(Record):
    """Copies guaranteed in this hand. They are already included in the deck and hand totals."""

    a: Count = 0
    b: Count = 0
    flex: Count = 0
    other: Count = 0

    @property
    def counts(self) -> Counts:
        return self.a, self.b, self.flex, self.other


class Draw(Record):
    """Disjoint counts. a and b are exclusive, flex can pay for one role, rest are other cards."""

    sampling: Literal["uniform_without_replacement"] = "uniform_without_replacement"
    deck: int = Field(strict=True, ge=1, le=500)
    hand: int = Field(strict=True, ge=0, le=25)
    goal: Literal["one", "pair"] = "pair"
    a: Count
    b: Count = 0
    flex: Count = 0
    cost_a: Cost = 1
    cost_b: Cost = 1
    cost_flex: Cost = 1
    energy: int = Field(strict=True, ge=0, le=200)
    fixed: Fixed = Field(default_factory=Fixed)

    @property
    def counts(self) -> Counts:
        return self.a, self.b, self.flex, self.deck - self.a - self.b - self.flex

    @model_validator(mode="after")
    def coherent(self) -> Self:
        if self.goal == "one" and self.b:
            raise ValueError("For one role, count other cards outside a and flex")
        if self.hand > self.deck or sum(self.fixed.counts) > self.hand:
            raise ValueError("The hand includes all guaranteed cards and must fit the deck")
        if any(n < k for n, k in zip(self.counts, self.fixed.counts, strict=True)):
            raise ValueError("Cards must be disjoint, and guaranteed copies must exist")
        return self


class Odds(Record):
    spec: Draw
    # Strings preserve arbitrary precision in JavaScript clients.
    equally_likely_hands: str
    available_hands: str
    payable_hands: str
    available: float
    playable: float
    blocked_by_cost: float
    missing: float
    example_blocked: Fixed | None
    example_required_energy: int | None


class Comparison(Record):
    before: Odds
    after: Odds
    availability_delta_pp: float
    playable_delta_pp: float
    changed_fields: list[str]
    interpretation: str
    assumptions: str


def cheapest(spec: Draw, hand: Fixed) -> int | None:
    """Minimize cost over feasible assignments of distinct cards to roles."""
    a, b, x = hand.a, hand.b, hand.flex
    costs = []
    if spec.goal == "one":
        if a:
            costs.append(spec.cost_a)
        if x:
            costs.append(spec.cost_flex)
    else:
        if a and b:
            costs.append(spec.cost_a + spec.cost_b)
        if a and x:
            costs.append(spec.cost_a + spec.cost_flex)
        if b and x:
            costs.append(spec.cost_b + spec.cost_flex)
        if x >= 2:
            costs.append(2 * spec.cost_flex)
    return min(costs, default=None)


def odds(spec: Draw) -> Odds:
    fixed = spec.fixed
    pool = tuple(n - k for n, k in zip(spec.counts, fixed.counts, strict=True))
    draw = spec.hand - sum(fixed.counts)
    total = comb(sum(pool), draw)
    seen = available = payable = 0
    witness = None
    need = None
    # For each type count the combinations of physical cards, not unique card names.
    ways = [[comb(n, k) for k in range(min(n, draw) + 1)] for n in pool]
    for a, b, x in product(*(range(len(v)) for v in ways[:3])):
        other = draw - a - b - x
        if other < 0 or other > pool[3]:
            continue
        weight = ways[0][a] * ways[1][b] * ways[2][x] * ways[3][other]
        seen += weight
        hand = Fixed(a=a + fixed.a, b=b + fixed.b, flex=x + fixed.flex, other=other + fixed.other)
        minimum = cheapest(spec, hand)
        if minimum is None:
            continue
        available += weight
        if minimum <= spec.energy:
            payable += weight
        elif need is None or minimum < need:
            witness, need = hand, minimum
    if seen != total:
        raise ArithmeticError("Missing outcomes")
    return Odds(
        spec=spec,
        equally_likely_hands=str(total),
        available_hands=str(available),
        payable_hands=str(payable),
        available=available / total,
        playable=payable / total,
        blocked_by_cost=(available - payable) / total,
        missing=(total - available) / total,
        example_blocked=witness,
        example_required_energy=need,
    )


def compare(before: Draw, after: Draw) -> Comparison:
    if before.goal != after.goal:
        raise ValueError("Both variants must have the same target")
    a, b = odds(before), odds(after)
    changed = [k for k, v in before.model_dump().items() if v != after.model_dump()[k]]

    def delta(key: str) -> float:
        x, y = int(a.equally_likely_hands), int(b.equally_likely_hands)
        return 100 * (int(getattr(b, key)) * x - int(getattr(a, key)) * y) / (x * y)

    available, playable = delta("available_hands"), delta("payable_hands")
    if available > 0 and playable <= 0:
        explanation = "More hands contain the pieces, yet no more hands can pay for them. Check costs and available energy."
    elif playable > 0:
        explanation = "More starting hands can pay for the target. Verify valid targets, actual use and player experience separately."
    elif playable < 0:
        explanation = "Fewer hands can pay for the target under these assumptions."
    else:
        explanation = "Payable odds did not change. The same probability can conceal different hands and costs."
    if len(changed) > 1:
        explanation += (
            " Several fields changed. The comparison cannot isolate one field's contribution."
        )
    return Comparison(
        before=a,
        after=b,
        changed_fields=changed,
        availability_delta_pp=available,
        playable_delta_pp=playable,
        interpretation=explanation,
        assumptions="Guaranteed copies count toward hand and deck sizes. Sample the rest uniformly without replacement. A, B, flex and other are disjoint. A flex copy fills one role. A single needs A. A pair needs two distinct cards, one for each role. Only initial energy and fixed costs apply. No redraws, refunds, shared-pile information, targeting, known draw order or player behavior. First hand only. Deltas in percentage points.",
    )
