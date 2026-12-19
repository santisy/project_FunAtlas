"""Quadratic reference for complete trees. Use original units and physically drop each option."""

from __future__ import annotations

from dataclasses import dataclass

from ..secondary import digest, require


@dataclass(frozen=True)
class Ending:
    path: tuple[str, ...]
    won: bool
    values: dict[str, int]


def scored(ending, objectives):
    numbers = []
    for m in objectives:
        raw = ending.values[m["field"]]
        if m.get("target"):
            cap = m["target"]["value"]
            if (m["prefer"] == "larger" and raw > cap) or (m["prefer"] == "smaller" and raw < cap):
                raw = cap
        numbers.append(raw)
    return tuple(numbers)


def dominates(a, b, objectives):
    """At least as good in each declared direction with at least one strict inequality."""
    if a == b:
        return False
    for left, right, spec in zip(a, b, objectives, strict=True):
        if left < right if spec["prefer"] == "larger" else left > right:
            return False
    return True


def reference(menu, lines, include, objectives):
    """lines maps each action to all terminal paths reachable after that action."""
    require(menu and set(menu) == set(lines) and all(lines.values()), "Incomplete reference")
    endings = {k: {e.path: e for e in lines[k] if e.won or include == "all"} for k in menu}
    vectors = {k: {scored(e, objectives) for e in v.values()} for k, v in endings.items()}
    universe = set().union(*vectors.values())
    best = {x for x in universe if not any(dominates(y, x, objectives) for y in universe)}
    live = [k for k in menu if vectors[k]]
    cover = [k for k in live if not best.difference(vectors[k])]
    options = {}
    for k in menu:
        others = set().union(*(vectors[v] for v in menu if v != k))
        won = sum(e.won for e in lines[k])
        options[k] = dict(
            reached=won,
            missed=len(lines[k]) - won,
            eligible=len(endings[k]),
            distinct=len(vectors[k]),
            efficient=len(best.intersection(vectors[k])),
            lost_if_removed=len(best.difference(others)),
        )
    if len(menu) == 1:
        label = "single_action"
    elif len(live) < 2:
        label = "one_eligible" if live else "no_eligible"
    elif len({frozenset(vectors[k]) for k in live}) == 1:
        label = "same_outcomes"
    elif not cover:
        label = "split"
    elif set(cover) == set(live):
        label = "same_frontier"
    else:
        label = "partial_cover"
    return (
        dict(
            status=label,
            distinct=len(universe),
            efficient=len(best),
            cover_all=sorted(cover),
            exclusive=sorted(k for k in menu if options[k]["lost_if_removed"]),
            options=options,
        ),
        best,
        vectors,
        endings,
    )


def verify(result, query, menu, lines):
    """Check the complete report, including examples of lost and unavailable outcomes."""
    require(
        result["request"] == query and result["next_check"] is result["missing"] is None,
        "Unexpected request or unmeasured fields",
    )
    body = {k: v for k, v in result.items() if k not in ("receipt", "guidance")}
    require(digest(["consequences-v1", body]) == result["receipt"], "Broken comparison receipt")
    metrics = query["objectives"]
    audit, best, values, eligible = reference(menu, lines, query["include"], metrics)
    details = audit.pop("options")
    require(all(result[k] == v for k, v in audit.items()), "Unexpected classification")
    require([x["action"] for x in result["options"]] == sorted(menu), "Lost or duplicate option")
    proofs = 0
    for row in result["options"]:
        a = row["action"]
        require(all(row[k] == v for k, v in details[a].items()), "Removal or option count")
        for flag, field in ((True, "success_path"), (False, "failure_path")):
            candidates = [e.path for e in lines[a] if e.won == flag]
            example = min(candidates, key=lambda p: (len(p), p), default=None)
            require(row[field] == (list(example) if example else None), "Goal witness mismatch")
            proofs += int(bool(candidates))
        for key in ("example", "unavailable"):
            shown = row[key]
            attainable = best & values[a] or values[a]
            possibilities = attainable if key == "example" else best - values[a]
            if not possibilities:
                require(shown is None, "Unexpected example")
                continue
            require(shown is not None, "Missing witness")
            path = tuple(shown["path"])
            owner = path[len(query["focus"])]
            require((owner == a) == (key == "example"), "Wrong witness branch")
            require(path in eligible[owner], "Unknown or ineligible path")
            ending = eligible[owner][path]
            score = scored(ending, metrics)
            require(score in possibilities, "Incorrect witness")
            owners = sorted(k for k in menu if score in values[k])
            require(shown["available_after"] == owners, "Ownership mistake")
            if key == "example" and row["lost_if_removed"]:
                require(owners == [a], "Not an exclusive example")
            require(ending.won == shown["reached_goal"], "Winning label")
            expected = {
                m["field"]: dict(value=ending.values[m["field"]], unit=m["unit"]) for m in metrics
            }
            adjusted = {
                m["field"]: dict(value=v, unit=m["unit"])
                for v, m in zip(score, metrics, strict=True)
            }
            require(expected == shown["actual"] and adjusted == shown["counted"], "Witness amounts")
            proofs += 1
    return proofs
