"""Check an explicit conjunction against the observed goal and show irreducible conflicts."""

from __future__ import annotations

from typing import Literal, Self

from pydantic import model_validator

from funatlas.studio.sources import Key, Record

from ..lab.checks import Condition, Input, check_value
from ..lab.paths import Path, Prefix
from ..outcomes.compare import Snapshot


class Part(Record):
    name: Key
    test: Condition

    @model_validator(mode="after")
    def fixed(self) -> Self:
        if isinstance(self.test.value, Input):
            raise ValueError("Use a fixed terminal condition")
        return self


class Conflict(Record):
    requirements: list[Key]
    # Each value points into examples, using a zero-based index.
    without: dict[Key, int]


class Attainable(Record):
    path: Path
    satisfied: list[Key]


class Limits(Record):
    status: Literal["verified_on_tree", "incomplete", "goal_mismatch"]
    checked_endings: int
    branch_endings: int | None = None
    conflicts: list[Conflict] | None = None
    examples: list[Attainable] | None = None
    next_check: Path | None = None
    reason: str | None = None


def explain(snapshot: Snapshot, parts: list[Part], prefix: Prefix) -> Limits | None:
    """Only explain a known closed branch. Validate the proposed subgoals over the entire tree."""
    if not parts:
        return None
    labels = [part.name for part in parts]
    full = (1 << len(parts)) - 1
    representative = {}
    examined = below = 0
    for path, (won, values) in snapshot.endings.items():
        mask = 0
        for i, part in enumerate(parts):
            flag, why = check_value(part.test, values, {})
            if flag is None:
                return Limits(
                    status="incomplete", checked_endings=examined, next_check=list(path), reason=why
                )
            mask |= int(flag) << i
        examined += 1
        if (mask == full) != won:
            return Limits(
                status="goal_mismatch",
                checked_endings=examined,
                next_check=list(path),
                reason="Conjunction differs from the observed goal",
            )
        if path[: len(prefix)] == prefix:
            representative.setdefault(mask, path)
            below += 1
    if not below or full in representative:
        raise ValueError("Choose a closed observed branch")

    # A set is feasible if any observed superset is feasible. Propagate one real witness.
    achievable = dict(representative)
    for mask in range(full, 0, -1):
        if mask in achievable:
            for bit in range(len(parts)):
                if mask & (1 << bit):
                    achievable.setdefault(mask ^ (1 << bit), achievable[mask])
    examples = []
    ids = {}
    outcomes = {path: k for k, path in representative.items()}

    def witness(subset):
        path = achievable[subset]
        if path not in ids:
            ids[path] = len(examples)
            names = [name for i, name in enumerate(labels) if outcomes[path] & (1 << i)]
            examples.append(Attainable(path=list(path), satisfied=names))
        return ids[path]

    conflicts = []
    for mask in sorted(range(1, full + 1), key=lambda x: (x.bit_count(), x)):
        if mask in achievable:
            continue
        smaller = {name: mask ^ (1 << i) for i, name in enumerate(labels) if mask & (1 << i)}
        if all(k in achievable for k in smaller.values()):
            conflicts.append(
                Conflict(
                    requirements=list(smaller), without={k: witness(v) for k, v in smaller.items()}
                )
            )
    return Limits(
        status="verified_on_tree",
        checked_endings=examined,
        branch_endings=below,
        conflicts=conflicts,
        examples=examples,
    )
