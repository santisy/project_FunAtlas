"""Paired record relevance. Both votes must apply to the very same record."""

import csv
import io
import json
from collections import Counter
from pathlib import Path

from research.evidence_loop.flow import read_grades
from research.evidence_loop.holdout import REPORT
from research.evidence_loop.meter import read
from research.evidence_loop.relevance import label
from research.evidence_loop.score import paired
from research.evidence_loop.sensitivity import panel as challenge

from .panel import ARMS, HERE, RANKERS, panel, seal, sha

FITS = ("none", "partial", "direct")
SEARCH = Path(".cache/work/effects")


def parse(raw, scores, mapping):
    ids = [x["id"] for line in raw.splitlines() for x in json.loads(line)["items"]]
    rows = csv.DictReader(io.StringIO(scores.decode()), delimiter="\t", strict=True)
    if rows.fieldnames != ["id", "fit", "reason"]:
        raise ValueError("Expected independent ratings")
    votes = list(rows)
    if [r["id"] for r in votes] != ids or len(set(ids)) != len(ids) or set(ids) != set(mapping):
        raise ValueError("Expected one reading per masked item in original order")
    result = {}
    for row in votes:
        if (
            None in row
            or row["fit"] not in FITS
            or not row["reason"]
            or not 4 <= len(row["reason"].split()) <= 14
            or "\n" in row["reason"]
        ):
            raise ValueError("Invalid independent rating")
        for key in mapping[row["id"]]:
            if tuple(key) in result:
                raise ValueError("Ambiguous mask")
            result[tuple(key)] = row["fit"]
    return result


def joint(a, b):
    if a.keys() != b.keys():
        raise ValueError("Unpaired readings")
    return {k: min(a[k], b[k], key=FITS.index) for k in a}


def compare(groups, fits):
    """A question is a success once, regardless of how many records matched."""
    result = {}
    for name, cases in groups.items():
        by_question = {}
        for q, seq in cases.items():
            ranks = [fits[q, k] for k in seq]
            if len(set(seq)) != len(seq):
                raise ValueError("Duplicate result within a ranked list")
            by_question[q] = {
                "direct_first": "direct" in ranks[:1],
                "direct_three": "direct" in ranks[:3],
                "direct_ten": "direct" in ranks[:10],
                "direct_any": "direct" in ranks,
                "related_three": any(v != "none" for v in ranks[:3]),
                "direct_rank": ranks.index("direct") + 1 if "direct" in ranks else None,
            }
        result[name] = dict(
            n=len(cases),
            totals={
                k: sum(bool(v[k]) for v in by_question.values())
                for k in next(iter(by_question.values()))
                if k != "direct_rank"
            },
            cases=by_question,
        )
    return result


def changes(summary, pairs, endpoints):
    def flags(name, endpoint):
        return {k: row[endpoint] for k, row in summary[name]["cases"].items()}

    return {
        f"{t}_vs_{c}": {key: paired(flags(c, key), flags(t, key)) for key in endpoints}
        for c, t in pairs
    }


def public_results(trial, a, b):
    groups = {
        f"{ed}_{method}": {q: item[method] for q, item in trial[ed].items()}
        for ed in ARMS
        for method in RANKERS
    }
    common = joint(a, b)
    expected = {(q, k) for group in groups.values() for q, seq in group.items() for k in seq}
    if common.keys() != expected:
        raise ValueError("Wrong comparison union")
    reports = {n: compare(groups, v) for n, v in (("joint", common), ("a", a), ("b", b))}
    pairs = [
        ("v05_reference", "v05_candidate"),
        ("v04_reference", "v05_reference"),
        ("v04_candidate", "v05_candidate"),
        ("v04_reference", "v04_candidate"),
    ]
    return dict(
        readers=reports,
        changes=changes(reports["joint"], pairs, ("direct_three", "related_three", "direct_first")),
        matrix=dict(Counter(f"{a[k]}_{b[k]}" for k in common)),
    )


def window_results(trial):
    original = read(REPORT / "windows.json")
    expected, first = challenge()
    second = {
        (r["question"], r["id"]): r["fit"] for r in read_grades(REPORT / "check.tsv", expected)
    }
    if any(v == "direct" and k not in second for k, v in first.items()):
        raise ValueError("Missing direct reference check")
    original_fit, agreed = {}, {}
    groups = {}
    pairs = []
    for arm in ("standard", "fixed", "expanded"):
        order, reranked = {}, {}
        for q, row in original.items():
            order[q] = row[arm]["offered"]
            reranked[q] = trial["windows"][q][arm]
            if sorted(order[q]) != sorted(reranked[q]):
                raise ValueError("Different candidate set")
            for k in order[q]:
                pair = q, label(q, k)
                original_fit[q, k] = first[pair]
                agreed[q, k] = "direct" if first[pair] == second.get(pair) == "direct" else "none"
        groups[arm] = order
        groups[arm + "_ranked"] = reranked
        pairs.append((arm, arm + "_ranked"))
    # This secondary review covered all first-reader direct judgments but only
    # selected other rows. Do not report a joint partial rate from this subset.
    one = compare(groups, original_fit)
    two = compare(groups, agreed)
    for arm in two.values():
        del arm["totals"]["related_three"]
        for item in arm["cases"].values():
            del item["related_three"]
    return dict(
        first=one,
        joint_direct=two,
        changes=changes(two, pairs, ("direct_three", "direct_ten", "direct_first")),
        evaluated=len(first),
        rechecked=len(second),
    )


def verify_files(trial, release, folder=SEARCH):
    fix = read(HERE / "panel-fix.json")
    lock = read(HERE / "search-lock.json")
    seed = read(folder / "seed.json")
    if (
        fix["method"] != seal()
        or lock["method"] != {**seal(), "panel.py": sha((folder / "failed-panel.py").read_bytes())}
        or sha(seed.encode()) != lock["seed"]
        or sha((folder / "search.json").read_bytes()) != fix["locked_rankings"]
        or read(folder / "search.json") != trial
    ):
        raise ValueError("Pre-reading lock mismatch")
    readings = []
    for side in "ab":
        sub = folder / ("read-" + side)
        raw, mapping = panel(release, trial, seed, side)
        if raw != (sub / "panel.jsonl").read_bytes() or mapping != read(
            folder / ("map-" + side + ".json")
        ):
            raise ValueError("Panel changed")
        readings.append(parse(raw, (sub / "grades.tsv").read_bytes(), mapping))
    return public_results(trial, *readings)
