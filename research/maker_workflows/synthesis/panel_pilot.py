"""Apply the previous reader contract with the disclosure of 32 visible records."""

import argparse
import asyncio
import csv
from random import Random

from . import judging, maker
from .cohort import ROOT, fingerprint, immutable, read, require
from .confirmation_run import CLIENTS, PUBLIC, questions
from .panel_probe import verify_choices

PANEL = ROOT / "panel/pilot"
WRITER = PANEL / "writer"
BRIEF = maker.PROMPT.replace("up to eight", "up to 32")
REVIEW = PANEL / "review"


def packets():
    data = read(PANEL / "stdio.json")
    tasks = questions()
    old = read(PUBLIC / "after-scope.json")
    require(len(data) == len(tasks) == 72 and len(old) == 72, "Missing requests")
    order = list(tasks)
    Random(fingerprint(order)).shuffle(order)
    result = {}
    for i in range(6):
        folder = WRITER / f"group{i + 1}"
        rows = []
        mapping = {}
        for j, q in enumerate(order[i::6], 1):
            req = data[q]["request"]
            require(
                req == dict(query=tasks[q]["question"], genre=tasks[q]["genre"]),
                "Incorrect panel request",
            )
            key = f"p{j:02}"
            items = data[q]["entries"]
            require(len(items) == 32, "Unexpected budget")
            rows.append(
                dict(
                    id=key,
                    genre=tasks[q]["genre"],
                    question=tasks[q]["question"],
                    reports={str(x): r for x, r in enumerate(items, 1)},
                )
            )
            mapping[key] = q
        immutable(folder / "panel.json", rows)
        instructions = folder / "brief.txt"
        if not instructions.exists():
            instructions.write_text(BRIEF + "\n", encoding="utf8")
        require(instructions.read_text() == BRIEF + "\n", "Unexpected instructions")
        result[folder] = mapping
        print(folder.name, len(rows), fingerprint(rows))
    return result


def collect():
    data = read(PANEL / "stdio.json")
    choices = {}
    visible = {}
    for folder, ids in packets().items():
        with (folder / "answers.tsv").open(encoding="utf8", newline="") as f:
            stream = csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE)
            result = list(stream)
            require(
                stream.fieldnames == ["id", "cite", "missing", "hypothesis", "test"],
                folder.name + " fields",
            )
        require(
            len(result) == len(ids) and set(ids) == {r["id"] for r in result}, folder.name + " IDs"
        )
        for row in result:
            q = ids[row["id"]]
            require(
                None not in row and all(s and s.isprintable() for s in row.values()),
                q + " malformed row",
            )
            numbers = row["cite"].split(",") if row["cite"] != "-" else []
            require(
                len(set(numbers)) == len(numbers) <= 2
                and set(numbers) <= {str(i) for i in range(1, 33)},
                q + " bad references",
            )
            choices[q] = numbers
            parts = {
                k: None if row[k] == "-" else row[k] for k in ("missing", "hypothesis", "test")
            }
            require(sum(len(v.split()) for v in parts.values() if v) <= 95, q + " word count")
            require(numbers or not any(parts.values()), q + " content without evidence")
            records = [data[q]["entries"][int(i) - 1] for i in numbers]
            visible[q] = dict(observations=records, **parts) if records else None
    immutable(WRITER / "selected.json", choices)
    immutable(WRITER / "observed.json", visible)
    return choices, visible


def readout(review):
    t = questions(review=True)
    choices, answers = collect()
    historical = read(CLIENTS / "visible.json")
    for q in read(PUBLIC / "failed.json"):
        require(not historical["A"][q] and not historical["E"][q], "Failure handling changed")
        answers[q] = None
    methods = {"A": historical["A"], "E": historical["E"], "P": answers}
    if not review:
        asyncio.run(verify_choices(PANEL, questions(), choices))
        judging.issue(REVIEW, t, methods, 2)
        return
    scores = judging.align(REVIEW, t, methods, 2)
    result = {}
    for name, kinds in (
        ("personal", ("action", "reaction")),
        ("combined", ("synthesis", "contrast")),
    ):
        ids = [q for q in t if t[q]["kind"] in kinds]
        summary = judging.summarize(scores, ids)
        print(name, summary)
        outside = [q for q in ids if answers[q] and any(int(i) > 8 for i in choices[q])]
        result[name] = dict(
            counts=summary,
            cited_beyond_eight=outside,
            paired={
                k + "P": {
                    f: judging.pairs(scores[k], scores["P"], ids, f)
                    for f in ("complete", "useful", "flag")
                }
                for k in ("A", "E")
            },
        )
    immutable(REVIEW / "summary.json", result)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("task", choices=("write", "read", "score"))
    args = ap.parse_args()
    if args.task == "write":
        packets()
    else:
        readout(args.task == "score")
