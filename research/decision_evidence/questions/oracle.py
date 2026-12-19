"""Independent check using terminal enumeration and bit masks of compatible replies."""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from itertools import combinations, permutations

from ..secondary import digest, require

STOP = "*"
KEYS = ("distance", "fuel", "left")


def enumerate_chart(raw, seed):
    """Read the archived table directly. Do not call the study converter or path solver."""
    sky = raw["skies"][seed]
    actions = {}
    for key, node in sky.items():
        actions[key] = [
            ("add-" if len(key) == 2 else "")
            + "-".join(raw["cards"][index]["name"].lower().split())
            for index in node["cards"]
        ]
    leaves = {key for key, v in sky.items() if not v["cards"] and v["km"] >= 22}
    samples = {}
    for key, offered in actions.items():
        if not offered:
            continue
        point = sky[key]
        wins = {offered[int(p[len(key)])] for p in leaves if p.startswith(key)}
        path = tuple(actions[key[:i]][int(next_index)] for i, next_index in enumerate(key))

        def num(code):
            return "".join(str(int(c) + 1) for c in code)

        samples[num(key)] = dict(
            menu=sorted(offered),
            preserves=sorted(wins),
            history=path,
            values=dict(
                distance=point["km"], fuel=point["fuel"], left=(5, 4, 3, 3, 2, 1)[len(key)]
            ),
        )
    return {p: samples[p] for p in sorted(samples, key=lambda p: (len(p), p))}


def oracle(values, valid, fields):
    """Return optimal counts and a lookup table. A negative terminal answer is also a bit."""
    outputs = [row or {STOP} for row in valid]
    letters = sorted(set().union(*outputs))
    masks = [
        sum(1 << j for j, name in enumerate(letters) if name in choices) for choices in outputs
    ]
    cells = {k: defaultdict(int) for k in fields}
    compatible = [0] * len(letters)
    for i, row in enumerate(values):
        for k in fields:
            cells[k][row[k]] |= 1 << i
        for j in range(len(letters)):
            if masks[i] & (1 << j):
                compatible[j] |= 1 << i

    def cheapest(positions, options):
        common = tuple(
            a for a, v in zip(letters, compatible, strict=True) if positions & v == positions
        )
        if common:
            return (-positions.bit_count(), 0, 0, ""), {positions: ((), common)}
        candidates = [((0, 0, 0, ""), {positions: ((), ())})]
        for k in options:
            fragments = [positions & v for v in cells[k].values() if positions & v]
            if len(fragments) <= 1:
                continue
            children = [cheapest(keep, options - {k}) for keep in fragments]
            score = (
                sum(s[0] for s, _ in children),
                positions.bit_count() + sum(s[1] for s, _ in children),
                1 + max(s[2] for s, _ in children),
                k,
            )
            look = {
                i: ((k, *qs), answers)
                for _, table in children
                for i, (qs, answers) in table.items()
            }
            candidates.append((score, look))
        return min(candidates, key=lambda p: p[0])

    optimum, partitions = cheapest((1 << len(values)) - 1, set(fields))
    by_row = {}
    for mask, result in partitions.items():
        while mask:
            low = mask & -mask
            by_row[low.bit_length() - 1] = result
            mask -= low
    return optimum, by_row


def fixed(rows, fields):
    """Enumerate answers using a fourth possible response for already lost positions."""
    labels = defaultdict(list)
    for p, r in rows.items():
        labels[tuple(r["menu"]), tuple(r["values"][f] for f in fields)].append(p)
    out = Counter()
    exact = 0
    by_row = {}
    for group in labels.values():
        choices = [set(rows[p]["preserves"]) or {STOP} for p in group]
        universal = set.intersection(*choices)
        exact += len(group) * (len(set.union(*choices)) == len(universal))
        if universal:
            verdict = "closed" if STOP in universal else "preserve"
        else:
            verdict = "incompatible" if all(STOP not in s for s in choices) else "mixed"
        out[verdict] += len(group)
        for p in group:
            by_row[p] = tuple(sorted(universal))
    return dict(
        groups=len(labels),
        resolved=out["closed"] + out["preserve"],
        exact=exact,
        mixed=out["mixed"],
        incompatible=out["incompatible"],
        closed=out["closed"],
        preserve=out["preserve"],
    ), by_row


