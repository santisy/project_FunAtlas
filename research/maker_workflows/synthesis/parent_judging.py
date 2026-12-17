"""Blind comparison of the underlying selected passage and a separate view with context."""

import argparse
from collections import Counter, defaultdict
from math import ceil
from random import Random

from .cohort import fingerprint, immutable, read, require
from .paired_plan import requests
from .parent_check import CHECK, OUT, recover, send, shortlist
from .transfer_clients import read_table, write


def packets(chosen, excerpts):
    tasks = requests(review=True)
    editions = defaultdict(dict)
    for q, k in chosen:
        for label in ("center", "wide"):
            passage = excerpts[k][label]["text"]
            editions[q, k].setdefault(passage, []).append(label)
    jobs = {}
    total = sum(len(m) for m in editions.values())
    for reader in ("one", "two"):
        rng = Random(fingerprint([reader, "original-context", sorted(chosen)]))
        n = ceil(len(editions) / 60)
        order = list(editions)
        rng.shuffle(order)
        for i in range(n):
            jobs_by_side = defaultdict(list)
            for j, (q, k) in enumerate(order[i::n]):
                variants = list(editions[q, k].items())
                rng.shuffle(variants)
                for ix, (passage, labels) in enumerate(variants):
                    jobs_by_side[(ix + j) % 2].append((q, k, passage, labels))
            for side, items in jobs_by_side.items():
                rng.shuffle(items)
                folder = OUT / "grade" / f"{reader}{i * 2 + side + 1:02}"
                ids = {}
                groups = {}
                for j, (q, k, text, labels) in enumerate(items, 1):
                    t = tasks[q]
                    slot = f"z{j:02}"
                    ids[slot] = [q, k, labels]
                    row = groups.setdefault(
                        q,
                        dict(
                            question=t["question"],
                            criterion=t["criterion"],
                            kind=t["kind"],
                            reports={},
                        ),
                    )
                    row["reports"][slot] = text
                immutable(folder / "panel.json", list(groups.values()))
                write(folder / "instructions.txt", CHECK)
                jobs[folder.name] = [reader, ids]
    require(sum(len(ids) for _, ids in jobs.values()) == total * 2, "Review assignment changed")
    immutable(OUT / "assignments.json", jobs)
    print("Candidates", len(chosen), "different presentations", total)
    print("Reader packets", {k: len(ids) for k, (_, ids) in jobs.items()})
    return jobs


def collect(jobs):
    results = defaultdict(dict)
    for name, (reader, ids) in jobs.items():
        for row in read_table(OUT / "grade" / name / "grades.tsv", ["id", "grade", "reason"], ids):
            q, k, labels = ids[row["id"]]
            require(
                row["grade"] in ("D", "P", "N") and 3 <= len(row["reason"].split()) <= 18,
                "Invalid grade",
            )
            record = results[q].setdefault(k, {})
            for label in labels:
                votes = record.setdefault(label, {})
                require(reader not in votes, "Repeated grade")
                votes[reader] = row["grade"]
    immutable(OUT / "grades.json", results)
    return results


def audit(status, kept, excerpts, results):
    from .cohort import ROOT

    old = read(ROOT / "coverage/grades.json")
    require({(q, k) for q, r in results.items() for k in r} == set(kept), "Missing read")
    rows = defaultdict(list)
    for q, items in status.items():
        for k, route in items.items():
            signals = {}
            if (q, k) in kept:
                for label in ("center", "wide"):
                    marks = results[q][k][label]
                    require(set(marks) == {"one", "two"}, "Missing reading")
                    signals[label] = "".join(marks[r] for r in ("one", "two"))
                if route == "center":
                    require(
                        signals["center"] == signals["wide"],
                        "An identical presentation was graded twice",
                    )
            same = k in excerpts
            rows[q].append(
                dict(
                    path=route,
                    original="".join(old[q][k][r]["grade"] for r in ("one", "two")),
                    shortlisted=(q, k) in kept,
                    votes=signals,
                    language=excerpts[k]["wide"]["language"] if same else None,
                )
            )
    # No archive identifiers, names, text, reasons or links to a player's review in released rows.
    for q in rows:
        rows[q].sort(key=fingerprint)
    for label in ("center", "wide"):
        print(
            label,
            Counter(
                row["votes"][label] for items in rows.values() for row in items if row["votes"]
            ),
        )
    immutable(OUT / "summary.json", dict(rows=rows, documents=len(excerpts)))
    print(
        "Matched direct",
        Counter(
            (r["original"], r["votes"].get("center"), r["votes"].get("wide"))
            for items in rows.values()
            for r in items
            if "DD" in [r["original"], *r["votes"].values()]
        ),
    )


def main(score):
    status, excerpts = recover()
    candidates = shortlist(send(status, excerpts))
    layout = packets(candidates, excerpts)
    if score:
        audit(status, candidates, excerpts, collect(layout))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--score", action="store_true")
    main(p.parse_args().score)
