"""Randomly mask writer evidence assignment before scoring a controlled comparison."""

import argparse
import json
import secrets
from collections import Counter
from pathlib import Path

from .host import digest, verify

AXES = ("respects_rules", "one_change", "competing_predictions", "observable_test")
FIELDS = ("status", "answer", "mechanism", "contrast", "experiment", "question")
SIDES = ("left", "right")


def assignment(seed, labels):
    """Counterbalance the display position without consulting either answer."""
    shuffled = sorted(labels, key=lambda label: digest([seed, label]))
    halfway = (len(shuffled) + int(seed[-1], 16) % 2) // 2
    return {
        label: ("response", "withheld") if i < halfway else ("withheld", "response")
        for i, label in enumerate(shuffled)
    }


def panels(records, seed):
    shown = {}
    assigned = assignment(seed, [k for k, rows in records.items() if "withheld" in rows[0]])
    for label, turns in records.items():
        row = turns[0]
        if "withheld" not in row:
            continue
        panel = {"request": row["request"]}
        for side, arm in zip(SIDES, assigned[label], strict=True):
            decision = row[arm] if arm == "response" else row[arm]["decision"]
            panel[side] = {field: decision.get(field) for field in FIELDS}
        shown[label] = panel
    return {"assignment_commitment": digest(seed), "axes": list(AXES), "cases": shown}


def mask(out, records):
    seed = secrets.token_hex(32)
    data = panels(records, seed)
    for name, value in [
        ("assignment", {"seed": seed}),
        ("panels", data),
    ]:
        with (out / f"{name}.json").open("x") as file:
            json.dump(value, file, indent=2)
            file.write("\n")
    print(f"Panel digest {digest(data)}")


def check_mask(out, records):
    seed = json.loads((out / "assignment.json").read_bytes())["seed"]
    shown = json.loads((out / "panels.json").read_bytes())
    verify(shown == panels(records, seed), "Presentation or assignment changed")
    return shown, seed


def score(shown, seed, review):
    verify(digest(shown) == review["panels_sha256"], "Unmatched assessment")
    verify(shown["cases"].keys() == review["cases"].keys(), "Review all eligible pairs")
    totals = {"response": Counter(), "withheld": Counter()}
    comparisons = {}
    assigned = assignment(seed, shown["cases"])
    for label, verdict in review["cases"].items():
        verify(set(verdict) == set(SIDES), "Evaluate each side")
        points = {}
        for side, arm in zip(SIDES, assigned[label], strict=True):
            values = verdict[side]["passes"]
            verify(
                len(values) == len(AXES)
                and all(type(v) is bool for v in values)
                and verdict[side]["note"].strip(),
                "Score all checks and explain the judgment",
            )
            totals[arm].update(dict(zip(AXES, map(int, values), strict=True)))
            points[arm] = sum(values)
        comparisons[label] = points
    return {
        "eligible_pairs": len(comparisons),
        "checks": {arm: dict(values) for arm, values in totals.items()},
        "scores": comparisons,
    }


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("directory", type=Path)
    args = cli.parse_args()
    path = args.directory
    records = json.loads((path / "turns.json").read_bytes())
    shown, seed = check_mask(path, records)
    results = score(shown, seed, json.loads((path / "review.json").read_bytes()))
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
