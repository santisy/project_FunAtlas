"""Score fourteen development checks on the same 72 items without exposing any source text."""

import argparse
import json
from collections import Counter, defaultdict
from itertools import batched
from pathlib import Path

from funatlas.flash import MODEL, Completion, Usage
from funatlas.studio.billing import FINGERPRINT

from .audit import PUBLIC, require, tsv
from .replay import read

# The first anchor format is intentionally retained, including its high invalid rate.
EXPERIMENTS = {
    "pilot": ("index", "editor"),
    "2": ("index-role", "editor-hard", "index-role-low", "editor-hard-low"),
    "3": ("lever6", "editor6", "lever3", "editor3"),
    "4": ("anchor6", "anchor3"),
    "5": ("anchor6", "anchor3"),
}
POSITIVE = {"ok", "clean", "agree"}


def collect(directory: Path):
    runs = defaultdict(list)
    for number, variants in EXPERIMENTS.items():
        for record in read(directory / f"precision-{number}.json"):
            mode = record["mode"]
            require(mode in variants, "Unknown development variant")
            name = mode + "-first-schema" if number == "4" else mode
            result = Completion.model_validate({**record["usage"], "content": ""})
            require(result.model == MODEL and result.fingerprint == FINGERPRINT, "Model changed")
            runs[name].append(
                {
                    "input_sha256": result.input_sha256,
                    "finish": result.finish,
                    "usage": result.usage.model_dump(),
                    "judgments": [
                        [k, r if isinstance(r, str) else r["status"]]
                        for k, r in record["results"].items()
                    ],
                }
            )
    return dict(runs)


def score(truth: dict, runs: dict):
    variants = {
        v + ("-first-schema" if num == "4" else "")
        for num, group in EXPERIMENTS.items()
        for v in group
    }
    require(runs.keys() == variants, "Missing development variant")
    results = {}
    for mode, calls in runs.items():
        size = 3 if mode.endswith("-low") or mode.startswith("anchor3") or mode.endswith("3") else 6
        labels = Counter()
        reference = Counter()
        cost = 0.0
        identifiers = set()
        for group, call in zip(batched(truth, size), calls, strict=True):
            key = call["input_sha256"]
            require(
                len(key) == 64 and key not in identifiers,
                "Duplicate or invalid development receipt",
            )
            identifiers.add(key)
            cost += Usage.model_validate(call["usage"]).cost_cny(peak=False)
            for expected, (k, label) in zip(group, call["judgments"], strict=True):
                require(k == expected, "Misaligned development example")
                require(
                    (call["finish"], label == "truncated") in {("stop", False), ("length", True)},
                    "Bad completion",
                )
                labels[label] += 1
                action = (
                    "unresolved"
                    if label in ("invalid", "truncated")
                    else "positive"
                    if label in POSITIVE
                    else "other"
                )
                reference[truth[k] + "_" + action] += 1
        results[mode] = dict(
            batch=size,
            requests=len(calls),
            items=sum(labels.values()),
            labels=dict(labels),
            by_original_decision=dict(reference),
            off_peak_cny=round(cost, 6),
        )
    return results


def verify(root=PUBLIC):
    truth = {r["key"]: r["decision"] for r in tsv(root / "confirmation.tsv")}
    require(Counter(truth.values()) == {"pass": 39, "hold": 33}, "Unexpected development labels")
    record = read(root / "refinement-study.json")
    require(record["model"] == MODEL and record["fingerprint"] == FINGERPRINT, "Wrong deployment")
    require(score(truth, record["runs"]) == record["scores"], "Incorrect development scores")
    return record["scores"]


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--private", type=Path, help="Private redaction input from the five development runs"
    )
    args = p.parse_args()
    if args.private:
        truth = {r["key"]: r["decision"] for r in tsv(PUBLIC / "confirmation.tsv")}
        runs = collect(args.private)
        data = {
            "model": MODEL,
            "fingerprint": FINGERPRINT,
            "runs": runs,
            "scores": score(truth, runs),
        }
        (PUBLIC / "refinement-study.json").write_text(json.dumps(data, indent=2) + "\n")
    print(json.dumps(verify(), indent=2))
