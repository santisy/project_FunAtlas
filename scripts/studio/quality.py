"""Evaluate blinded annotation, then derive the serving quarantine without changing first-pass data."""

import argparse
import json
from collections import Counter
from pathlib import Path

from funatlas.studio.catalog import BUNDLE

from .gate import DEV, HOLD, check, heldout
from .release import INFERENCE, RESULTS, dump, replay, sample_audit


def grades(path, expected, *, masked):
    rows = list(map(json.loads, path.read_bytes().splitlines()))
    if [r["id"] for r in rows] != [u["id"] for u in expected]:
        raise ValueError("Unexpected or missing validation items")
    for row, unit in zip(rows, expected, strict=True):
        if (
            row["state"] != ("masked" if masked else unit["state"])
            or row["grade"] not in {"ok", "promise", "meaning", "topic", "partial"}
            or not row["reason"].strip()
        ):
            raise ValueError("Bad validation record")
    return rows


def confusion(rows, states, marks):
    accepted = [r for r in rows if states[r["id"]] == "ok"]
    refused = [r for r in rows if states[r["id"]] != "ok"]

    def box(stage):
        keep = [r for r in accepted if stage(r["id"])]
        reject = [r for r in accepted if not stage(r["id"])]
        count = sum(r["grade"] == "ok" for r in keep)
        return dict(
            kept_supported=count,
            kept_unsupported=len(keep) - count,
            lost_supported=sum(r["grade"] == "ok" for r in reject),
            lost_unsupported=sum(r["grade"] != "ok" for r in reject),
        )

    return dict(
        accepted=len(accepted),
        refused=len(refused),
        accepted_grades=dict(sorted(Counter(r["grade"] for r in accepted).items())),
        refused_supported=sum(r["grade"] == "ok" for r in refused),
        before=box(lambda _: True),
        after=box(lambda key: marks[key] == "D"),
    )


def derive(folder):
    data, _ = replay(folder)
    gated = list(check(folder))
    marks = {row["id"]: row["mark"] for row in gated}
    states = {row["id"]: row["state"] for row in data}
    dev = grades(DEV, sample_audit(data), masked=False)
    test = grades(HOLD, heldout(data), masked=True)
    if {r["id"] for r in dev}.intersection(r["id"] for r in test):
        raise ValueError("Overlapping audit samples")
    withheld = {
        r["id"]: r["grade"] for r in dev + test if r["grade"] != "ok" and states[r["id"]] == "ok"
    }
    for row in gated:
        if row["id"] in withheld:
            row["exclude"] = withheld[row["id"]]
    visible = {r["id"] for r in gated if r["mark"] == "D" and "exclude" not in r}
    released = [u for u in data if u["id"] in visible]
    return gated, dict(
        development=confusion(dev, states, marks),
        heldout=confusion(test, states, marks),
        marks=dict(sorted(Counter(marks.values()).items())),
        additionally_excluded=sum(mark == "D" and key in withheld for key, mark in marks.items()),
        visible=len(visible),
        apps=len({o["app"] for o in released}),
        by_topic=dict(sorted(Counter(o["topic"] for o in released).items())),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--write", action="store_true")
    p.add_argument("--folder", type=Path, default=INFERENCE)
    args = p.parse_args()
    rows, report = derive(args.folder)
    for path, body in [
        (BUNDLE / "gate.jsonl", dump(rows)),
        (RESULTS / "quality.json", json.dumps(report, indent=2) + "\n"),
    ]:
        if args.write:
            with path.open("x", encoding="utf-8") as stream:
                stream.write(body)
        elif path.read_text() != body:
            raise ValueError("Quality results changed")
    print(json.dumps(report, indent=2))
