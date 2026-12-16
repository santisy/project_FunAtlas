"""Reproduce the second Decision cutoff comparison from public files only."""

import argparse
import re
from collections import Counter, defaultdict
from pathlib import Path

from research.label_recovery.panel import check
from scripts.studio.field.decision_ledger import decode

from . import (
    atomic,
    audit_table,
    breadth,
    breadth_report,
    claim_audit,
    clauses,
    entailment,
    expansion,
    index_ablation,
    inventory,
    public_audit,
    reread,
    work,
)
from .claim_report import AUDITS, ENDPOINTS
from .queue import PARENT, file_hash
from .reading import CODES
from .receipts import canonical

REPORT = Path(__file__).resolve().parents[2] / "docs/v05/data/index-ablation.md"
COVERAGE = expansion.PUBLIC / "coverage.json"
STRATA = ("id", "group", "pool", "objection")
FILES = (".json", "-sources.json", "-results.json", "-ratings.tsv", "-strata.json", "-strata.tsv")
OBJECTIONS = index_ablation.OBJECTIONS
POOLS = {"fresh": "First draw", "extension": "Extension", "recover": "Recovery"}
ARMS = {"passed": "Extra", "held": "Held"}
METRICS = ("support", "supported_and_useful", "all_three")
REREAD = {"reread-" + x for x in (*reread.FAIL, "mode", "topic", "schema", "truncated")}
SCOPE = {"scope-" + x for x in (*entailment.CRITERIA, "schema", "truncated", "transport")}
INITIAL = {
    *OBJECTIONS,
    *REREAD,
    *atomic.STATUS[:-1],
    "supported",
    "transport",
    "no-scores",
    "skipped",
    "missing-actor",
    "shape",
    "witness",
    "schema",
    "truncated",
    "language-or-safety",
    "number",
    "verbatim",
    "sensitive",
}


def read_json(path):
    check(path.is_file() and not path.is_symlink(), "Missing or linked public file")
    raw = path.read_bytes()
    data = decode(raw)
    check(isinstance(data, dict) and raw == canonical(data) + b"\n", "Changed public JSON format")
    return data


def counts(table, keys, *, sparse=False):
    if sparse:
        return table.keys() <= keys and all(type(n) is int and n > 0 for n in table.values())
    return table.keys() == keys and all(type(n) is int and n >= 0 for n in table.values())


def development(inputs, control):
    """Panel A also included the 1,334 lower-scoring passage controls. Remove them exactly."""
    priority = breadth_report.verify()["priority"]
    controls = read_json(expansion.PUBLIC / "low-score-trace.json")
    files = {}
    outcomes = Counter()
    for part in breadth.PANEL:
        panel = read_json(breadth_report.AUDITS / f"breadth-{part}-sources.json")
        check(not files.keys() & panel["files"].keys(), "Overlapping breadth blocks")
        files.update(panel["files"])
        outcomes.update(panel["outcome"])
    outcomes.subtract(controls["complete"]["outcomes"])
    check(
        controls["files"].keys() == {f"control/result-{i:05d}.jsonl" for i in range(3)}
        and files == {**inputs["files"], **controls["files"]}
        and outcomes == Counter(inputs["outcome"])
        and priority["drawn"] == inputs["rows"]
        and priority["scope"]["ok"] == control,
        "Development frame differs from the breadth panels",
    )


