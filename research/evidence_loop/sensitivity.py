"""Challenge judgments on the cited and provisionally direct subset. Do not regrade answers."""

import argparse
import json
from collections import Counter

from .editions import write_or_verify
from .flow import read_grades
from .holdout import REPORT
from .meter import read
from .propose import file_hash, same
from .relevance import PARTS, label, rating_table


def panel(record=False):
    groups = [
        [
            json.loads(line)
            for line in (REPORT / f"source-panel-{i}.jsonl").read_bytes().splitlines()
        ]
        for i in range(PARTS)
    ]
    ratings = rating_table(groups)
    windows = read(REPORT / "windows.json")
    output = []
    for case in sorted((c for g in groups for c in g), key=lambda c: c["id"]):
        q = case["id"]
        keep = {label(q, k) for row in windows[q].values() for k in row["cited"]}
        keep.update(x["id"] for x in case["items"] if ratings[q, x["id"]] == "direct")
        keep.update(x["id"] for x in case["items"][:2])
        items = [x for x in case["items"] if x["id"] in keep]
        output.append({**case, "items": items})
    path = REPORT / "check-panel.jsonl"
    write_or_verify(
        path,
        "".join(
            json.dumps(c, ensure_ascii=False, separators=(",", ":")) + "\n" for c in output
        ).encode(),
        record,
    )
    expected = [(c["id"], x["id"]) for c in output for x in c["items"]]
    print(len(expected), file_hash(path))
    return expected, ratings


def report(record=False):
    expected, ratings = panel()
    path = REPORT / "check.tsv"
    other = read_grades(path, expected)
    counts = Counter()
    both = set()
    for r in other:
        key = r["question"], r["id"]
        counts[ratings[key] + "_" + r["fit"]] += 1
        if ratings[key] == r["fit"] == "direct":
            both.add(key)
    result = {"sha256": file_hash(path), "pairs": len(other), "matrix": dict(counts), "arms": {}}
    for q, arms in read(REPORT / "windows.json").items():
        for arm, entry in arms.items():
            summary = result["arms"].setdefault(
                arm, {"agreed_direct": [], "cited_agreed_direct": []}
            )
            for field, dest in (("offered", "agreed_direct"), ("cited", "cited_agreed_direct")):
                if any((q, label(q, k)) in both for k in entry[field]):
                    summary[dest].append(q)
    same(REPORT / "check-summary.json", result, record)
    print(result)
    return result


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--panel", action="store_true")
    cli.add_argument("--record", action="store_true")
    args = cli.parse_args()
    (panel if args.panel else report)(args.record)
