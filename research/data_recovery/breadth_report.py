"""Evaluate the fixed first coverage pass, keeping exploratory controls out of the qualification."""

import argparse
from collections import Counter
from pathlib import Path

from research.label_recovery.panel import check, same_or_new
from scripts.studio.field.decision_ledger import decode

from . import audit_table, breadth, entailment, expansion, public_audit, supplement, work
from .claim_report import AUDITS
from .queue import PARENT, file_hash
from .receipts import canonical

SUMMARY = AUDITS / "breadth.json"
HEAD = ("id", "pool", "route", "mode", "scope", "core_both", "fields_both", "all_both")
PLAN = Path(__file__).with_name("breadth-plan.md")


def reconcile(rows, votes, output, *, control):
    passed = {k for k, row in rows.items() if row["group"] == "passed"}
    check(passed == output.keys(), "Missing or unexpected scope assessment")
    for k, entry in output.items():
        a, b = votes[k]
        check(
            entry["pool"] == rows[k]["origin"]
            and entry["mode"] == rows[k]["mode"]
            and entry["route"] in ({"prioritize", "audit", "retain"} if control else {"prioritize"})
            and entry["scope"] in {"ok", "truncated", "schema", "transport", *entailment.CRITERIA}
            and [entry[p] for p in HEAD[-3:]] == [str(a[i] * b[i]) for i in (3, 2, 4)],
            "Incorrect masked assessment",
        )


def panel(part):
    name = "breadth-" + part
    source, report, rows, votes = public_audit.audit(name)
    folder = supplement.DEST / name
    manifest_path = folder / "manifest.json"
    manifest = decode(manifest_path.read_bytes())
    summary = AUDITS / (name + "-scope.json")
    readings = decode(summary.read_bytes())
    proof = manifest["proof"]
    sections = breadth.PANEL[part]
    size = sum(take * expansion.WIDTH if k == "priority" else 1334 for k, _, take in sections)
    check(
        source["protocol"] == file_hash(PLAN)
        and source["sections"] == [list(x) for x in sections]
        and source["rows"] == size
        and source["batch"] == file_hash(expansion.PUBLIC / "coverage.json")
        and source["outcome"] == report["outcome"]
        and source["method"] == work.method()
        and source["workflow"] == file_hash(Path(breadth.__file__))
        and source["evaluation"] == file_hash(Path(entailment.__file__)),
        "Changed breadth study",
    )
    check(
        manifest["individual"] is True
        and manifest["stage"] == name
        and manifest["baseline"] == PARENT
        and proof["scope_trial"] == file_hash(summary)
        and proof["audit"] == readings["input"] == file_hash(AUDITS / (name + "-results.json"))
        and proof["sample"] == report["sha256"]["packet_seal"]
        and proof["judgments"] == readings["scope"],
        "Changed scope study",
    )
    decisions = public_audit.table(
        folder / "assessments.tsv", manifest["files"]["assessments.tsv"], HEAD
    )
    reconcile(rows, votes, decisions, control=part == "a")
    ok = [k for k, r in decisions.items() if r["scope"] == "ok"]
    counts = manifest["counts"]
    check(
        readings["agreement"] == audit_table.by_group(ok, votes)
        and readings["qualified"] is audit_table.test_rule(readings["agreement"])
        and len(decisions) == report["groups"]["all"]["passed"]
        and report["agreement"]["held"]["all_three"]["n"]
        == min(24, report["groups"]["all"]["proposed"] - len(decisions))
        and manifest["scope"] == Counter(r["scope"] for r in decisions.values())
        and counts["passed"] + counts.get("repeated_claim", 0)
        == readings["agreement"]["all_three"]["both_yes"]
        and counts.get("held", 0) + counts["passed"] + counts.get("repeated_claim", 0)
        == len(decisions),
        "Incorrect panel outcome",
    )
    graded = {k: {**rows[k], **decision} for k, decision in decisions.items()}
    return graded, votes, report["groups"]["all"], file_hash(manifest_path)


def summarize(data, votes):
    retained = [k for k, r in data.items() if r["scope"] == "ok"]
    excluded = [k for k, r in data.items() if r["scope"] != "ok"]
    return {
        "scope": dict(Counter(r["scope"] for r in data.values())),
        "before": audit_table.by_group(data, votes) if data else {},
        "after": audit_table.by_group(retained, votes) if retained else {},
        "held": audit_table.by_group(excluded, votes) if excluded else {},
    }


def aggregate():
    selected, votes, panels = {}, {}, {}
    stats = Counter()
    for part in breadth.PANEL:
        data, pairs, inputs, seal = panel(part)
        check(not (votes.keys() & pairs.keys()), "Repeated mask")
        votes.update(pairs)
        selected.update(data)
        stats.update(inputs)
        panels[part] = {"manifest": seal, "counts": inputs, **summarize(data, pairs)}
    priority = {k: r for k, r in selected.items() if r["route"] == "prioritize"}
    other = {k: r for k, r in selected.items() if r["route"] != "prioritize"}
    primary = summarize(priority, votes)
    check(stats["drawn"] == 5632 + 1334 and stats["passed"] == len(selected), "Incomplete coverage")
    return dict(
        protocol=file_hash(PLAN),
        method=work.method(),
        counts=dict(stats),
        panels=panels,
        priority={"drawn": 5632, **primary},
        control={"drawn": 1334, **summarize(other, votes)},
        qualified=bool(primary["after"]) and audit_table.test_rule(primary["after"]),
    )


def verify(*, write=False):
    report = aggregate()
    raw = canonical(report) + b"\n"
    if write:
        same_or_new(SUMMARY, raw)
    check(SUMMARY.read_bytes() == raw, "Breadth summary changed")
    return report


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--write", action="store_true")
    results = verify(**vars(cli.parse_args()))
    print("Qualified:", results["qualified"], results["counts"])
    for group in ("priority", "control"):
        for stage in ("before", "after", "held"):
            print(
                group, stage, [(k, r["both_yes"], r["n"]) for k, r in results[group][stage].items()]
            )
