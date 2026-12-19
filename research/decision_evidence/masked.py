"""A second reader sees one masked comparison from each primary writing context."""

from __future__ import annotations

import argparse

from .common import HERE, WORK, check, digest, fingerprint, read, save, seal, sort_key
from .decisions import ANSWERS, COMPARATORS, setup, sides, visible
from .reading import grades

DECISIONS = HERE / "annotations" / "preferences.tsv"
CONTROLS = HERE / "annotations" / "controls.tsv"


def choose(tasks):
    batches = sorted({b["batch"] for b in tasks.values() if b["group"] == "primary"})
    out = []
    for i, batch in enumerate(batches):
        tasks_here = [q for q, t in tasks.items() if t["batch"] == batch]
        choices = [q for q in tasks_here if tasks[q]["status"] == "ok"]
        q = min(choices or tasks_here, key=lambda k: sort_key("second-task", k))
        comparator = COMPARATORS[i % len(COMPARATORS)]
        order = sides(q, comparator, 0, salt="second-reader")
        out.append((q, comparator, order))
    return sorted(out, key=lambda r: sort_key("masked-panel", r[0]))


def questions():
    tasks, _ = setup()
    keys = choose(tasks)
    seal(
        "read-05-pairs",
        program=fingerprint(HERE / "masked.py"),
        sample=digest(keys),
        controls=fingerprint(CONTROLS),
    )
    return tasks, keys


def panel():
    tasks, choices = questions()
    answers = read(ANSWERS)
    result = []
    for q, _, (a, b) in choices:
        row = answers[q]
        result.append(
            {
                "project": tasks[q]["question"],
                "A": visible(row[a]) if row[a] else None,
                "B": visible(row[b]) if row[b] else None,
            }
        )
    save(WORK / "blind" / "maker.json", result)
    seal("read-06-facing", panel=digest(result))
    return result


def verdicts():
    rows = panel()
    choices = questions()[1]
    ratings = grades(DECISIONS, len(rows), ("A", "B", "tie", "missing"))
    seal("read-07-preferences", reviews=digest(ratings))
    judgments = {}
    for i, (q, comparator, order) in enumerate(choices, 1):
        value, reason = ratings[i]
        check((value == "missing") == (None in rows[i - 1].values()), "Reading status mismatch")
        judgments[q] = (comparator, {"A": order[0], "B": order[1]}.get(value, value), reason)
    return judgments


def show(start, end):
    for i, row in enumerate(panel()[start - 1 : end], start):
        print("\n", i, row["project"])
        for side in ("A", "B"):
            if item := row[side]:
                print(side, item["action"], item["reason"], item["test"])
            else:
                print(side, "missing")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("start", type=int, nargs="?", default=0)
    cli.add_argument("end", type=int, nargs="?", default=0)
    args = cli.parse_args()
    if args.start:
        show(args.start, args.end)
    else:
        print("Masked comparison count", len(questions()[1]))