def train(rows, fields):
    by_menu = defaultdict(list)
    for p, row in rows.items():
        by_menu[tuple(row["menu"])].append(p)
    plans = {}
    for group in by_menu.values():
        values = [rows[p]["values"] for p in group]
        expected = [set(rows[p]["preserves"]) for p in group]
        _, policies = oracle(values, expected, fields)
        for i, p in enumerate(group):
            plans[p] = policies[i]
    return plans


def verify_training(rows, result, header):
    """Also require agreement on every individual choice, early stop and request for information."""
    require(rows.keys() == result.keys(), "Mismatched nonterminal inputs")
    policy = train(rows, KEYS)
    for p, record in result.items():
        reference = rows[p]
        require(
            all(record[k] == reference[k] for k in ("menu", "preserves", "values")),
            "Raw chart disagreement",
        )
        observed = (STOP,) if record["outcome"] == "closed" else tuple(record["shared"])
        require((tuple(record["ask"]), observed) == policy[p], "Decision plan is not optimal")
    lookup = {}
    for n in range(4):
        for fs in combinations(KEYS, n):
            counts, answers = fixed(rows, fs)
            require(
                counts == header["visible"]["+".join(fs) or "menu"], "Incorrect field comparison"
            )
            lookup[frozenset(fs)] = answers
    for fs in permutations(KEYS):
        depths = []
        for p in rows:
            d = next((n for n in range(4) if lookup[frozenset(fs[:n])][p]), 3)
            depths.append(d)
        require(header["fixed"]["-".join(fs)]["total"] == sum(depths), "Wrong fixed question cost")
    return {
        "adaptive": policy,
        "menu": {p: ((), v) for p, v in lookup[frozenset()].items()},
        "all": {p: (KEYS, v) for p, v in lookup[frozenset(KEYS)].items()},
    }


def transfer(left, policy, right):
    # Match the settled questions and replies directly. Never run the original tree policy.
    out = {}
    for p, row in right.items():
        matches = set()
        for q, old in left.items():
            if old["menu"] != row["menu"]:
                continue
            fields, answer = policy[q]
            if all(old["values"][f] == row["values"][f] for f in fields):
                matches.add(answer)
        require(len(matches) <= 1, "Conflicting policy leaves")
        if not matches:
            out[p] = "unseen"
        else:
            answer = next(iter(matches))
            if not answer:
                out[p] = "withheld"
            elif answer[0] == STOP:
                out[p] = "false_closed" if row["preserves"] else "closed"
            elif answer[0] in row["preserves"]:
                out[p] = "preserved"
            else:
                out[p] = "missed" if row["preserves"] else "impossible"
    return out


def validate(report):
    from .study import REPO, SETTINGS

    charts = json.loads(SETTINGS.read_bytes())["charts"]
    runs = {}
    plans = {}
    for name in charts:
        chapter = name.split("/")
        key = chapter[3] + "-" + chapter[4][-1]
        full = json.loads((REPO / name).read_bytes())
        for w in full["skies"]:
            title = key + "-" + w
            rows = enumerate_chart(full, w)
            runs[title] = rows
            plans[title] = verify_training(
                rows, report["observations"][title], report["tables"][title]
            )
    for r in report["comparisons"]:
        src = r["source"]
        for arm, policy in plans[src].items():
            decisions = transfer(runs[src], policy, runs[r["target"]])
            score = r["scores"][arm]
            stats = Counter(decisions.values())
            require(
                score["counts"] == dict(stats)
                and score["errors"]
                == stats["false_closed"] + stats["missed"] + stats["impossible"],
                "Wrong carried advice",
            )
    return digest({title: len(rows) for title, rows in runs.items()})
