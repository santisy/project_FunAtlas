"""Recompute judgments, paired outcomes and uncertainty from released anonymous panels."""

import argparse
import csv
import json
from collections import Counter
from math import comb
from pathlib import Path

from research.label_recovery.score import wilson

from .editions import HERE
from .meter import exclusive, read
from .panels import DESIGN, FACTS
from .propose import file_hash

AXES = ("legal", "single", "decision", "metric")
ANSWERS = ("fit", "grounded", "boundary")


def paired(control: dict[str, bool], trial: dict[str, bool]) -> dict:
    if not control or control.keys() != trial.keys():
        raise ValueError("Unpaired comparison")
    gains = [i for i in control if not control[i] and trial[i]]
    losses = [i for i in control if control[i] and not trial[i]]
    wins, defeats = len(gains), len(losses)
    different = wins + defeats
    numerator = 2 * sum(comb(different, i) for i in range(min(wins, defeats) + 1))
    return {
        "gains": gains,
        "losses": losses,
        "both": sum(control.values()) - defeats,
        "neither": len(control) - sum(control.values()) - wins,
        "net": wins - defeats,
        "difference_pp": round(100 * (wins - defeats) / len(control), 2),
        "p_exact_two_sided": round(min(1, numerator / (2**different)), 8),
    }


def grade(kind, response, row):
    columns = AXES if kind == "design" else ANSWERS[1:]
    if any(row[name] not in {"0", "1"} for name in columns):
        raise ValueError("Non-binary mark")
    marks = {k: row[k] == "1" for k in columns}
    if kind == "design":
        if not response and any(marks.values()):
            raise ValueError("No proposal to assess")
        return {**marks, "passed": all(marks.values())}
    fit = row["fit"]
    if fit not in {"direct", "partial", "none"}:
        raise ValueError("Unknown account rating")
    delivered = bool(response["answer"])
    cited = bool(response["citations"])
    if (fit != "none" and not cited) or (not delivered and (any(marks.values()) or cited)):
        raise ValueError("Credit without an answer or source")
    return {
        "direct": fit == "direct",
        "partial": fit == "partial",
        "none": fit == "none",
        "grounded": marks["grounded"],
        "unsupported": delivered and not marks["grounded"],
        "failed": not delivered,
        "cited": cited,
        "boundary": fit != "direct" and marks["boundary"],
        "supported_partial": fit == "partial" and marks["grounded"],
        "bounded_partial": fit == "partial" and all(marks.values()),
        "passed": fit == "direct" and marks["grounded"] and cited,
    }


def load(folder: Path, kind, reader):
    assignment = read(folder / (kind + "-assignment.json"))
    panel = folder / (kind + "-panel.jsonl")
    if assignment["sha256"] != file_hash(panel):
        raise ValueError("Panel digest mismatch")
    items = [json.loads(line) for line in panel.read_bytes().splitlines()]
    arms = DESIGN if kind == "design" else FACTS
    if [q["id"] for q in items] != list(assignment["cases"]):
        raise ValueError("Incomplete panels")
    path = folder / f"{kind}-{reader}.tsv"
    with path.open(encoding="utf-8", newline="") as f:
        data = csv.DictReader(f, delimiter="\t")
        fields = AXES if kind == "design" else ANSWERS
        if data.fieldnames != ["id", "slot", *fields, "note"]:
            raise ValueError("Expected registered reviewer fields")
        ratings = list(data)
    if [(r["id"], r["slot"]) for r in ratings] != [
        (q["id"], slot) for q in items for slot in "ABC"
    ]:
        raise ValueError("Incomplete, out-of-order or duplicated answer")
    by_arm = {k: {} for k in arms}
    for i, q in enumerate(items):
        key = q["id"]
        choices = assignment["cases"][key]
        if set(choices.values()) != set(arms) or set(q["answers"]) != set("ABC"):
            raise ValueError("Inconsistent conditions")
        seen = {}
        for row in ratings[3 * i : 3 * i + 3]:
            if None in row or not (row["note"] or "").strip():
                raise ValueError("A concrete reviewer note is required")
            answer = q["answers"][row["slot"]]
            mark = grade(kind, answer, row)
            text = json.dumps(answer, sort_keys=True, ensure_ascii=False)
            if seen.setdefault(text, mark) != mark:
                raise ValueError(f"Identical answers received different scores in {key}")
            by_arm[choices[row["slot"]]][key] = {
                "scores": mark,
                "note": row["note"],
                "answer": answer,
            }
    return by_arm


def outcomes(by_arm, axis="passed"):
    return {k: {q: item["scores"][axis] for q, item in rows.items()} for k, rows in by_arm.items()}


def summary(by_arm):
    rates = {}
    measure = outcomes(by_arm)
    n = len(next(iter(measure.values())))
    for arm, rows in by_arm.items():
        counts = Counter()
        for item in rows.values():
            counts.update(item["scores"])
        rates[arm] = {**counts, "wilson_95": wilson(counts["passed"], n)}
    arms = list(by_arm)
    comparisons = {
        f"{arms[j]}_vs_{arms[i]}": paired(measure[arms[i]], measure[arms[j]])
        for i, j in [(0, 1), (0, 2), (1, 2)]
    }
    return {"denominator": n, "counts": rates, "paired": comparisons}


def report(folder, kind, record=False):
    first = load(folder, kind, "a")
    result = {"primary": summary(first), "ratings_a": file_hash(folder / f"{kind}-a.tsv")}
    if (folder / f"{kind}-b.tsv").is_file():
        second = load(folder, kind, "b")
        result.update(secondary=summary(second), ratings_b=file_hash(folder / f"{kind}-b.tsv"))
        metrics = next(iter(first[next(iter(first))].values()))["scores"]
        result["agreement"] = {
            "total": sum(len(rows) for rows in first.values()),
            "equal": {
                k: sum(
                    x["scores"][k] == second[arm][q]["scores"][k]
                    for arm, rows in first.items()
                    for q, x in rows.items()
                )
                for k in metrics
            },
        }
    path = folder / (kind + "-summary.json")
    if record and not path.exists():
        exclusive(path, result)
    if read(path) != result:
        raise ValueError("Report mismatch")
    for reader in ("primary", "secondary"):
        if reader in result:
            print(
                folder.name,
                kind,
                reader,
                {k: c["passed"] for k, c in result[reader]["counts"].items()},
            )
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sample", choices=["development", "prospective"])
    parser.add_argument("study", choices=["facts", "design", "both"], default="both", nargs="?")
    parser.add_argument("--record", action="store_true")
    args = parser.parse_args()
    for kind in ("design", "facts") if args.study == "both" else (args.study,):
        report(HERE / args.sample, kind, args.record)
