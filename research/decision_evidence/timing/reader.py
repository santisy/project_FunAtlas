"""Projection of recorded player-facing events for the standalone loss report."""

from __future__ import annotations

from ..secondary import require
from .capture import VARIANTS, board, decode, read_tape


def rows(name):
    observed = read_tape(name)["nodes"]
    out = {}
    for p in sorted(observed, key=lambda p: (-len(p), p)):
        record = observed[p]
        now = board(name, record["board"])
        options = [decode(name, j, c) for j, c in enumerate(record["menu"], 1)]
        wins = int(record["result"] == "Two happy cats!")
        example = p if wins else None
        menu = []
        for idx, item in enumerate(options, 1):
            child = out[p + str(idx)]
            wins += child["wins"]
            example = example or child["example"]
            menu.append(
                dict(
                    food=item.first,
                    miso=item.served[0],
                    nori=item.served[1],
                    helped=list(item.helps),
                )
            )
        out[p] = dict(
            miso=list(now.needed[0]),
            nori=list(now.needed[1]),
            scoop=now.spoon,
            wins=wins,
            example=example,
            options=menu,
            score=sum(now.credit),
        )
    return out


def verify(paths, totals, conflicts):
    expected = totals["closing_move"]
    histogram = {}
    fixes = {}
    seen = set()
    for key, point in paths.items():
        if point["options"] or point["wins"]:
            continue
        step = next(n for n in range(1, 6) if not paths[key[:n]]["wins"])
        p = key[:step]
        seen.add(p)
        n = str(step)
        histogram[n] = histogram.get(n, 0) + 1
        suffix = any(paths[key[: step - 1] + k + key[step:]]["wins"] for k in "1234")
        fixes[n] = fixes.get(n, 0) + int(suffix)
        proof = conflicts[p]
        require(proof["endings"] == 4 ** (5 - step), "Incorrect closure size")
        for member in ("miso", "nori"):
            if proof[member]:
                require(
                    proof[member].startswith(p) and not paths[proof[member]][member],
                    "Unattested recipient",
                )
    require(
        seen == set(conflicts) and histogram == expected and fixes == totals["same_suffix"],
        "Invalid timing readout",
    )
    return sum(histogram.values())


def views(load):
    report = load("timing")["tables"]
    conflicts = load("conflicts")["tables"]
    client = load("mcp-timing")
    require(len(client["calls"]) == 23 and len(client["tools"]) == 13, "Timing client")
    result = {}
    for name in VARIANTS:
        states = rows(name)
        check = report[name]
        evidence = conflicts[name]
        require(verify(states, check, evidence["rows"]) == 994, "Incomplete outcomes")
        result[name] = dict(states=states, counts=check, conflicts=evidence)
    return dict(games=result, client=client)
