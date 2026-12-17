"""Finite, deterministic scenarios. The server never executes or imports a maker's game."""

from collections.abc import Callable, Iterable
from typing import Annotated, Literal, Self

from pydantic import Field, StringConstraints, model_validator

from .sources import Digest, Record

LIMIT = 8192
DEPTH = 32
Name = Annotated[str, StringConstraints(pattern=r"^[a-zA-Z0-9][a-zA-Z0-9._-]{0,63}$")]
Seen = Annotated[
    str, StringConstraints(min_length=1, max_length=96, pattern=r"^[^\x00-\x1f\x7f]+$")
]
Outcome = Literal["win", "loss", "unknown"]
Index = Annotated[int, Field(ge=1, lt=LIMIT, strict=True)]


class Node(Record):
    """Each information token and the set of available action codes are player-visible."""

    seen: Seen | None = None
    moves: dict[Name, Index] = Field(default_factory=dict, max_length=16)
    outcome: Outcome | None = None

    @model_validator(mode="after")
    def either(self) -> Self:
        if self.outcome is None:
            if not self.moves or not self.seen or not self.seen.strip():
                raise ValueError("A decision requires an observation and all available choices.")
        elif self.moves or self.seen is not None:
            raise ValueError("A terminal or unknown frontier cannot also offer choices.")
        return self


class Scenario(Record):
    name: Name
    nodes: list[Node] = Field(min_length=1, max_length=LIMIT)

    @model_validator(mode="after")
    def tree(self) -> Self:
        depths = [-1] * len(self.nodes)
        depths[0] = 0
        for i, state in enumerate(self.nodes):
            if not 0 <= depths[i] <= DEPTH:
                raise ValueError("Disconnected or overlong path.")
            for child in state.moves.values():
                if not i < child < len(depths) or depths[child] != -1:
                    raise ValueError("Use forward indices and one parent per node.")
                depths[child] = depths[i] + 1
        return self


class Route(Record):
    scenario: Name
    moves: list[Name] = Field(max_length=DEPTH)


class ChoiceStudy(Record):
    """Every decision must enumerate every action. Unknown subtrees have an explicit leaf."""

    scenarios: list[Scenario] = Field(min_length=1, max_length=64)
    follow: Route | None = None
    build: Digest | None = None

    @model_validator(mode="after")
    def complete(self) -> Self:
        if sum(len(s.nodes) for s in self.scenarios) > LIMIT:
            raise ValueError("Expected at most 8192 states across all scenarios.")
        if len({s.name for s in self.scenarios}) != len(self.scenarios):
            raise ValueError("A scenario must appear only once.")
        if self.follow:
            path = self.follow
            game = next((s for s in self.scenarios if s.name == path.scenario), None)
            if not game:
                raise ValueError("The replay names an unknown scenario.")
            i = 0
            for move in path.moves:
                choices = game.nodes[i].moves
                if move not in choices:
                    raise ValueError("A replay move is unavailable at that point.")
                i = choices[move]
        return self


def explore(
    name: str,
    observe: Callable[[tuple[str, ...]], Outcome | tuple[str, Iterable[str]]],
    *,
    budget: int = LIMIT,
) -> Scenario:
    """Maker-side helper for a pure function of an action prefix. Refuse silent truncation."""
    if type(budget) is not int or not 1 <= budget <= LIMIT:
        raise ValueError("Invalid node budget.")
    queue: list[tuple[str, ...]] = [()]
    nodes = []
    for path in queue:
        item = observe(path)
        if isinstance(item, str):
            nodes.append(Node(outcome=item))
            continue
        seen, actions = item
        if isinstance(actions, str):
            raise ValueError("Supply an iterable of distinct action names.")
        moves: dict[str, int] = {}
        for action in actions:
            if action in moves or len(moves) == 16:
                raise ValueError("Provide up to 16 distinct choices.")
            if len(queue) >= budget or len(path) >= DEPTH:
                raise ValueError("Study limit exceeded. Mark unexplored prefixes as unknown.")
            moves[action] = len(queue)
            queue.append((*path, action))
        nodes.append(Node(seen=seen, moves=moves))
    return Scenario(name=name, nodes=nodes)
