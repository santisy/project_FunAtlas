"""Release a checked block in an explicit edition, never autoplay it into a live service."""

import argparse
from collections import Counter
from pathlib import Path

from research.label_recovery.panel import check
from scripts.studio.field.decision_ledger import decode

from . import (
    audit_table,
    breadth_report,
    expansion,
    public_audit,
    public_edition,
    release_sample,
    supplement,
)
from .claim_report import AUDITS
from .queue import file_hash


def proof(name, source):
    return dict(
        workflow=file_hash(Path(__file__)),
        evaluation=file_hash(breadth_report.SUMMARY),
        sample=file_hash(AUDITS / (name + ".json")),
        audit=file_hash(AUDITS / (name + "-results.json")),
        judgments=source["scope"],
        output=file_hash(Path(supplement.__file__)),
    )


def validate_population(name, source, audit):
    wave, start, take = release_sample.GROUPS[name]
    manifest = decode((expansion.PUBLIC / (wave + ".json")).read_bytes())
    total = manifest["groups"]["priority"]["count"]
    width = expansion.WIDTH
    stop = start + take if take else (total + width - 1) // width
    quantity = min(stop * width, total) - start * width
    before, after = source["outcome"], source["final"]
    decisions = source["dispositions"]
    expected = Counter(before)
    expected["supported"] = decisions.get("ok", 0)
    expected.update({"scope-" + k: n for k, n in decisions.items() if k != "ok"})
    check(
        0 < quantity == source["rows"] == sum(before.values()) == sum(after.values())
        and all(source[k] == v for k, v in release_sample.protocol(name).items())
        and source["files"].keys() == {f"priority/result-{i:05d}.jsonl" for i in range(start, stop)}
        and sum(decisions.values()) == before["supported"]
        and expected == after == audit["outcome"],
        "Release population changed",
    )
    counts = audit["groups"]["all"]
    check(
        audit["agreement"]["passed"]["all_three"]["n"] == min(counts["passed"], 160)
        and audit["agreement"]["held"]["all_three"]["n"]
        == min(counts["proposed"] - counts["passed"], 40),
        "Unexpected follow-up sample size",
    )


def eligibility(initial, followup):
    """A failed threshold permits only individually and unanimously reviewed examples."""
    return "audited" if initial["qualified"] and followup["qualified"] else "sample-only"


def public(name, manifest):
    """Recompute the public admission rule; the operator separately replays all private checks."""
    check(name in release_sample.GROUPS and manifest["individual"] is False, "Unknown follow-up")
    initial = breadth_report.verify()
    source, audit, rows, pairs = public_audit.audit(name)
    validate_population(name, source, audit)
    selection = eligibility(initial, audit)
    decisions = source["dispositions"]
    counts = manifest["counts"]
    graded = audit["agreement"]["passed"]["all_three"]
    unsampled = decisions["ok"] - graded["n"] if selection == "audited" else 0
    check(
        manifest["proof"] == proof(name, source)
        and manifest["scope"] == decisions
        and manifest["admission"] == selection
        and counts["passed"] + counts.get("repeated_claim", 0) == graded["both_yes"] + unsampled
        and counts["held"] + counts["passed"] + counts.get("repeated_claim", 0)
        == sum(decisions.values()),
        "Unknown audit, qualification or admission totals",
    )
    return rows, pairs


def candidates(name, refs, results, checks, masks, pairs):
    index = {m["key"]: m["id"] for m in masks if m["group"] == "passed"}
    selected = []
    for ref, r in zip(refs, results, strict=True):
        key = r["key"]
        if key not in checks:
            continue
        check(ref["route"] == "prioritize", "Control in release cohort")
        mask = index.pop(key, None)
        selected.append(
            supplement.Candidate(
                ref, r, checks[key], name, mask or "unsampled", pairs[key] if mask else None
            )
        )
    check(not index and len(selected) == len(checks), "Incomplete release selections")
    return selected


def stage(name, previous, *, write=False):
    check(name in release_sample.GROUPS and name not in previous, "Invalid or repeated population")
    state, _, _ = public_edition.load((*public_edition.PANELS, *previous))
    initial = breadth_report.verify()
    refs, final, checks = release_sample.prepare(name)
    audit = audit_table.export(name, refs, final)
    masks, pairs, _ = audit_table.validated_votes(name)
    source = decode((AUDITS / (name + "-sources.json")).read_bytes())
    validate_population(name, source, audit)
    selection = eligibility(initial, audit)
    rows = candidates(name, refs, final, checks, masks, pairs)
    child, files, manifest = supplement.build(state, rows, individual=selection == "sample-only")
    manifest.update(
        stage=name,
        individual=False,
        admission=selection,
        proof=proof(name, source),
        scope=source["dispositions"],
    )
    public(name, manifest)
    supplement.store(supplement.DEST / name, files, manifest, write=write)
    replayed, _, counts = public_edition.replay(state, name)
    check(replayed.pack.revision == child.pack.revision, "Public replay mismatch")
    print(
        name,
        selection,
        manifest["counts"],
        "individual",
        counts[True],
        "unsampled",
        counts[False],
        manifest["child"],
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("name", choices=release_sample.GROUPS)
    cli.add_argument("--previous", nargs="*", choices=release_sample.GROUPS, default=[])
    cli.add_argument("--write", action="store_true")
    stage(**vars(cli.parse_args()))
