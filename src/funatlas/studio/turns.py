"""Small, exact turn search. A state is the set of played copies and current energy.

Marker effects are permanent for this turn. No arbitrary code or user-provided expression
is evaluated. Each edge consumes a distinct card, so at most ten plays are possible.
"""

from functools import cache
from typing import Annotated, Literal, Self

from pydantic import Field, model_validator

from .sources import Key, Record

Energy = Annotated[int, Field(ge=0, le=50, strict=True)]
Markers = Annotated[list[Key], Field(max_length=10)]


class Card(Record):
    """One physical copy. Pay first, then gain energy and permanent markers."""

    id: Key
    cost: Energy
    gain: Energy = 0
    requires: Markers = Field(default_factory=list)
    forbids: Markers = Field(default_factory=list)
    grants: Markers = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_markers(self) -> Self:
        if set(self.requires) & set(self.forbids) or any(
            len(x) != len(set(x)) for x in (self.requires, self.forbids, self.grants)
        ):
            raise ValueError("Use distinct markers, with no marker both required and forbidden")
        return self


class Turn(Record):
    """A fixed hand. Goal lists the distinct card ids that must all resolve this turn."""

    hand: list[Card] = Field(min_length=1, max_length=10)
    energy: Energy
    capacity: Energy
    markers: Markers = Field(default_factory=list)
    goal: list[Key] = Field(min_length=1, max_length=10)
    observed: list[Key] = Field(default_factory=list, max_length=11)

    @model_validator(mode="after")
    def inputs(self) -> Self:
        ids = {c.id for c in self.hand}
        if self.energy > self.capacity or len(ids) != len(self.hand):
            raise ValueError(
                "Initial energy must fit the capacity. Name every physical card separately"
            )
        if len(self.goal) != len(set(self.goal)) or len(self.markers) != len(set(self.markers)):
            raise ValueError("Duplicate goal or starting marker")
        if not (set(self.goal) | set(self.observed)) <= ids:
            raise ValueError("Use only card ids present in the hand")
        return self


class Play(Record):
    step: int
    card: Key
    before: int
    paid: int
    gained: int
    overflow: int
    after: int
    new_markers: list[Key]
    goal_still_reachable: bool


class Block(Record):
    step: int
    card: Key
    reason: Literal["already_played", "missing_marker", "forbidden_marker", "insufficient_energy"]
    markers: list[Key] = Field(default_factory=list)
    shortfall: int = 0


class Trace(Record):
    possible: bool
    viable_first: list[Key]
    legal_without_path: list[Key]
    blocked_first: list[Block]
    shortest_example: list[Play]
    extra_starting_energy: int | None
    observed_steps: list[Play]
    first_lost_opportunity: int | None
    first_invalid: Block | None
    observation: Literal["absent", "invalid", "achieved", "open", "closed"]
    interpretation: str
    assumptions: str


