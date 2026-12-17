"""Blind exact repeats and order reversals of all first practical assessments."""

from __future__ import annotations

import argparse
from pathlib import Path

from research.maker_workflows.architecture import commit
from research.maker_workflows.architecture.common import check, digest, fingerprint, read, save
from research.maker_workflows.architecture.envelopes import collect, issue
from research.maker_workflows.architecture.packet import root
from research.maker_workflows.architecture.requests import HOME
from research.maker_workflows.architecture.role_audit import packet
from research.maker_workflows.architecture.roles import PREFERENCE, RANK_FIELDS

LAB = Path(".cache/work/verdict")
HERE = Path("research/maker_workflows/verdict")
REG = LAB / "order-lock.json"
FIRST = HOME / "left-practical.json"


def materials():
    files = [HERE / f for f in ("order.py", "consistency.md", "stability.py")]
    return dict(study=commit.verify(), files={str(f): fingerprint(f) for f in files})


def verify():
    check(materials() == read(REG), "Order test changed")
    return fingerprint(REG)


def reverse_opts(row):
    return dict(
        row, options=dict(zip(row["options"], reversed(row["options"].values()), strict=True))
    )


def setup():
    seed = verify()
    jobs = read(FIRST)
    records = read(HOME / "left-options.json")
    check(sum(map(len, jobs.values())) == len(records) == 300, "Missing design requests")
    for method in ("repeat", "reverse"):
        table = {}
        for origin, links in jobs.items():
            job = read(root(origin) / "input/job.json")
            entries = job["items"]
            check(job["brief"] == PREFERENCE and job["format"] == RANK_FIELDS, "Unexpected rubric")
            for row in entries:
                q, h = links[row["id"]]
                check(row == dict(id=row["id"], **records[q][h]["public"]), "Unexpected display")
            if method == "reverse":
                entries = [reverse_opts(x) for x in entries]
            ticket = issue((seed, method, origin), entries, PREFERENCE, RANK_FIELDS)
            check(ticket != origin, "Reused packet")
            table[ticket] = dict(origin=origin, items=links)
        save(LAB / (method + ".json"), table)
        print(method, len(table), digest(table))


def reconstruct(method):
    cards = read(HOME / "left-options.json")
    deliveries = {}
    audits = {}
    for ticket, entry in read(LAB / (method + ".json")).items():
        audits[ticket] = packet("left-practical", ticket)
        grades = collect(ticket)
        previous = read(root(entry["origin"]) / "input/job.json")
        current = read(root(ticket) / "input/job.json")
        if method == "reverse":
            previous["items"] = [reverse_opts(r) for r in previous["items"]]
        check(current == previous, "Job mismatch")
        for key, (q, h) in entry["items"].items():
            groups = cards[q][h]["groups"]
            if method == "reverse":
                groups = groups[::-1]
            check(q not in deliveries, "Repeated grade")
            deliveries[q] = {
                a: {name: int(grades[key][name][i]) for name in ("rank", "legal", "test")}
                for i, group in enumerate(groups)
                for a in group
            }
    check(set(deliveries) == set(cards), "Incomplete delivery")
    save(LAB / (method + "-checks.json"), audits)
    save(LAB / (method + "-grades.json"), deliveries)
    return deliveries


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("stage", choices=["register", "setup", "check"])
    a = p.parse_args()
    if a.stage == "register":
        check(not FIRST.exists(), "Too late for this diagnostic")
        save(REG, materials())
        print(verify())
    elif a.stage == "setup":
        setup()
    else:
        print(verify())
