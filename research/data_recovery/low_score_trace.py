"""Join the blinded *passage* judgments to the frozen control extractions without raw review text."""

import argparse
from collections import Counter

from research.label_recovery.panel import check, same_or_new
from scripts.studio.field.decision_ledger import decode

from . import breadth, expansion, public_audit, tail_sample
from .claim_report import AUDITS
from .queue import file_hash
from .receipts import canonical
from .run import read_lines

DEST = expansion.PUBLIC / "low-score-trace.json"


def dispositions(rows):
    counts = Counter(r["outcome"] for r in rows)
    return dict(
        n=len(rows),
        proposed=sum("proposal" in r for r in rows),
        classified=sum("independent" in r for r in rows),
        passed=sum("checked" in r for r in rows),
        outcomes=dict(counts),
    )


def verified():
    root = expansion.PUBLIC
    seal = decode((root / "low-score-results.json").read_bytes())
    rows = public_audit.table(root / "low-score.tsv", seal["votes"], ["id", "route", "a", "b"])
    summary = tail_sample.summarize([tuple(r.values()) for r in rows.values()])
    check(
        len(rows) == 160 and all(seal[k] == v for k, v in summary.items()),
        "Changed passage ratings",
    )
    references, results, binding = breadth.fetch("coverage", (("control", 0, 3),))
    source = decode((AUDITS / "breadth-a-sources.json").read_bytes())
    check(
        len(references) == 1334
        and all(source["files"][f] == v for f, v in binding["files"].items())
        and source["batch"] == binding["batch"],
        "Changed control extraction",
    )
    selected = tail_sample.draw(references)
    check(selected.keys() == rows.keys(), "Changed draw")
    packet = decode((root / "low-score.json").read_bytes())
    link = tail_sample.BASE / "mapping.jsonl"
    check(
        packet["mapping"] == file_hash(link)
        and seal["sample"] == file_hash(root / "low-score.json"),
        "Unbound passage screen",
    )
    index = {r["key"]: r for r in results}
    assignment = {}
    for item in read_lines(link):
        key = item["id"]
        ref = selected[key]
        check(
            key not in assignment
            and item["key"] == ref["item"]
            and item["route"] == ref["route"] == rows[key]["route"]
            and item["receipt"] == ref["response"],
            "Control not bound to screen",
        )
        assignment[key] = index[item["key"]]
    check(assignment.keys() == selected.keys(), "Incomplete control labels")
    return (
        selected,
        assignment,
        rows,
        dict(
            files=binding["files"],
            votes=seal["votes"],
            sample=seal["sample"],
            complete=dispositions(results),
            groups={
                group: dict(
                    sampled=dispositions(
                        [assignment[k] for k, r in rows.items() if r["route"] == group]
                    ),
                    both_useful=dispositions(
                        [
                            assignment[k]
                            for k, r in rows.items()
                            if r["route"] == group and r["a"] == r["b"] == "useful"
                        ]
                    ),
                )
                for group in tail_sample.STRATA
            },
            results={k: r["outcome"] for k, r in assignment.items()},
        ),
    )


def run(*, write=False):
    data = verified()[-1]
    raw = canonical(data) + b"\n"
    if write:
        same_or_new(DEST, raw)
    check(raw == DEST.read_bytes(), "Control outcomes changed")
    print(data["complete"], data["groups"])


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--write", action="store_true")
    run(**vars(cli.parse_args()))
