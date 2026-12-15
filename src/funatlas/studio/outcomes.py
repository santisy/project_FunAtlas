"""Show what a comparison of two observed groups leaves unresolved."""

from typing import Annotated, Self

from pydantic import Field, model_validator

from .sources import Record

N = Annotated[int, Field(strict=True, ge=1, le=100_000_000)]
Count = Annotated[int, Field(strict=True, ge=0, le=100_000_000)]


class Observation(Record):
    """One well-defined outcome per eligible person. No reviews, sessions or repeated turns."""

    exposed: N
    success_exposed: Count
    unexposed: N
    success_unexposed: Count

    @model_validator(mode="after")
    def coherent(self) -> Self:
        if self.success_exposed > self.exposed or self.success_unexposed > self.unexposed:
            raise ValueError("Successful players exceed the group size")
        return self


class World(Record):
    successes_if_all_exposed: int
    successes_if_none_exposed: int
    effect_pp: float


class Bounds(Record):
    observed: Observation
    group_difference_pp: float
    minimum: World
    maximum: World
    interpretation: str
    assumptions: str


def bounds(data: Observation) -> Bounds:
    n = data.exposed + data.unexposed
    x, y = data.success_exposed, data.success_unexposed

    def world(a: int, b: int) -> World:
        return World(
            successes_if_all_exposed=a, successes_if_none_exposed=b, effect_pp=100 * (a - b) / n
        )

    return Bounds(
        observed=data,
        group_difference_pp=100
        * (x * data.unexposed - y * data.exposed)
        / (data.exposed * data.unexposed),
        minimum=world(x, y + data.exposed),
        maximum=world(x + data.unexposed, y),
        interpretation="Both worlds give the observed counts. Each sets the two unobserved outcomes at opposite extremes. To narrow the range, inspect assignment and missing data or run a randomized comparison.",
        assumptions="One finite cohort, two well-defined conditions and one binary outcome per player. Each observed outcome equals that player's outcome under their own condition. No interference between players. No random assignment assumed. These percentage-point bounds express missing information, with no sampling confidence level.",
    )