def validate_source(part, source, report):
    start, take = index_ablation.PARTS[part]
    inputs, summary = source["input"], source["summary"]
    before, after = inputs["outcome"], source["outcome"]
    coverage = read_json(COVERAGE)
    priority = coverage["groups"]["priority"]
    size = take * expansion.WIDTH
    check(
        coverage["parent"] == PARENT
        and coverage["method"] == file_hash(Path(expansion.__file__))
        and coverage["protocol"] == file_hash(COVERAGE.parent.parent / "expansion-plan.md")
        and coverage["inventory"] == file_hash(inventory.MANIFEST)
        and coverage["audits"] == {m.SEAL.name: file_hash(m.SEAL) for m in expansion.HOLDOUTS}
        and coverage["width"] == expansion.WIDTH == 512
        and canonical(coverage["range"]) == canonical(expansion.SEGMENTS["coverage"]),
        "Changed coverage selection",
    )
    check(
        index_ablation.PARTS == {"development": (0, 11), "confirmation": (27, 8)}
        and source["protocol"] == file_hash(index_ablation.PLAN)
        and source["workflow"] == file_hash(Path(index_ablation.__file__))
        and source["scope"] == file_hash(Path(entailment.__file__))
        and inputs["wave"] == "coverage"
        and inputs["batch"] == file_hash(COVERAGE)
        and inputs["method"] == work.method()
        and canonical(source["range"]) == canonical([start, take])
        and (start + take) * expansion.WIDTH <= priority["count"]
        and inputs["files"].keys()
        == {f"priority/result-{i:05d}.jsonl" for i in range(start, start + take)}
        and type(inputs["rows"]) is int
        and inputs["rows"] == size,
        "Changed protocol or priority blocks",
    )
    check(
        counts(summary, {"screened", "control", "alternative", "continued", "extra"})
        and counts(before, INITIAL, sparse=True)
        and counts(after, REREAD | SCOPE | {"supported", "transport"}, sparse=True)
        and summary["screened"] == size == sum(before.values())
        and type(source["rows"]) is int
        and source["rows"]
        == summary["continued"]
        == sum(after.values())
        == sum(before.get(reason, 0) for reason in OBJECTIONS)
        and summary["control"] <= before.get("supported", 0)
        and summary["extra"] == after.get("supported", 0)
        and summary["alternative"] == summary["control"] + summary["extra"]
        and canonical(after) == canonical(report["outcome"]),
        "Inconsistent candidate or hold counts",
    )
    if part == "development":
        development(inputs, summary["control"])
    return priority


def validate_groups(source, report, rows, priority):
    """Match all population margins and ensure each masked subset fits its population."""
    n, extra = source["rows"], source["summary"]["extra"]
    groups = report["groups"]
    axes = {
        "origin": priority["pools"],
        "genre": priority["cohorts"],
        "language": priority["languages"],
    }
    check(
        "all" in groups
        and groups.keys()
        <= {"all", *priority["pools"], *priority["cohorts"], *priority["languages"]}
        and priority["pools"].keys() == POOLS.keys()
        and all(row["mode"] in clauses.PREFIX and row["topic"] in CODES for row in rows.values())
        and Counter(row["outcome"] for row in rows.values()) <= Counter(source["outcome"])
        and Counter(row["group"] for row in rows.values())
        == {"passed": min(200, extra), "held": min(40, n - extra)},
        "Unexpected groups, fields or draw sizes",
    )
    for group in groups.values():
        check(
            counts(group, {"drawn", "proposed", "checked", "reviewed", "passed"})
            and group["passed"]
            <= group["drawn"]
            == group["proposed"]
            == group["checked"]
            == group["reviewed"],
            "Incomplete low-score pipeline",
        )
    check(groups["all"]["drawn"] == n and groups["all"]["passed"] == extra, "Wrong totals")
    for field, limits in axes.items():
        sampled = Counter((row[field], row["group"]) for row in rows.values())
        check(
            all(row[field] in limits and row[field] in groups for row in rows.values())
            and all(
                sum(groups[k][metric] for k in limits if k in groups) == groups["all"][metric]
                for metric in ("drawn", "passed")
            ),
            "Inconsistent population margins",
        )
        for name in limits.keys() & groups.keys():
            group = groups[name]
            check(
                sampled[name, "passed"] <= group["passed"]
                and sampled[name, "held"] <= group["drawn"] - group["passed"]
                and 0 < group["drawn"] <= limits[name],
                "Sample exceeds population",
            )


def stratify(rows, votes, labels, before):
    check(labels.keys() == rows.keys() == votes.keys(), "Unpaired strata")
    groups = defaultdict(list)
    objections = Counter()
    for key, row in rows.items():
        label = labels[key]
        reason = label["objection"]
        check(
            label["pool"] == row["origin"]
            and label["group"] == row["group"]
            and reason in OBJECTIONS,
            "Changed pool, group or objection",
        )
        objections[reason] += 1
        for field in ("pool", "objection"):
            groups[row["group"] + "-" + label[field]].append(key)
    check(objections <= Counter(before), "Too many sampled objections")
    return {k: audit_table.by_group(ids, votes) for k, ids in groups.items()}


