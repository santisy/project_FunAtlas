"""Extract a minimal record set for a named witness in a deterministic game."""

from __future__ import annotations

from .verify import VERSION, Record, Route, difference, establish, need, step, verify


def basis(paths, original: Route, winner: Route, priority: str):
    """Select a shortest list for this fixed pair of routes, counting complete records."""
    chosen = {original, winner}
    if priority == "latest":
        value = step(original, winner)
        chosen.update(p for p in paths if p[:value] == original[:value])
    else:
        need(priority == "fewest", "Unknown priority")
        value = difference(original, winner)
        # Each route covers a chain of prefixes with optimistic cost below the witness.
        # Only maximal such prefixes need representatives. These subtrees are disjoint.
        covers = {}
        internal = set()
        for path in paths:
            count = 0
            for i, label in enumerate(path):
                count += i >= len(original) or label != original[i]
                if count == value:
                    prefix = path[:i]
                    break
            else:
                prefix = path
            covers[prefix] = min(path, covers.get(prefix, path))
            internal.update(prefix[:i] for i in range(len(prefix)))
        for p in covers.keys() - internal:
            if original[: len(p)] != p and winner[: len(p)] != p:
                chosen.add(covers[p])
    return value, [original, winner, *sorted(chosen - {original, winner})]


def create(
    scope, revision, question, head, original, winner, priority, records: dict[Route, Record]
):
    need(
        original in records and winner in records and winner != original,
        "Missing required recordings",
    )
    value, proof = basis(records, original, winner, priority)
    establish(original, winner, priority, value, records.values())
    items = []
    for p in proof:
        r = records[p]
        items.append(
            dict(path=list(p), menus=[list(m) for m in r.menus], won=r.won, artifact=r.artifact)
        )
    out = dict(
        schema=VERSION,
        scope=scope,
        revision=revision,
        question=question,
        head=head,
        priority=priority,
        value=value,
        original=list(original),
        witness=list(winner),
        records=items,
    )
    verify(out)
    return out
