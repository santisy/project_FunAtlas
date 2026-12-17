"""Only the first reader, the two short lists and the live plan can request another pass."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from research.maker_workflows.architecture.common import check


@dataclass(frozen=True)
class ShortRead:
    ready: str
    valid: bool
    selected: tuple[str, ...]
    candidates: tuple[str, ...]
    other_approach: tuple[str, ...]
    needs: int

    def decide(self, strategy: Literal["ready", "overlap"]):
        check(strategy in ("ready", "overlap"), "Unknown strategy")
        check(self.needs in (1, 2), "Use the question-only plan")
        for pool in (self.candidates, self.other_approach):
            check(len(set(pool)) == len(pool) == 24, "Need two eligible short lists")
        check(self.ready in ("0", "1", "2"), "Invalid readiness")
        if not self.valid:
            return 96
        check(
            len(self.selected) == len(set(self.selected)) == 8
            and set(self.selected) <= set(self.candidates),
            "Bad short selection",
        )
        if self.ready != "2":
            return 96
        if strategy == "overlap" and not set(self.selected[: self.needs]) <= set(
            self.other_approach
        ):
            return 96
        return 24


def routes(plans, short, lists):
    check(
        set(short) == set(plans) and all(set(lists[k]) == set(short) for k in ("C24", "M24")),
        "Mismatched plans",
    )
    cases = {}
    for q, inputs in plans.items():
        check(set(inputs) == {"parts", "query", "search", "genre"}, "Extra plan fields")
        check(set(short[q]) == {"C24", "M24"}, "No access to long reader")
        cases[q] = {}
        for indicator, other in (("M", "C"), ("C", "M")):
            key = indicator + "24"
            info = short[q][key]
            check(set(info) == {"ready", "valid", "keys"}, "No answer labels")
            case = ShortRead(
                info["ready"],
                info["valid"],
                tuple(info["keys"]),
                tuple(lists[key][q]),
                tuple(lists[other + "24"][q]),
                len(inputs["parts"]),
            )
            for policy in ("ready", "overlap"):
                cases[q][indicator + "-" + policy] = indicator + str(case.decide(policy))
    return cases


def costs(depth):
    check(depth in (24, 96), "Unsupported read")
    return 24 if depth == 24 else 120
