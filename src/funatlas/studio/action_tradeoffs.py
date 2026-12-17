"""Exact sensitivity of a visible choice to two user-supplied objectives."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable
from fractions import Fraction
from typing import Annotated, Self

from pydantic import Field, model_validator

from .choice_tree import Name, Seen
from .sources import Digest, Record

Number = Annotated[int, Field(strict=True, ge=-(10**9), le=10**9)]
Point = tuple[Number, Number]


class Range(Record):
    low: Point
    high: Point

    @model_validator(mode="after")
    def ordered(self) -> Self:
        if any(x > y for x, y in zip(self.low, self.high, strict=True)):
            raise ValueError("Each lower bound must be at most its upper bound.")
        return self


class Sample(Record):
    name: Name
    seen: Seen
    options: dict[Name, Point | Range] = Field(min_length=2, max_length=12)

    def bounds(self, action: str) -> Range:
        p = self.options[action]
        return p if isinstance(p, Range) else Range(low=p, high=p)


class Tradeoff(Record):
    axes: tuple[Name, Name]
    horizon: Seen
    samples: list[Sample] = Field(min_length=1, max_length=128)
    build: Digest | None = None

    @model_validator(mode="after")
    def meaningful(self) -> Self:
        menus = {(r.seen, tuple(sorted(r.options))) for r in self.samples}
        if self.axes[0] == self.axes[1] or not self.horizon.strip():
            raise ValueError("Name two distinct axes and the evaluation horizon.")
        if len({r.name for r in self.samples}) < len(self.samples) or any(
            not r.seen.strip() for r in self.samples
        ):
            raise ValueError("Supply unique cases and nonempty observations.")
        if sum(len(menu) for _, menu in menus) > 64:
            raise ValueError("Split the request by visible decision.")
        return self


class Region(Record):
    lower: str
    upper: str
    strict_witness: str | None


class Example(Record):
    scenario: str
    weight: str


class Option(Record):
    action: str
    dominated_by: list[str]
    possible_mean: Region | None
    guaranteed_mean: Region | None
    possible_each: Region | None
    guaranteed_each: Region | None
    strict_in_one_case: Example | None


class Menu(Record):
    seen: str
    scenarios: list[str]
    options: list[Option]


class TradeoffReport(Record):
    axes: tuple[str, str]
    horizon: str
    build: Digest | None
    menus: list[Menu]
    guidance: str = (
        "Higher values are better. Bounds include ties and give the weight on axis one. "
        "Axis two receives the remaining weight. A strict witness is one weight that defeats "
        "all rivals. Mean gives each case equal weight. Each requires the same action to be "
        "best on every hidden case in this menu. Possible permits one favorable assignment "
        "in the supplied ranges. Guaranteed covers every assignment. A single case may rely "
        "on hidden information. The weights are not player frequencies."
    )


def _region(gaps: Iterable[Point]) -> Region | None:
    left, right = Fraction(0), Fraction(1)
    tied = False
    for x, y in gaps:
        # w*x + (1-w)*y >= 0
        if x == y:
            if y < 0:
                return None
            tied |= y == 0
        elif x > y:
            left = max(left, Fraction(-y, x - y))
        else:
            right = min(right, Fraction(-y, x - y))
        if left > right:
            return None
    witness = None if tied or left == right else str((left + right) / 2)
    return Region(lower=str(left), upper=str(right), strict_witness=witness)


def _difference(a: Point, b: Point) -> Point:
    return a[0] - b[0], a[1] - b[1]


def _total(points: list[Point]) -> Point:
    return sum(x for x, _ in points), sum(y for _, y in points)


def _option(action: str, others: list[str], group: list[Sample]) -> Option:
    conservative = {k: list[Point]() for k in others}
    optimistic = {k: list[Point]() for k in others}
    example = None
    for row in group:
        selected = row.bounds(action)
        for k in others:
            competitor = row.bounds(k)
            conservative[k].append(_difference(selected.low, competitor.high))
            optimistic[k].append(_difference(selected.high, competitor.low))
        if example is None:
            region = _region([t[-1] for t in conservative.values()])
            if region and region.strict_witness:
                example = Example(scenario=row.name, weight=region.strict_witness)
    return Option(
        action=action,
        dominated_by=[
            k
            for k, t in optimistic.items()
            if all(max(x, y) <= 0 for x, y in t) and any(min(x, y) < 0 for x, y in t)
        ],
        possible_mean=_region(_total(t) for t in optimistic.values()),
        guaranteed_mean=_region(_total(t) for t in conservative.values()),
        possible_each=_region(p for window in optimistic.values() for p in window),
        guaranteed_each=_region(p for window in conservative.values() for p in window),
        strict_in_one_case=example,
    )


def inspect_tradeoffs(study: Tradeoff) -> TradeoffReport:
    study = Tradeoff.model_validate(study.model_dump())
    groups: dict[tuple[str, tuple[str, ...]], list[Sample]] = defaultdict(list)
    for row in study.samples:
        groups[row.seen, tuple(sorted(row.options))].append(row)
    results = []
    for (seen, actions), items in sorted(groups.items()):
        rows = sorted(items, key=lambda r: r.name)
        results.append(
            Menu(
                seen=seen,
                scenarios=[r.name for r in rows],
                options=[
                    _option(action, [k for k in actions if k != action], rows) for action in actions
                ],
            )
        )
    return TradeoffReport(axes=study.axes, horizon=study.horizon, build=study.build, menus=results)
