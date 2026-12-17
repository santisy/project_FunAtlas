"""Publish only categorical observations after both sets of masked votes are sealed."""

from __future__ import annotations

import csv
import io
import json
import tempfile
from pathlib import Path

from research.maker_workflows.architecture.common import (
    check,
    digest,
    fingerprint,
    read,
    save_bytes,
)
from research.maker_workflows.architecture.observations import DEST, READERS, groups, validate
from research.maker_workflows.architecture.requests import HOME
from research.maker_workflows.architecture.roles import tables

from . import verify

ROOT = Path(".cache/work/score_card")
OUT = ROOT / "portable"
HERE = Path(__file__).parent


def export():
    analysis = read(DEST / "analysis.json")
    check(analysis["key"] == validate(), "Different primary commitment")
    tasks, _ = tables()
    owners = {
        k: f"B{i:02d}" for i, k in enumerate(sorted({s["author"] for s in tasks.values()}), 1)
    }
    evidence = [read(HOME / f"{who}-evidence-ratings.json") for who in READERS]
    practical = [read(HOME / f"{who}-practical-ratings.json") for who in READERS]
    submitted = read(HOME / "answers.json")
    measures = read(DEST / "metrics.json")
    cohort = {key: group for group, items in groups(tasks).items() for key in items}
    text = io.StringIO(newline="")
    writer = csv.DictWriter(text, fieldnames=verify.COLUMNS, lineterminator="\n")
    writer.writeheader()
    count = 0
    for i, q in enumerate(sorted(tasks, key=lambda q: digest(["public ordering", q])), 1):
        meta = tasks[q]
        group = cohort[q]
        for arm in verify.arms(group):
            presented = bool(meta["question"])
            refs = len(set(submitted[q][arm]["refs"].values())) if presented else 0
            item = dict(
                item=f"Q{i:03d}",
                group=group,
                kind=meta["kind"],
                genre=meta["genre"],
                block=owners[meta["author"]],
                arm=arm,
                refs=str(refs),
            )
            for j in range(2):
                ev = evidence[j][q][arm] if presented else {}
                pr = practical[j][q][arm] if group == "practical" else {}
                for field in verify.RATINGS:
                    item[field + str(j + 1)] = str(ev.get(field, pr.get(field, "")))
            for check_name in verify.EXPOSURE:
                item[check_name] = (
                    str(int(measures[q][arm][check_name])) if group == "pairs" else ""
                )
            check(verify.decode(item) == measures[q][arm], "Individual grade disagrees")
            writer.writerow(item)
            count += 1
    check(count == 4320, "Missing paired grades")
    content = text.getvalue().encode("ascii")
    with tempfile.TemporaryDirectory() as sandbox:
        path = Path(sandbox) / "votes.csv"
        path.write_bytes(content)
        summary = verify.analyze(verify.load_votes(path))
    original = analysis["summary"]
    for key in ("recommend", "primary", "secondary", "passed", "safe"):
        check(summary[key] == original[key], f"Decision mismatch in {key}")
    for group, result in summary["totals"].items():
        check(result == original["results"][group]["all"]["arms"], "Different totals")
    check(summary["comparisons"].keys() == original["contrasts"].keys(), "Different contrasts")
    for key, result in summary["comparisons"].items():
        matched = original["contrasts"][key]
        check(all(matched[k] == v for k, v in result.items()), f"Contrast changed in {key}")
    save_bytes(OUT / "votes.csv", content)
    save_bytes(OUT / "verify.py", (HERE / "verify.py").read_bytes())
    save_bytes(
        OUT / "results.json", (json.dumps(summary, indent=2, sort_keys=True) + "\n").encode()
    )
    print("Reproduced every paired grade and contrast", count, fingerprint(OUT / "votes.csv"))


if __name__ == "__main__":
    export()
