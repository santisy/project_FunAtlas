"""Audit every published prefix through the in-process comparison tool and the direct oracle."""

from __future__ import annotations

import argparse

from ..common import check, digest, read, save
from ..lab.paths import Paths
from ..lab.session import SetBrief
from ..questions.study import BASE, inputs
from ..questions.verify import BRIEF, tree
from .compare import Comparison, OutcomeSession
from .oracle import verify
from .study import LABELS, PROBES, branches

TARGET = BASE / "outcome-traces.json"


def inspect(name, chart, study):
    session = OutcomeSession(None)
    brief = {**BRIEF, "build": name}
    revision = session.set_brief(SetBrief(brief=brief)).revision
    declared = Paths.model_validate(tree(name, chart, revision))
    anchor = session.remember(declared)
    table = study["tables"][name]
    check(anchor.root.gaps == 0 and anchor.observed == 733, "Incomplete chart")
    calls = removals = proofs = 0
    receipts = {}
    examples = {}
    for p, routes in branches(chart).items():
        pt = chart[p]
        receipts[p] = {}
        for i, (mode, (subset, metrics)) in enumerate(PROBES.items(), 3):
            query = Comparison(
                revision=revision,
                tree=anchor.receipt,
                focus=list(pt.path),
                control="player",
                include=subset,
                objectives=metrics,
            )
            result = session.compare(query)
            check(
                result.goal == anchor.goal
                and result.artifact == anchor.artifact
                and result.origin == "replay_reference"
                and result.status == LABELS[table["prefixes"][p][i]],
                "Mismatched study label or provenance",
            )
            proofs += verify(result.model_dump(), query.model_dump(), pt.cards, routes)
            calls += 1
            removals += len(pt.cards)
            receipts[p][mode] = result.receipt
            if mode == "delivered" and result.status == "split" and len(result.exclusive) > 1:
                examples.setdefault("split", dict(prefix=p, result=result.model_dump()))
            if mode == "distance" and result.status == "same_outcomes":
                danger = {row.missed > 0 for row in result.options if row.reached}
                if len(danger) > 1:
                    examples.setdefault("distance_only", dict(prefix=p, result=result.model_dump()))
    return dict(
        tree=anchor.receipt,
        records=digest(receipts),
        calls=calls,
        removals=removals,
        witness_fields=proofs,
        examples=examples,
    )


def run():
    study = read(BASE / "outcomes.json")
    records = {name: inspect(name, chart, study) for name, chart in inputs().items()}
    return dict(
        totals={
            k: sum(r[k] for r in records.values()) for k in ("calls", "removals", "witness_fields")
        },
        tables=records,
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--record", action="store_true")
    result = run()
    if cli.parse_args().record:
        save(TARGET, result)
    check(result == read(TARGET), "Changed outcome traces")
    print("Interface checks", result["totals"])
