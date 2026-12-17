"""Verify field boundaries and receipt chains without trusting aggregate percentages."""

from __future__ import annotations

import json
from collections import Counter

from .commit import verify
from .common import BASE, check, digest, fingerprint, read, save, sha
from .envelopes import collect
from .packet import root
from .packet_reader import validate
from .queue_view import tickets
from .requests import FAMILIES, HOME
from .roles import arms, design, tables

ALLOWED = {
    "natural": {"id", "genre", "request"},
    "controls": {"id", "genre", "sources"},
    "adversarial": {"id", "genre", "category"},
    "plans": {"id", "genre", "question"},
    "quality": {"id", "title", "summary", "statement"},
    "writers": {"id", "genre", "question", "reports"},
    "practical": {"id", "genre", "question", "options"},
    "evidence": {"id", "genre", "question", "response", "basis", "cited"},
}
STAGES = [
    *FAMILIES,
    "plans",
    "writers",
    "left-practical",
    "right-practical",
    "left-evidence",
    "right-evidence",
    "quality",
]


def packet(stage, ticket):
    """Independently recompute hashes of printed row ranges and validated delivery."""
    body = collect(ticket)
    folder = root(ticket)
    spec = read(folder / "input/job.json")
    rows = spec["items"]
    ids = {r["id"] for r in rows}
    fields = [r["name"] for r in spec["format"]]
    check(len(ids) == len(rows), "Repeated ID")
    check(all(set(r) == ALLOWED[stage.split("-")[-1]] for r in rows), "Unexpected input field")
    reconstructed = "\n".join(
        "|".join([k] + [rec[name] for name in fields]) for k, rec in body.items()
    )
    check(validate(spec, reconstructed) == body, "Fresh validation failed")
    events = (folder / "events.log").read_bytes().splitlines()
    seen = set()
    submissions = 0
    for item in events:
        event = json.loads(item)
        verb, *params = event["verb"]
        if verb == "brief":
            output = (
                spec["brief"]
                + "\n"
                + f"Rows {len(rows)}. Output without header. Separate fields with vertical bars in this order.\n"
                + "|".join(["id", *fields])
                + "\n"
            )
        elif verb == "show":
            a, b = map(int, params)
            check(1 <= a <= b <= len(rows), "Out of range")
            seen.update(r["id"] for r in rows[a - 1 : b])
            output = "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows[a - 1 : b])
        elif verb == "submit":
            check(seen == ids, "Submission before reading")
            submissions += 1
            output = fingerprint(folder / "delivery.json") + "\n"
        else:
            raise ValueError("Unexpected action")
        check(sha(output.encode()) == event["result"], "Unequal rendered receipt")
    check(submissions == 1, "Expected one accepted response")
    return dict(
        n=len(rows),
        rounds=len(events),
        input=fingerprint(folder / "input/job.json"),
        output=fingerprint(folder / "delivery.json"),
        visits=fingerprint(folder / "events.log"),
    )


def summary(stages):
    counts = {}
    registry = {}
    for stage in stages:
        n = 0
        group = tickets(stage)
        for ticket in group:
            check(ticket not in registry, "Shared reviewer packet")
            row = packet(stage, ticket)
            n += row["n"]
            registry[ticket] = dict(stage=stage, **row)
        counts[stage] = dict(packets=len(group), items=n)
    return dict(checked=counts, packets=registry, sha256=digest(registry))


def boundary():
    tasks, _ = tables()
    writers = read(HOME / "writers.json")
    panels = read(HOME / "panels.json")
    counts = Counter()
    seen = {}
    for ticket, mapping in writers.items():
        job = read(root(ticket) / "input/job.json")
        rows = {r["id"]: r for r in job["items"]}
        keys = [q for q, _ in mapping.values()]
        check(len(set(keys)) == len(keys), "Repeated treatment")
        check(len({design(tasks[q]) for q in keys}) == 1, "Mixed task types")
        flags = set()
        for code, (q, key) in mapping.items():
            r = panels[q][key]
            check(rows[code] == dict(id=code, **r["public"]), "Unexpected writer projection")
            flags.add(bool(r["public"]["reports"]))
            for a in r["arms"]:
                check((q, a) not in seen, "Duplicate treatment")
                seen[q, a] = ticket
                counts[a] += 1
                if a == "U":
                    check(not r["public"]["reports"], "Contaminated unaided request")
        check(len(flags) == 1, "Evidence in an unaided context")
    check(
        set(seen) == {(q, a) for q, t in tasks.items() if t["question"] for a in arms(t)},
        "Missing treatment",
    )
    for side in ("left", "right"):
        for kind in ("practical", "evidence"):
            table = read(HOME / f"{side}-{kind}.json")
            group = read(HOME / ("support.json" if kind == "evidence" else f"{side}-options.json"))
            for ticket, mapping in table.items():
                job = read(root(ticket) / "input/job.json")
                rows = {r["id"]: r for r in job["items"]}
                keys = [q for q, _ in mapping.values()]
                check(len(keys) == len(set(keys)), "Repeated question before grading")
                for code, (q, key) in mapping.items():
                    public = group[q][key]["public"]
                    check(rows[code] == dict(id=code, **public), "Unexpected reader projection")
    return dict(arms=counts, questions=len(tasks))


if __name__ == "__main__":
    r = dict(lock=verify(), **summary(STAGES), **boundary())
    save(BASE / "analysis/roles.json", r)
    print(r["checked"], r["arms"], r["sha256"])
