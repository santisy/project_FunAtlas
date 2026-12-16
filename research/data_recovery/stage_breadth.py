"""Export the first source-replayed Steam supplements after both masked readers have finished."""

import argparse
from collections import Counter
from pathlib import Path

from . import audit_table, breadth, supplement
from .claim_report import AUDITS
from .queue import file_hash
from .receipts import digest


def candidates(part):
    refs, results, binding = breadth.fetch("coverage", breadth.PANEL[part])
    name = breadth.packet(part, refs, results, binding)
    checks = breadth.inspect_scope(name, refs, results)
    audit_table.export(name, refs, results)
    rows, votes, _ = audit_table.validated_votes(name)
    masks = {r["key"]: r["id"] for r in rows if r["group"] == "passed"}
    if masks.keys() != checks.keys():
        raise ValueError("Every breadth candidate requires two masked readings")
    records = []
    for r, result in zip(refs, results, strict=True):
        if "checked" in result:
            key = r["item"]
            records.append(
                supplement.Candidate(r, result, checks[key], name, masks[key], votes[key])
            )
    metadata = dict(
        workflow=file_hash(Path(__file__)),
        sample=file_hash(AUDITS / (name + ".json")),
        audit=file_hash(AUDITS / (name + "-results.json")),
        scope_trial=file_hash(AUDITS / (name + "-scope.json")),
        judgments=file_hash(breadth.scope_file(name)),
        output=file_hash(Path(supplement.__file__)),
    )
    return records, metadata


def decisions(records):
    """Publish masked scope dispositions for all passed drafts, including every rejection."""
    full = ["id\tpool\troute\tmode\tscope\tcore_both\tfields_both\tall_both"]
    for c in records:
        if c.votes is None:
            raise ValueError("Missing review votes")
        a, b = c.votes
        row = [
            c.mask,
            c.ref["pool"],
            c.ref["route"],
            c.result["checked"]["mode"],
            c.scope["verdict"],
            str(a[3] * b[3]),
            str(a[2] * b[2]),
            str(a[4] * b[4]),
        ]
        full.append("\t".join(row))
    return ("\n".join([full[0], *sorted(full[1:])]) + "\n").encode()


def stage(part, write):
    stage_name = "breadth-" + part
    previous = []
    for name in breadth.PANEL:
        if name == part:
            break
        directory = supplement.DEST / ("breadth-" + name)
        if not directory.is_dir():
            raise ValueError("Previous stage not yet frozen")
        previous.extend(sorted(directory.glob("update-*.json")))
    state = supplement.load(previous)
    records, proof = candidates(part)
    child, files, manifest = supplement.build(state, records, individual=True)
    table = decisions(records)
    files["assessments.tsv"] = table
    manifest["files"]["assessments.tsv"] = digest(table)
    manifest.update(
        stage=stage_name,
        proof=proof,
        scope=dict(Counter(c.scope["verdict"] for c in records)),
        individual=True,
    )
    supplement.store(supplement.DEST / stage_name, files, manifest, write=write)
    print(
        stage_name, manifest["counts"], manifest["scope"], len(child.pack.notes), manifest["child"]
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("part", choices=breadth.PANEL)
    cli.add_argument("--write", action="store_true")
    opts = cli.parse_args()
    stage(opts.part, opts.write)
