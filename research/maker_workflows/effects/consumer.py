"""Mask the existing study inputs for an evidence-reading test. Never add a record."""

import csv
import io
import json
from collections import Counter

from research.evidence_loop.holdout import REPORT, sample
from research.evidence_loop.meter import read
from research.evidence_loop.relevance import label
from research.evidence_loop.score import paired

from .panel import canonical, sha
from .score_search import FITS

CONDITIONS = ("fixed", "expanded")


def deal(seed):
    cases = sample("maker", public=True)
    all_items = {}
    for i in range(3):
        for line in (REPORT / f"source-panel-{i}.jsonl").read_bytes().splitlines():
            item = json.loads(line)
            if item["id"] in all_items:
                raise ValueError("Duplicate question")
            all_items[item["id"]] = item
    windows = read(REPORT / "windows.json")
    if list(windows) != [r["id"] for r in cases]:
        raise ValueError("Incomplete prior windows")

    def alias(*parts):
        return sha(canonical([seed, *parts]))[:14]

    sides = [{}, {}]
    for i, c in enumerate(sorted(cases, key=lambda r: alias("assign", r["id"]))):
        q = c["id"]
        case = all_items[q]
        if c["question"] != case["question"]:
            raise ValueError("Changed question")
        statements = {r["id"]: r for r in case["items"]}
        for j, arm in enumerate(CONDITIONS):
            side = (i + j) % 2
            k = alias("order", side, q)
            notes = []
            keys = windows[q][arm]["offered"]
            if not 0 < len(keys) <= 24 or len(set(keys)) != len(keys):
                raise ValueError("Invalid source window")
            for n, key in enumerate(keys, 1):
                r = statements[label(q, key)]
                notes.append(dict(slot=n, game=r["game"], statement=r["statement"]))
            sides[side][k] = (q, arm, dict(id=k, question=c["question"], accounts=notes))
    for side in sides:
        if len(side) != len(cases):
            raise ValueError("Mask collision")
        yield (
            b"".join(canonical(side[k][2]) + b"\n" for k in sorted(side)),
            {k: side[k][:2] for k in sorted(side)},
        )


def parse(mapping, raw, windows):
    data = csv.DictReader(io.StringIO(raw.decode()), delimiter="\t", strict=True)
    if data.fieldnames != ["id", "slot", "fit", "reason"]:
        raise ValueError("Unexpected consumer schema")
    rows = list(data)
    if [r["id"] for r in rows] != list(mapping):
        raise ValueError("Missing or misplaced consumer decision")
    selections = {}
    for r in rows:
        q, a = mapping[r["id"]]
        limit = len(windows[q][a]["offered"])
        slot = int(r["slot"])
        if (
            None in r
            or r["fit"] not in FITS
            or (r["fit"] == "none") != (slot == 0)
            or not 0 <= slot <= limit
            or not r["reason"]
            or not 5 <= len(r["reason"].split()) <= 22
        ):
            raise ValueError("Invalid consumer decision")
        selections[q, a] = (slot, r["fit"])
    return selections


def evaluate(windows, votes, first, second):
    def direct(pair):
        if first[pair] == "direct" and pair not in second:
            raise ValueError("Missing secondary direct vote")
        return first[pair] == second.get(pair) == "direct"

    summaries = {}
    if set(votes) != {(q, a) for q in windows for a in CONDITIONS}:
        raise ValueError("Incomplete matched comparison")
    for arm in CONDITIONS:
        counts = Counter()
        by_case = {}
        for q in windows:
            slot, fit = votes[q, arm]
            source = windows[q][arm]
            pool = [(q, label(q, k)) for k in source["offered"]]
            selected = pool[slot - 1] if slot else None
            if len(source["cited"]) > 1:
                raise ValueError("Single-source comparison only")
            if not set(source["cited"]) <= set(source["offered"]):
                raise ValueError("Unknown archived citation")
            writer = any(direct((q, label(q, k))) for k in source["cited"])
            correct = selected is not None and direct(selected)
            record = dict(
                available=any(map(direct, pool)),
                writer=writer,
                maker=correct,
                claimed=fit == "direct" and correct,
                unconfirmed=fit == "direct" and not correct,
                first_direct=selected is not None and first[selected] == "direct",
                useful=selected is not None and first[selected] != "none",
                abstain=fit == "none",
            )
            by_case[q] = dict(slot=slot, fit=fit, **record)
            counts.update(record)
        summaries[arm] = dict(cases=by_case, totals=dict(counts))

    def flags(a, k):
        return {q: r[k] for q, r in summaries[a]["cases"].items()}

    effects = {a: paired(flags(a, "writer"), flags(a, "maker")) for a in CONDITIONS}
    effects["change"] = paired(flags("fixed", "maker"), flags("expanded", "maker"))
    return dict(arms=summaries, comparisons=effects)
