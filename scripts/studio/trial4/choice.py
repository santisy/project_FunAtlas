"""Compare draft options under the same subsequent card choices, even after a reorder."""

from collections import Counter
from dataclasses import dataclass
from itertools import product

from ..host import verify
from .domain import GOAL, TOTAL, artwork

OUTCOMES = {
    (True, False): "firstOnly",
    (False, True): "secondOnly",
    (True, True): "both",
    (False, False): "neither",
}


@dataclass(frozen=True)
class MatchedPlans:
    summary: dict
    alternatives: dict[str, str]


def plans(chart, seed, opening, offer):
    """A name identifies an ordinary card. None identifies the chosen upgrade in this hand."""
    upgrade = artwork(chart, seed, opening)[offer][0]
    start = opening + str(offer)
    results = {}
    for suffix in product("012", repeat=3):
        path = start + "".join(suffix)
        names = [artwork(chart, seed, path[:i])[int(path[i])][0] for i in range(3, 6)]
        roles = tuple(None if name == upgrade else name for name in names)
        verify(roles not in results, "A plan identifies more than one card sequence")
        results[roles] = path
    return results


def compare_draft(chart, seed) -> MatchedPlans:
    """Use the validated finite chart. Do not run a game program or use the arm assignment."""
    nodes = chart["skies"][str(seed)]
    totals = Counter(dict.fromkeys(OUTCOMES.values(), 0))
    alternatives = {}
    openings = {}
    for opening in sorted(p for p in nodes if len(p) == 2):
        cards = [name for name, _ in artwork(chart, seed, opening)]
        first, second = (plans(chart, seed, opening, i) for i in (0, 1))
        counts = Counter(dict.fromkeys(OUTCOMES.values(), 0))
        witnesses = {}
        for roles, left in first.items():
            if roles not in second:
                continue
            right = second[roles]
            alternatives[left] = right
            alternatives[right] = left
            result = OUTCOMES[nodes[left]["km"] >= GOAL, nodes[right]["km"] >= GOAL]
            counts[result] += 1
            if result in ("firstOnly", "secondOnly") and result not in witnesses:
                witnesses[result] = [
                    {"path": path, "km": nodes[path]["km"], "fuel": nodes[path]["fuel"]}
                    for path in (left, right)
                ]
        openings[opening] = {
            "choices": cards,
            "matched": counts.total(),
            **counts,
            "witnesses": witnesses,
        }
        totals.update(counts)
    matched = totals.total()
    verify(
        len(openings) == 9 and len(alternatives) == 2 * matched <= TOTAL, "Incomplete flight graph"
    )
    return MatchedPlans(
        {
            "matched": matched,
            "unmatchedPerCard": TOTAL // 2 - matched,
            **totals,
            "openingsWithBothDirections": sum(len(v["witnesses"]) == 2 for v in openings.values()),
            "openingsWithoutMatches": sum(v["matched"] == 0 for v in openings.values()),
            "openings": openings,
        },
        alternatives,
    )
