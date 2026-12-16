"""Separate relevance at the writer's input from relevance of the answer and citation."""

import argparse
import json
from collections import Counter
from hashlib import sha256

from funatlas.studio.discovery import cite
from funatlas.studio.updates import apply, decode

from .editions import parent, write_or_verify
from .flow import read_grades
from .holdout import REPORT, sample
from .meter import read
from .panels import FACTS
from .propose import file_hash, same
from .prospective import INPUT
from .score import load

PARTS = 3
FIELDS = ("game", "statement", "limit")


def label(q, key):
    return sha256(f"record-window/{q}/{key}".encode()).hexdigest()[:14]


def pack_window(dest, source, rows, record=False):
    windows = {}
    for row in rows:
        q = row["id"]
        arms = {}
        for arm in FACTS:
            data = read(source / q / (arm + "-judged.json"))
            arms[arm] = {
                "status": data["status"],
                "offered": data["retrieved"],
                "cited": [r["key"] for r in data["sources"]],
            }
        windows[q] = arms
    same(dest / "windows.json", windows, record)
    return windows


def panels(state, record=False, *, private=False):
    rows = sample("maker", public=True, evaluation=True)
    pack = apply(state, decode((REPORT / "update.json").read_bytes())).pack
    if private:
        pack_window(REPORT, INPUT, rows, record)
    windows = read(REPORT / "windows.json")
    if list(windows) != [r["id"] for r in rows]:
        raise ValueError("Incomplete maker windows")
    groups = [[] for _ in range(PARTS)]
    for index, row in enumerate(rows):
        q = row["id"]
        pool = set()
        if set(windows[q]) != set(FACTS):
            raise ValueError("Expected three arms")
        for arm, entry in windows[q].items():
            keys = entry["offered"]
            if (
                len(set(keys)) != len(keys)
                or len(keys) > (10 if arm == "standard" else 24)
                or not set(entry["cited"]) <= set(keys)
                or (arm != "expanded" and not set(keys) <= state.pack.apps.keys())
            ):
                raise ValueError("Window bound or edition mismatch")
            pool.update(keys)
        items = []
        for key in pool:
            src = cite(pack, key)
            if src.genre != row["genre"] or key not in pack.notes:
                raise ValueError("Cross-genre or uncitable player record")
            if pack.sources[pack.notes[key].source].channel not in {"review", "discussion"}:
                raise ValueError("Other source in player channel")
            items.append({"id": label(q, key), "game": src.game, "statement": src.statement})
        if len({r["id"] for r in items}) != len(items):
            raise ValueError("Mask collision")
        groups[index % PARTS].append(
            {
                "id": q,
                "question": row["question"],
                "criterion": row["criterion"],
                "items": sorted(items, key=lambda r: r["id"]),
            }
        )
    for i, group in enumerate(groups):
        output = REPORT / f"source-panel-{i}.jsonl"
        raw = "".join(
            json.dumps(q, ensure_ascii=False, separators=(",", ":")) + "\n" for q in group
        )
        write_or_verify(output, raw.encode(), record)
        print(i, sum(len(q["items"]) for q in group), file_hash(output))
    return pack, groups


def rating_table(groups):
    scores = {}
    for i, group in enumerate(groups):
        pairs = [(q["id"], r["id"]) for q in group for r in q["items"]]
        readings = read_grades(REPORT / f"source-{i}.tsv", pairs)
        for row in readings:
            scores[row["question"], row["id"]] = row["fit"]
    return scores


def summary(pack, groups, record=False):
    windows = read(REPORT / "windows.json")
    ratings = rating_table(groups)
    answers = load(REPORT, "facts", "a")
    added = set(read(REPORT / "index-check.json")["positions"])
    by_arm = {}
    for arm in FACTS:
        aggregate = Counter()
        details = {}
        distinct = set()
        for q, row in windows.items():
            entry = row[arm]
            used = entry["cited"]
            keys = entry["offered"]
            distinct.update(keys)
            writer = answers[arm][q]
            sources = [cite(pack, key).model_dump(include=set(FIELDS)) for key in used]
            if writer["answer"]["citations"] != sources:
                raise ValueError("Citation text does not match the offered edition")
            fit = {k: ratings[q, label(q, k)] for k in keys}
            direct = [i + 1 for i, k in enumerate(keys) if fit[k] == "direct"]
            partial = [i + 1 for i, k in enumerate(keys) if fit[k] == "partial"]
            cited = any(fit[k] == "direct" for k in used)
            passed = writer["scores"]["passed"]
            details[q] = {
                "direct_ranks": direct,
                "partial_ranks": partial,
                "citation_ranks": [keys.index(k) + 1 for k in used],
                "direct_cited": cited,
                "passed": passed,
            }
            aggregate.update(
                {
                    "total_offered": len(keys),
                    "total_cited": len(used),
                    "direct_top_10": bool(direct and direct[0] <= 10),
                    "direct_window": bool(direct),
                    "partial_or_direct": bool(direct or partial),
                    "direct_cited": cited,
                    "direct_uncited": bool(direct) and not cited,
                    "cited_but_failed": cited and not passed,
                    "passed_without_direct_citation": passed and not cited,
                    "added_offered": bool(set(keys) & added),
                    "added_direct_offered": any(k in added and fit[k] == "direct" for k in keys),
                    "added_cited": bool(set(used) & added),
                    "passed": passed,
                }
            )
        by_arm[arm] = {"counts": {**aggregate, "distinct": len(distinct)}, "cases": details}
        print(arm, by_arm[arm]["counts"])
    paths = ["windows.json", *(f"source-{i}.tsv" for i in range(PARTS))]
    result = {
        "sha256": {name: file_hash(REPORT / name) for name in paths},
        "blind_pairs": len(ratings),
        "arms": by_arm,
    }
    same(REPORT / "source-summary.json", result, record)
    return result


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--prepare", action="store_true")
    cli.add_argument("--record", action="store_true")
    cli.add_argument("--private", action="store_true")
    args = cli.parse_args()
    pack, groups = panels(parent(), args.record, private=args.private)
    if not args.prepare:
        summary(pack, groups, args.record)
