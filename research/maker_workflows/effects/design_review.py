"""A blinded maker can select but may not repair a previously graded draft."""

import csv
import io
import json
from collections import Counter

from research.evidence_loop.holdout import REPORT
from research.evidence_loop.meter import read
from research.evidence_loop.panels import DESIGN
from research.evidence_loop.score import load, paired

from .panel import canonical, sha


def deal(seed, side):
    def mask(*parts):
        return sha(canonical([seed, side, *parts]))[:16]

    data = (REPORT / "design-panel.jsonl").read_bytes()
    if sha(data) != read(REPORT / "design-assignment.json")["sha256"]:
        raise ValueError("Changed answers")
    packets = {}
    for row in map(json.loads, data.splitlines()):
        q = row["id"]
        slots = sorted(row["answers"], key=lambda s: mask(q, s))
        uid = mask(q)
        options = [dict(slot=n, proposal=row["answers"][s]) for n, s in enumerate(slots, 1)]
        packets[uid] = (q, slots, dict(id=uid, request=row["request"], options=options))
    if len(packets) != 18:
        raise ValueError("Incomplete packet")
    return b"".join(canonical(packets[k][2]) + b"\n" for k in sorted(packets)), {
        k: packets[k][:2] for k in sorted(packets)
    }


def choices(mapping, resp):
    table = csv.DictReader(io.StringIO(resp.decode()), delimiter="\t", strict=True)
    if table.fieldnames != ["id", "slot", "ready", "reason"]:
        raise ValueError("Bad selection schema")
    rows = list(table)
    if [r["id"] for r in rows] != list(mapping):
        raise ValueError("Out-of-order decisions")
    assignment = read(REPORT / "design-assignment.json")["cases"]
    options = {
        r["id"]: r["answers"]
        for r in map(json.loads, (REPORT / "design-panel.jsonl").read_bytes().splitlines())
    }
    result = {}
    for row in rows:
        q, slots = mapping[row["id"]]
        if (
            None in row
            or row["slot"] not in ("0", "1", "2", "3")
            or row["ready"] not in ("0", "1")
            or not row["reason"]
            or not 6 <= len(row["reason"].split()) <= 26
        ):
            raise ValueError("Incomplete selection")
        slot = int(row["slot"])
        if slot == 0:
            if any(options[q].values()) or row["ready"] != "0":
                raise ValueError("An available draft must be ranked")
            result[q] = (None, False)
        else:
            code = slots[slot - 1]
            if not options[q][code]:
                raise ValueError("Selected an unavailable draft")
            result[q] = (assignment[q][code], row["ready"] == "1")
    return result


def grade(selected, reader):
    labels = load(REPORT, "design", reader)
    counts = Counter()
    cases = {}
    if any(arm.keys() != selected.keys() for arm in labels.values()):
        raise ValueError("Missing design")
    for q, (arm, ready) in selected.items():
        valid = bool(arm and labels[arm][q]["scores"]["legal"])
        passes = bool(arm and labels[arm][q]["scores"]["passed"])
        flags = dict(
            ready=ready,
            legal=ready and valid,
            illegal=ready and not valid,
            passed=ready and passes,
            forced_legal=valid,
            forced_passed=passes,
            possible=any(labels[a][q]["scores"]["passed"] for a in DESIGN),
        )
        cases[q] = dict(choice=arm, **flags)
        counts.update(flags)
    compare = {
        a: paired(
            {q: t["scores"]["passed"] for q, t in labels[a].items()},
            {q: t["passed"] for q, t in cases.items()},
        )
        for a in DESIGN
    }
    return dict(
        counts=dict(counts),
        cases=cases,
        paired=compare,
        choices=dict(Counter(r["choice"] or "none" for r in cases.values())),
    )