def trace(turn: Turn) -> Trace:
    cards = turn.hand
    slots = {c.id: i for i, c in enumerate(cards)}
    goal = sum(1 << slots[name] for name in turn.goal)
    required = [set(c.requires) for c in cards]
    forbidden = [set(c.forbids) for c in cards]

    @cache
    def markers(used: int) -> frozenset[str]:
        flags = set(turn.markers)
        for i, c in enumerate(cards):
            if used & (1 << i):
                flags.update(c.grants)
        return frozenset(flags)

    def legal(used: int, energy: int, i: int) -> bool:
        return (
            not used & (1 << i)
            and energy >= cards[i].cost
            and required[i] <= markers(used)
            and not forbidden[i] & markers(used)
        )

    def reason(used: int, energy: int, i: int, step: int) -> Block:
        card = cards[i]
        if used & (1 << i):
            return Block(step=step, card=card.id, reason="already_played")
        if missing := required[i] - markers(used):
            return Block(step=step, card=card.id, reason="missing_marker", markers=sorted(missing))
        if conflict := forbidden[i] & markers(used):
            return Block(
                step=step, card=card.id, reason="forbidden_marker", markers=sorted(conflict)
            )
        return Block(
            step=step, card=card.id, reason="insufficient_energy", shortfall=card.cost - energy
        )

    def play(used: int, energy: int, i: int) -> tuple[int, int]:
        return used | (1 << i), min(turn.capacity, energy - cards[i].cost + cards[i].gain)

    @cache
    def shortest(used: int, energy: int) -> tuple[int, ...] | None:
        if used & goal == goal:
            return ()
        best = None
        for i in range(len(cards)):
            if legal(used, energy, i):
                suffix = shortest(*play(used, energy, i))
                if suffix is not None and (best is None or len(suffix) + 1 < len(best)):
                    best = (i, *suffix)
                    if len(best) == (goal & ~used).bit_count():
                        break
        return best

    def replay(sequence: tuple[int, ...]) -> tuple[list[Play], Block | None, int, int | None]:
        used = 0
        energy = turn.energy
        steps: list[Play] = []
        lost = None
        for step, i in enumerate(sequence, 1):
            if not legal(used, energy, i):
                return steps, reason(used, energy, i, step), used, lost
            card = cards[i]
            after, remaining = play(used, energy, i)
            viable = shortest(after, remaining) is not None
            if lost is None and not viable and shortest(used, energy) is not None:
                lost = step
            gained = remaining - energy + card.cost
            steps.append(
                Play(
                    step=step,
                    card=card.id,
                    before=energy,
                    paid=card.cost,
                    gained=gained,
                    overflow=card.gain - gained,
                    after=remaining,
                    new_markers=sorted(markers(after) - markers(used)),
                    goal_still_reachable=viable,
                )
            )
            used, energy = after, remaining
        return steps, None, used, lost

    path = shortest(0, turn.energy)
    good = []
    dead = []
    blocks = []
    for i, card in enumerate(cards):
        if not legal(0, turn.energy, i):
            blocks.append(reason(0, turn.energy, i, 1))
        elif shortest(*play(0, turn.energy, i)) is None:
            dead.append(card.id)
        else:
            good.append(card.id)
    # More energy can never disable a play in this model. Search within the same capacity.
    extra = None
    if path is not None:
        extra = 0
    elif shortest(0, turn.capacity) is not None:
        lo, hi = turn.energy + 1, turn.capacity
        while lo < hi:
            mid = (lo + hi) // 2
            if shortest(0, mid) is None:
                lo = mid + 1
            else:
                hi = mid
        extra = lo - turn.energy
    history, invalid, used, lost = replay(tuple(slots[k] for k in turn.observed))
    observation: Literal["absent", "invalid", "achieved", "open", "closed"]
    if invalid:
        observation = "invalid"
    elif not history:
        observation = "absent"
    elif used & goal == goal:
        observation = "achieved"
    else:
        observation = "open" if history[-1].goal_still_reachable else "closed"
    if path is None:
        note = "No sequence reaches the goal from this hand."
        note += (
            " Even a full energy meter would fail."
            if extra is None
            else f" Adding {extra} starting energy is sufficient."
        )
    elif lost is not None:
        note = f"The goal was reachable until legal action {lost}. Compare that prefix with the example and check what the player could predict."
    elif dead:
        note = "Some legal first plays prevent this goal. They may still serve other goals."
    else:
        note = "At least one sequence can reach the goal. The example minimizes card count and breaks ties by input order."
    if invalid:
        note += f" The reported action at step {invalid.step} is illegal under the supplied rules."
    answer = Trace(
        possible=path is not None,
        viable_first=good,
        legal_without_path=dead,
        blocked_first=blocks,
        shortest_example=replay(path or ())[0],
        extra_starting_energy=extra,
        observed_steps=history,
        first_lost_opportunity=lost,
        first_invalid=invalid,
        observation=observation,
        interpretation=note,
        assumptions="One fixed hand, each physical copy once. Require all named markers and forbid any listed blocker. Pay before gaining energy up to capacity, then grant permanent markers. No draws, removals, enemy moves or hidden information. Goal means all target ids played. Trace positions start at one. Reachability says nothing about preference or enjoyment.",
    )
    shortest.cache_clear()
    markers.cache_clear()
    return answer
