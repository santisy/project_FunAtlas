"""Check all visible Sky Post decisions against their announced outcomes. No game internals."""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from itertools import batched

from ..common import WORK, check, digest, fingerprint, read, save
from .checks import Amount, Observation, Rule, inspect
from .examples import quantity

LAB = WORK / "lab"
BUILD = "5cfd953afd4670a8f9dc3a8443b1ff43b9fc9dced01d18929a14e69433c160bb"
STEPS = (3, 3, 2, 3, 3, 3)
UNITS = dict(distance="km", fuel="fuel", left="flights")
FIELDS = dict(
    flight=("distance", "fuel", "left", "posted-km", "posted-fuel"),
    gift=("distance", "fuel", "left"),
    receipt=("delivered",),
)


def limits(event):
    return [
        Rule(
            name=event + "-" + field,
            event=event,
            text="Compare the observed " + field + " with the posted or required amount.",
            expect=dict(field=field, op="eq", value={"given": "expected-" + field}),
        )
        for field in FIELDS[event]
    ]


def controls(tree, path):
    return [(path + str(i), item) for i, item in enumerate(tree[path]["menu"], start=1)]


def structure(data):
    nodes, opening = data["nodes"], data["opening"]
    check(data["build"] == BUILD and opening in (5, 6), "Unexpected build")
    check(data["viewport"] == [1366, 990] and data["browser"], "Missing browser")
    check(nodes[""]["menu"][0]["label"].startswith(f"Express. Fly {opening} km"), "Bad opening")
    check([nodes[""][k] for k in UNITS] == [0, 4, 5], "Unexpected start")
    prefixes = {""}
    leaves = 0
    for path, state in nodes.items():
        check(all(type(state[k]) is int for k in UNITS), "Missing counter")
        check(all(c.isdigit() for c in path) and len(path) <= len(STEPS), "Unexpected depth")
        if len(path) == len(STEPS):
            check(state["result"] in {"short", "delivered"} and not state["menu"], "No receipt")
            leaves += 1
        else:
            check(state["result"] is None and len(state["menu"]) == STEPS[len(path)], "Bad menu")
            for next_path, button in controls(nodes, path):
                check(
                    not button["disabled"] and button["text"] and button["label"], "Closed control"
                )
                prefixes.add(next_path)
    check(prefixes == set(nodes), "Path gap")
    check(data["replays"] == leaves, "Replay count")
    check(data["repeats"] + len(nodes) == leaves * (len(STEPS) + 1), "Prefix count")


def amounts(**values):
    return {name: quantity(value, UNITS[name]) for name, value in values.items()}


def expected(before, card, gift):
    d, f, left = (before[k] for k in UNITS)
    if gift:
        check(card["label"].startswith("Add "), "Expected the hand choice")
        return amounts(distance=d, fuel=f, left=left)
    prediction = re.search(r"Reach (\d+) km with (\d+) fuel\b", card["label"])
    visible = card["text"].replace("−", "-")
    move = re.search(r"([+-]?\d+) km ([+-]?\d+) fuel\b", visible)
    check(prediction and move, "Unrecognized distance or fuel preview")
    gain, fuel = map(int, move.groups())
    distance, balance = map(int, prediction.groups())
    return {
        **amounts(distance=distance, fuel=balance, left=left - 1),
        "posted-km": quantity(d + gain, "km"),
        "posted-fuel": quantity(f + fuel, "fuel"),
    }


def observations(data):
    tree = data["nodes"]
    for p, source in sorted(tree.items()):
        if source["result"]:
            yield Observation(
                case="receipt-" + p,
                event="receipt",
                given={"expected-delivered": source["distance"] >= 22},
                candidate={"delivered": source["result"] == "delivered"},
            )
        for child, button in controls(tree, p):
            target = tree[child]
            gift = len(p) == 2
            event = "gift" if gift else "flight"
            predicted = expected(source, button, gift)
            measured = amounts(**{k: target[k] for k in UNITS})
            if not gift:
                measured["posted-km"] = measured["distance"]
                measured["posted-fuel"] = measured["fuel"]
            yield Observation(
                case=event + "-" + child,
                event=event,
                given={"expected-" + k: v for k, v in predicted.items()},
                candidate=measured,
            )


def diagnostics(row, rule):
    """Corrupt one stored field in memory. Never count a synthetic fault as a game finding."""
    k = rule.expect.field
    before = row.candidate[k]
    corrupt = row.model_copy(deep=True)
    if isinstance(before, Amount):
        corrupt.candidate[k] = Amount(value=before.value + 1, unit=before.unit)
    else:
        corrupt.candidate[k] = not before
    missing = row.model_copy(deep=True)
    del missing.candidate[k]
    return inspect([rule], [corrupt]).status, inspect([rule], [missing]).status


def measure(data):
    structure(data)
    groups = defaultdict(list)
    for row in observations(data):
        groups[row.event].append(row)
    results = {}
    probes = Counter()
    for event, rows in groups.items():
        rules = limits(event)
        for batch in batched(rows, 96):
            result = inspect(rules, list(batch))
            for rule, r in zip(rules, result.rules, strict=True):
                check(r.triggered == len(batch), "A covered event did not trigger")
                stats = results.setdefault(
                    r.name, dict(checked=0, breached=0, unknown=0, example=None)
                )
                stats["checked"] += r.triggered
                stats["unknown"] += len(r.inconclusive)
                stats["breached"] += sum(
                    n for label, n in r.outcomes.items() if label.endswith("violated")
                )
                if r.example and not stats["example"]:
                    stats["example"] = r.example.model_dump()
                if r.status == "within_sample":
                    for row in batch:
                        damaged, incomplete = diagnostics(row, rule)
                        probes["evaluated"] += 1
                        probes["breach"] += damaged == "breach"
                        probes["incomplete"] += incomplete == "incomplete"
    return dict(
        build=data["build"],
        opening=data["opening"],
        browser=data["browser"],
        viewport=data["viewport"],
        histories=data["replays"],
        prefix_rechecks=data["repeats"],
        prefixes=len(data["nodes"]),
        events={e: len(rows) for e, rows in groups.items()},
        deliverable=sum(r.candidate["delivered"] for r in groups["receipt"]),
        checks=results,
        diagnostic=dict(probes),
        trace_digest=digest(data),
    )


if __name__ == "__main__":
    results = []
    for opening in [5, 6]:
        tape = LAB / f"sky-{opening}.json"
        entry = measure(read(tape))
        entry["file"] = fingerprint(tape)
        print(entry, flush=True)
        results.append(entry)
    save(LAB / "browser.json", results)
