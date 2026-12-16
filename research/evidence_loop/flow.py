"""Measure losses at each stage of the private development search without publishing reviews."""

import argparse
import csv
import io
import json
from collections import Counter

from .coverage_probe import PROBE
from .editions import HERE, write_or_verify
from .meter import exclusive, read
from .propose import file_hash
from .terms_dev import ROOT

DEST = HERE / "development"
STAGES = ("window", "selected", "proposed", "accepted", "offered", "cited")
FITS = ("none", "partial", "direct")


def read_grades(path, expected):
    with path.open(encoding="utf-8", newline="") as file:
        data = csv.DictReader(file, delimiter="\t")
        if data.fieldnames != ["question", "id", "fit", "note"]:
            raise ValueError("Unexpected rating columns")
        rows = list(data)
    keys = [(r["question"], r["id"]) for r in rows]
    if keys != expected or len(set(keys)) != len(keys):
        raise ValueError("Duplicate or displaced rating")
    if any(None in r or r["fit"] not in FITS or not (r["note"] or "").strip() for r in rows):
        raise ValueError("Every candidate needs an independent judgment")
    return rows


def private():
    locations = read(PROBE / "map.json")
    admissions = {r["key"]: r["admitted"] for r in read(DEST / "admission.json")["decisions"]}
    source_proof, output = {}, []
    for i in range(2):
        panel = PROBE / f"packet-{i}.jsonl"
        grades = PROBE / f"ratings-{i}.tsv"
        pairs = [
            (q["id"], x["id"])
            for line in panel.read_bytes().splitlines()
            for q in [json.loads(line)]
            for x in q["items"]
        ]
        for f in (panel, grades):
            source_proof[f.name] = file_hash(f)
        for row in read_grades(grades, pairs):
            item = locations[row["id"]]
            q, rank, k = item["id"], item["rank"], item["key"]
            batch = read(ROOT / q / "leads.json")
            answer = read(ROOT / q / "expanded-judged.json")
            if q != row["question"] or k != batch["pool"][rank - 1]["key"]:
                raise ValueError("Private mask does not bind the assessed item")
            selected = rank - 1 in batch["keep"]
            accepted = admissions.get(k, False)
            output.append(
                {
                    "question": q,
                    "id": row["id"],
                    "rank": rank,
                    "fit": row["fit"],
                    "window": 1,
                    "selected": int(selected),
                    "proposed": int(selected and k in admissions),
                    "accepted": int(selected and accepted),
                    "offered": int(selected and accepted and k in answer["retrieved"]),
                    "cited": int(
                        selected and accepted and k in {r["key"] for r in answer["sources"]}
                    ),
                }
            )
    if set(locations) != {r["id"] for r in output}:
        raise ValueError("Unassessed passages")
    buf = io.StringIO()
    out = csv.DictWriter(buf, fieldnames=list(output[0]), delimiter="\t", lineterminator="\n")
    out.writeheader()
    out.writerows(sorted(output, key=lambda r: (r["question"], r["rank"])))
    return buf.getvalue().encode(), {**source_proof, "map.json": file_hash(PROBE / "map.json")}


def aggregate(rows):
    expected = [(f"m{i + 1:02}", str(j + 1)) for i in range(20) for j in range(36)]
    if [(r["question"], r["rank"]) for r in rows] != expected:
        raise ValueError("Incomplete candidate window")
    if len({r["id"] for r in rows}) != len(rows):
        raise ValueError("Duplicate passage rating")
    for r in rows:
        flags = "".join(r[k] for k in STAGES)
        if r["fit"] not in FITS or set(flags) - {"0", "1"} or flags[0] != "1" or "01" in flags:
            raise ValueError("Inconsistent search funnel")
    result = {}
    for k in STAGES:
        group = [r for r in rows if r[k] == "1"]
        result[k] = {
            "passages": len(group),
            "questions": len({r["question"] for r in group}),
            "fit": dict(Counter(r["fit"] for r in group)),
            "direct": sorted({r["question"] for r in group if r["fit"] == "direct"}),
            "useful": sorted({r["question"] for r in group if r["fit"] != "none"}),
        }
    return result


def verify(record=False, replay=False):
    path = DEST / "passages.tsv"
    result = DEST / "passages.json"
    if record or replay:
        raw, seals = private()
        write_or_verify(path, raw, record)
    else:
        seals = read(result)["private"]
    with path.open(encoding="utf-8", newline="") as f:
        stages = aggregate(list(csv.DictReader(f, delimiter="\t")))
    report = {"ratings": file_hash(path), "private": seals, "stages": stages}
    if record and not result.exists():
        exclusive(result, report)
    if report != read(result):
        raise ValueError("Changed passage audit")
    for k, row in stages.items():
        print(k, row["passages"], row["fit"], row["direct"])
    return report


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--record", action="store_true")
    cli.add_argument("--private", action="store_true")
    args = cli.parse_args()
    verify(args.record, args.private)
