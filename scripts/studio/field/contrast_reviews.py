"""Compare editorial decisions with masked readings without changing the original pairs."""

import argparse
import json
from collections import Counter
from hashlib import sha256

from funatlas.studio.fieldwork import expanded_pack
from funatlas.studio.view_assessments import assessments

from .audit import PUBLIC, require, tsv
from .contrast_study import FOLDER, PASS, digest, judgments, population, presentation, save
from .pair_review import Review
from .precision_sample import file_hash
from .replay import read

FOLLOWUP = "1586e19b1b53fa10025a8908cb2ddf5800c745ea0a76919c4685301d9827cfbb"


def followup(choices, first):
    """Keep original readings for overlaps. Only new pairs go to the second panel."""
    extra = sorted(choices.keys() - first.keys(), key=lambda p: (digest(p, "mask"), p))
    return {pair: f"x{i:03d}" for i, pair in enumerate(extra, 1)}


def compare(pack, choices, readings):
    keep = {p for p, decision in choices.items() if decision in PASS}
    require(
        keep == {(v.positive, v.negative) for v in pack.views},
        "Published comparisons differ from the first assessment",
    )
    require(choices.keys() <= readings.keys(), "Incomplete independent reading")
    table = Counter()
    details = []
    for (a, b), decision in choices.items():
        row = readings[a, b]
        released = (a, b) in keep
        second = row["reason"] in PASS
        table[("retain" if released else "reject") + ("_pass" if second else "_hold")] += 1
        details.append(
            dict(
                positive=a,
                negative=b,
                editorial=decision,
                released=released,
                masked_pass=second,
                **row,
            )
        )
    return dict(counts=dict(table), pairs=details)


def review(pack, *, write=False):
    ledger = PUBLIC / "comparisons.jsonl"
    source = PUBLIC / "view-review.tsv"
    choices = Review.load(source).choices
    _, confirmed = population(pack, ledger)
    require(choices.keys() == set(confirmed), "Unexpected editorial population")
    seal = read(FOLDER / "seal.json")
    summary = read(FOLDER / "summary.json")
    initial = FOLDER / "judgments.tsv"
    require(
        seal["dataset"] == pack.revision
        and seal["ledger_sha256"] == file_hash(ledger)
        and summary["judgments_sha256"] == file_hash(initial),
        "Changed original comparison inputs",
    )
    first = {(v["positive"], v["negative"]): v["id"] for v in summary["cases"]}
    extra = followup(choices, first)
    supplement = FOLDER / "followup.tsv"
    readings = {}
    for ids, path, expected in (
        (first, initial, seal["masked_sha256"]),
        (extra, supplement, FOLLOWUP),
    ):
        require(sha256(presentation(pack.notes, ids)).hexdigest() == expected, "Changed panel")
        judgments(path, ids)
        readings.update(zip(ids, tsv(path), strict=True))
    result = dict(
        dataset=pack.revision,
        editorial_sha256=file_hash(source),
        original_sha256=file_hash(initial),
        followup_sha256=file_hash(supplement),
        followup_panel_sha256=FOLLOWUP,
        reused=len(choices.keys() & first.keys()),
        additional=len(extra),
        **compare(pack, choices, readings),
    )
    destination = FOLDER / "review.json"
    if write:
        save(destination, result)
    require(read(destination) == result, "Comparison assessments changed")
    packaged = {
        (r["positive"], r["negative"]): {k: v for k, v in r.items() if k != "released"}
        for r in result["pairs"]
        if r["released"]
    }
    require(
        {key: a.model_dump() for key, a in assessments().items()} == packaged,
        "Packaged contrast assessments changed",
    )
    return result


def annotations(pack):
    return {
        (row["positive"], row["negative"]): {
            key: row[key] for key in ("id", "editorial", "masked_pass", "reason", "rationale")
        }
        for row in review(pack)["pairs"]
        if row["released"]
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--write", action="store_true", help="Seal the second readings once")
    report = review(expanded_pack(), write=cli.parse_args().write)
    print(json.dumps({k: v for k, v in report.items() if k != "pairs"}, indent=2))
