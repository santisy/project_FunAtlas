"""Change exactly one lane in the development hybrid. Check the existing full order first."""

from __future__ import annotations

from statistics import mean

from funatlas.studio.handbook_search import combine
from funatlas.studio.statement_search import weave
from research.maker_workflows.architecture.common import check, read
from research.maker_workflows.architecture.development import items
from research.maker_workflows.interaction.reading import lists
from research.maker_workflows.interaction.slates import independent
from research.maker_workflows.interaction.token_index import DOCS

from .workload import OUT


def panels(source, notes, replace=None):
    keys = list(notes)
    result = {}
    for q, records in source.items():
        lanes = []
        for item in records:
            semantic = (
                item["semantic"] if replace is None else [keys[i] for i in replace[str(item["id"])]]
            )
            lanes.append(
                independent(combine(item["context"], semantic, item["word"]), notes, limit=120)
            )
        heads = weave(*lanes[:2])
        opening = independent(heads, notes, limit=12)
        continuations = [
            independent(opening + k, notes, limit=132)[len(opening) :] for k in lanes[2:]
        ]
        merged = weave(*continuations)
        if len(merged) < 24:
            merged.extend(heads)
        result[q] = independent(opening + merged, notes, limit=24)
    return result


def replay(ranks):
    source = read(OUT / "fixed.json")
    notes = read(DOCS)
    initial = panels(source, notes)
    previous = lists()["static"]
    check(initial == previous and len(initial) == 96, "Cannot reproduce the old hybrid")
    # Read the target map on the evaluation side only.
    gold = items()["pairs"]
    summary = {}
    for name, indices in ranks.items():
        offered = panels(source, notes, indices)
        if name == "numpy":
            check(offered == previous, "Changed reference")
        stats = {}
        for k in (8, 24):
            changes = []
            original = 0
            overlaps = []
            same = 0
            for q, prior in previous.items():
                target = set(gold[q[4:]]["keys"])
                a, b = prior[:k], offered[q][:k]
                left, right = target <= set(a), target <= set(b)
                original += int(left)
                changes.append(int(right) - int(left))
                overlaps.append(len(set(a) & set(b)) / k)
                same += int(a == b)
            stats[str(k)] = dict(
                initial=original,
                found=original + sum(changes),
                wins=changes.count(1),
                losses=changes.count(-1),
                same=same,
                overlap=mean(overlaps),
            )
        summary[name] = stats
    return summary


if __name__ == "__main__":
    ref = panels(read(OUT / "fixed.json"), read(DOCS))
    old = lists()["static"]
    check(ref == old and len(ref) == 96, "Incorrect baseline")
    print("Replayed all 24 positions on all 96 development questions.")
