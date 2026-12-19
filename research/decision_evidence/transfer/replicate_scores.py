"""Report replication, scope failures and secondary role checks, including disputed readings."""

from __future__ import annotations

from collections import Counter
from itertools import product

from ..common import check, digest, read, seal
from ..reading import grades
from .full import ALL
from .labels import KEY
from .replication import ITEMS, MARKS, METHODS, PREDICTIONS
from .scores import confusion


def truth():
    votes = grades(MARKS, 180, {"".join(p) for p in product("SCOX", repeat=3)})
    seal("v05-humanlike-reader", labels=digest(votes))
    return {f"v{i:03d}": [KEY[c] for c in marks] for i, (marks, _) in votes.items()}


def case_scores(rows):
    def counts(labels, method):
        entries = [
            (a, b) for r in rows for a, b in zip(r[labels], r[method], strict=True) if a != "absent"
        ]
        stats = confusion([a for a, _ in entries], [b for _, b in entries])
        stats["titles"] = sum(
            r[labels] == r[method] and "absent" not in r["expected"] for r in rows
        )
        return stats

    return dict(
        titles=len(rows),
        labels=dict(Counter(x for r in rows for x in r["expected"])),
        agreement=counts("expected", "writer"),
        methods={m: counts("expected", m) for m in METHODS},
        author={m: counts("writer", m) for m in METHODS},
    )


def bad_conflict(row, method):
    return any(
        y == "open" and guess == "conflict"
        for y, guess in zip(row["expected"], row[method], strict=True)
    )


def evaluate():
    records, table, votes, docs = read(ITEMS), read(PREDICTIONS), truth(), read(ALL)
    check(set(records) == set(table) == set(votes), "Incomplete assignments")
    cases = {}
    for q, r in records.items():
        note = docs[r["key"]]
        check(
            all(
                (code == "absent") == (not entry["claim"])
                for code, entry in zip(votes[q], r["entries"], strict=True)
            ),
            "Missing claim label",
        )
        cases[q] = dict(
            role=note["role"],
            app=note["app"],
            expected=votes[q],
            writer=[e["intended"] if e["claim"] else "absent" for e in r["entries"]],
            **table[q],
        )
    summary = {
        g: case_scores([r for r in cases.values() if r["role"] == g])
        for g in ("developer", "rule", "player")
    }
    a, b = [], []
    for q, r in cases.items():
        if r["role"] != "developer":
            continue
        a.append(
            dict(
                id=q,
                cluster=r["app"],
                previous=r["expected"] == r["direct"],
                candidate=r["expected"] == r["scope"],
            )
        )
        b.append(
            dict(
                id=q,
                cluster=r["app"],
                previous=not bad_conflict(r, "scope"),
                candidate=not bad_conflict(r, "coexist"),
            )
        )
    return cases, summary, a, b


if __name__ == "__main__":
    _, groups, _, _ = evaluate()
    for role, g in groups.items():
        print(role, g["labels"])
        for m, v in g["methods"].items():
            print(
                m,
                v["titles"],
                v["correct"],
                v["n"],
                v["false_approvals"],
                v["open_conflict"],
                "writer",
                g["author"][m]["correct"],
            )