def masked(paths, sample, report, strata):
    """Rebuild the packet-to-grade chain using the same masked vote parser as the breadth audit."""
    hashes = report["sha256"]
    parent = paths["-sources.json"]
    check(
        sample["parents"] == {parent.name: file_hash(parent)}
        and sample["code"] == file_hash(Path(claim_audit.__file__))
        and hashes.keys() == {"a", "b", "packet_seal", "ratings"}
        and hashes["packet_seal"] == file_hash(paths[".json"])
        and report["questions"] == list(ENDPOINTS)
        and strata["grades"] == file_hash(paths["-results.json"]),
        "Unbound grades",
    )
    rows = public_audit.table(paths["-ratings.tsv"], hashes["ratings"], public_audit.HEAD)
    votes, scores = public_audit.reconstruct(rows)
    labels = public_audit.table(paths["-strata.tsv"], strata["strata"], STRATA)
    check(
        list(labels) == list(rows) == sorted(rows)
        and canonical(sample["counts"]) == canonical(Counter(row["group"] for row in rows.values()))
        and canonical(report["agreement"]) == canonical(scores)
        and report["qualified"] is audit_table.test_rule(scores["passed"]),
        "Masked readings do not reproduce",
    )
    return rows, labels, votes


def panel(part):
    name = index_ablation.label(part)
    paths = {suffix: AUDITS / (name + suffix) for suffix in FILES}
    check(all(p.is_file() and not p.is_symlink() for p in paths.values()), "Incomplete audit")
    source = read_json(paths["-sources.json"])
    sample = read_json(paths[".json"])
    report = read_json(paths["-results.json"])
    strata = read_json(paths["-strata.json"])
    rows, labels, votes = masked(paths, sample, report, strata)
    private = [
        source["trace"],
        *source["input"]["files"].values(),
        sample["mapping"],
        sample["packet"],
        report["sha256"]["a"],
        report["sha256"]["b"],
    ]
    check(
        all(isinstance(h, str) and re.fullmatch("[a-f0-9]{64}", h) for h in private)
        and len(set(private)) == len(private),
        "Missing or repeated private digest",
    )
    priority = validate_source(part, source, report)
    validate_groups(source, report, rows, priority)
    groups = stratify(rows, votes, labels, source["input"]["outcome"])
    check(canonical(strata["groups"]) == canonical(groups), "Stratified votes do not reproduce")
    return dict(
        source=source,
        groups=report["groups"],
        scores=report["agreement"],
        strata=groups,
        seal=file_hash(paths["-strata.json"]),
        masks=set(rows),
        digests=set(private),
    )


def quality(scores):
    if not scores:
        return "— | — | —"
    cells = []
    for question in METRICS:
        row = scores[question]
        n, yes = row["n"], row["both_yes"]
        low, high = row["both_interval95"]
        cells.append(f"{yes}/{n} · {yes / n:.1%} ({low * 100:.1f}–{high * 100:.1f})")
    return " | ".join(cells)


def gate(data):
    if data is None:
        return (
            "**Confirmation pending.** The development readings cannot establish whether "
            "the prospective requirements are met."
        )
    extra = data["scores"]["passed"]
    core, full = extra["supported_and_useful"], extra["all_three"]
    n = core["n"]
    verdict = "met" if audit_table.test_rule(extra) else "missed"
    return (
        f"**Confirmation {verdict} the registered requirements.** Across {n} extra candidates, "
        f"both readers endorsed the core of {core['both_yes']} ({core['both_yes'] / n:.1%}) "
        f"and the full record for {full['both_yes']} ({full['both_yes'] / n:.1%})."
    )


def describe(part, data):
    source = data["source"]
    before, after = source["input"]["outcome"], source["outcome"]
    s = source["summary"]
    passed, held = (data["scores"][k]["all_three"] for k in ARMS)
    reread_holds = sum(after.get(key, 0) for key in REREAD | {"transport"})
    scope_holds = sum(after.get(key, 0) for key in SCOPE)
    prefix = f"../../../research/data_recovery/audits/index-{part}"
    core = data["scores"]["passed"]["supported_and_useful"]
    lines = [
        f"## {part.title()}",
        "",
        f"Of {s['continued']:,} low-scoring drafts, {reread_holds:,} stopped at the blind reread "
        f"and {scope_holds:,} at the scope check. The remaining **{s['extra']:,}** "
        f"({s['extra'] / s['continued']:.1%}) became extra candidates. They make up "
        f"{s['extra'] / s['alternative']:.1%} of all candidates without the cutoff.",
        "",
        f"Among the extra candidates, **{passed['n'] - passed['both_yes']} of {passed['n']}** "
        f"lacked two full endorsements. Both readers withheld full endorsement on "
        f"{passed['both_no']} and split on {passed['n'] - passed['agree']}. "
        f"Of the {core['both_yes']} with two core endorsements, "
        f"{core['both_yes'] - passed['both_yes']} had a field that at least one reader rejected. "
        f"The draw left {s['extra'] - passed['n']} extra candidates outside the audit. "
        f"Among held drafts, {held['both_yes']}/{held['n']} received two full endorsements.",
        "",
        "| Group | Support | Core | Full |",
        "| --- | ---: | ---: | ---: |",
    ]
    for group, title in ARMS.items():
        lines.append(f"| **{title}** | {quality(data['scores'][group])} |")
    mode = data["strata"].get("passed-low-mode")
    if mode:
        full = mode["all_three"]
        lines.extend(
            [
                "",
                f"The classifier first objected to reporting mode on {before['low-mode']:,} drafts. "
                f"The extra sample contained {full['n']} of them, of which {full['both_yes']} "
                "received two full endorsements. Such subgroup results cannot establish a new cutoff.",
            ]
        )
    lines.extend(
        [
            "",
            "| First low score | Drafts continued | Extra or held | Support | Core | Full |",
            "| --- | ---: | --- | ---: | ---: | ---: |",
        ]
    )
    for reason in OBJECTIONS:
        for group, title in ARMS.items():
            score = data["strata"].get(group + "-" + reason)
            cells = quality(score)
            label = reason.removeprefix("low-").title()
            total = f"{before.get(reason, 0):,}" if group == "passed" else ""
            lines.append(f"| {label} | {total} | {title} | {cells} |")
    lines.extend(
        [
            "",
            "| Pool | Extra or held | All in group | Support | Core | Full |",
            "| --- | --- | ---: | ---: | ---: | ---: |",
        ]
    )
    for pool, label in POOLS.items():
        counts = data["groups"].get(pool, {"drawn": 0, "passed": 0})
        for group, title in ARMS.items():
            size = counts["passed"] if group == "passed" else counts["drawn"] - counts["passed"]
            score = data["strata"].get(group + "-" + pool)
            cells = quality(score)
            lines.append(f"| {label} | {title} | {size:,} | {cells} |")
    lines.extend(
        [
            "",
            f"[Input counts]({prefix}-sources.json) · [Draw]({prefix}.json) · "
            f"[Masked ratings]({prefix}-ratings.tsv) · [Results]({prefix}-results.json) · "
            f"[Strata]({prefix}-strata.tsv) · [Stratified results]({prefix}-strata.json)",
            "",
            f"<!-- SHA-256 index-{part}-strata.json {data['seal']} -->",
            "",
        ]
    )
    return lines


def render(frames):
    initial = frames["development"]
    counts = initial["source"]["summary"]
    full = initial["scores"]["passed"]["all_three"]
    low, high = full["both_interval95"]
    lines = [
        "# What does the second Decision cutoff exclude?",
        "",
        f"In development, removing the cutoff raised the number of candidates from "
        f"{counts['control']:,} to {counts['alternative']:,}. Both readers fully endorsed "
        f"**{full['both_yes']} of {full['n']}** sampled additions "
        f"({full['both_yes'] / full['n']:.1%}). The 95% interval runs from {low:.1%} to {high:.1%}, "
        "including rates below the 85% target.",
        "",
        gate(frames.get("confirmation")),
        "",
        "The [registered trial](../../../research/data_recovery/index-ablation-plan.md) "
        "keeps the first Decision passage screen. Both methods use the same draft, source "
        "anchors, first Flash check, blind reread and final scope check. The control also "
        "requires a high enough second Decision score. The alternative continues drafts "
        "with a valid low score. Missing scores, failed requests and unfinished checks "
        "stay on hold.",
        "",
        "The [earlier cost study](production-cost.md) motivated this test. The original "
        "outcomes for the [development panels](breadth.md) were already known. The "
        "4,096 priority passages in blocks 27–34 were reserved for confirmation before "
        "any output from those blocks was available. Block numbering starts at zero.",
        "",
        "## Candidate counts before masked review",
        "",
        "| Frame | Blocks | Priority passages | With cutoff | Without cutoff | Extra | Extra as % of passages |",
        "| --- | --- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for part, frame in frames.items():
        start, take = frame["source"]["range"]
        s = frame["source"]["summary"]
        lines.append(
            f"| {part.title()} | {start}–{start + take - 1} | {s['screened']:,} | {s['control']:,} "
            f"| {s['alternative']:,} | {s['extra']:,} | {s['extra'] / s['screened']:.1%} |"
        )
    lines.extend(
        [
            "",
            "Both counts include all control candidates. The difference measures extra "
            "machine candidates before review. No record enters an edition through this comparison.",
            "",
            "## How to read the results",
            "",
            "Two isolated AI readers judged a single masked draw of up to 200 extra candidates "
            "and 40 drafts still held by later checks per frame. Each cell shows joint endorsements "
            "over drafts read, the percentage and a descriptive 95% Wilson interval in percent. "
            "Support means the source backs the claim. Core also requires value to a designer. "
            "Full adds every supplied field. A split vote counts against endorsement.",
            "",
            "Only the **extra candidates in confirmation** count toward the registered rule. "
            "It requires at least **80** readings, **90%** joint core endorsement and **85%** "
            "joint full endorsement. It uses the observed rates. Meeting all three would support "
            "a separate test on unseen inputs. The rule makes no adoption or release decision.",
            "",
            "The [classifier](../../../research/data_recovery/precision.py) records the first "
            "score below its threshold, testing topic (0.25), reporting mode (0.25), "
            "scope (0.65) and design value (0.70) in that order. The objection and source pool "
            "tables describe the same readings. The public files give the total drafts continued "
            "for each objection but only identify the objection on sampled candidates.",
            "",
        ]
    )
    for part, frame in frames.items():
        lines.extend(describe(part, frame))
    lines.extend(
        [
            "## Limits and reproduction",
            "",
            "These passages were prioritized and games can recur. Related AI readers can "
            "share errors. The intervals treat drafts as independent and do not account for "
            "those dependencies or comparisons across many small groups. A handful of "
            "readings can leave a wide range of plausible rates. Unsampled candidates have "
            "unknown quality. The sampling rates differ, so pooling extra and held samples "
            "would give a misleading estimate for all drafts. The trial does not measure "
            "savings from skipping a classifier call.",
            "",
            "Run `python -m research.data_recovery.index_report` from the repository root "
            "to verify this report offline. It checks the public file hashes, coverage blocks, "
            "counts and paired votes, and recalculates each interval. The public files cannot "
            "verify the original text, private sampling keys or provider replies. Use "
            "`--write` to regenerate this page once the complete confirmation audit is available.",
            "",
        ]
    )
    return "\n".join(lines)


def report(*, write=False):
    frames = {"development": panel("development")}
    if any(AUDITS.glob("index-confirmation*")):
        confirmation = panel("confirmation")
        check(
            all(not confirmation[k] & frames["development"][k] for k in ("masks", "digests")),
            "Repeated masked reading or block across frames",
        )
        frames["confirmation"] = confirmation
    text = render(frames)
    if write:
        check(not REPORT.is_symlink(), "Linked report")
        REPORT.write_bytes(text.encode())
    check(REPORT.read_bytes() == text.encode(), "Stale cutoff report")
    return text


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--write", action="store_true", help="Regenerate the Markdown report")
    print(report(**vars(cli.parse_args())), end="")
