"""Rebuild the first-person gameplay study from public counts and masked votes offline."""

import argparse
from collections import Counter
from decimal import Decimal
from html import escape
from pathlib import Path

from research.label_recovery.panel import check

from . import audit_table, index_report, personal_audit
from . import personal_trial as trial

REPORT = Path("docs/v05/data/personal-actions.md")
CHART = REPORT.with_suffix(".svg")
SOURCE = "../../../research/data_recovery"
GROUPS = {"pass": "Model approvals", "held": "Held controls"}
TAGS = {"linked-cue": "With connective", "person": "Without connective"}


def charges(run):
    cost = run["incremental"]
    estimate = cost["estimate"]
    confirmed, reserved, upper = (
        Decimal(estimate[k + "_cny"]) for k in ("confirmed", "reserved", "upper")
    )
    check(
        all(v.is_finite() and v >= 0 for v in (confirmed, reserved, upper))
        and confirmed + reserved == upper,
        "Invalid first-person reading cost",
    )
    return Counter(
        drafts=cost["stages"]["personal-draft"],
        checks=cost["stages"].get("personal-check", 0),
        calls=estimate["attempts"],
        unfinished=estimate["non_stop"],
        unresolved=run["outcomes"].get("transport", 0),
        confirmed=confirmed,
        reserved=reserved,
        upper=upper,
    )


def cost_row(label, c):
    return (
        f"| {label} | {c['drafts']:,} | {c['checks']:,} | {c['calls']:,} | "
        f"{c['unfinished']:,} | {c['unresolved']:,} | {c['confirmed']:.8f} | {c['reserved']:.8f} |"
    )


def outcomes_row(label, counts):
    invalid = sum(counts[k] for k in ("shape", "anchors", "schema", "unsafe", "incomplete"))
    veto = sum(counts[k] for k in personal_audit.VETO)
    return (
        f"| {label} | {counts.total():,} | {counts['skipped']:,} | {invalid:,} | "
        f"{counts['invalid-check'] + counts['invalid-card']:,} | {counts['transport']:,} | "
        f"{veto:,} | {counts['supported']:,} |"
    )


def scores(audit, group, tag, counts):
    details = audit["groups"].get(group, {}).get(tag, {})
    full = Counter(details.get("all_three", {}))
    stats = Counter(
        available=sum(counts[k] for k in personal_audit.VETO)
        if group == "held"
        else counts["supported"],
        graded=full["n"],
        core=details.get("supported_and_useful", {}).get("both_yes", 0),
        both=full["both_yes"],
        split=full["primary_only"] + full["secondary_only"],
        neither=full["both_no"],
    )
    check(
        stats["both"] + stats["split"] + stats["neither"] == stats["graded"]
        and stats["both"] <= stats["core"] <= stats["graded"] <= stats["available"]
        and (group == "held" or stats["graded"] == stats["available"]),
        "Incomplete first-person grades",
    )
    return stats


def vote_row(label, group, s):
    n, both = s["graded"], s["both"]
    coverage = f"{n:,}/{s['available']:,}" if s["available"] else "—"
    interval = "—"
    if n:
        low, high = audit_table.interval(both, n)
        interval = f"{low:.1%}–{high:.1%}"
    rate = f"{both:,} ({both / n:.1%})" if n else "—"
    return (
        f"| {label} | {GROUPS[group]} | {coverage} | {s['core']:,} | "
        f"{rate} | {interval} | {s['split']:,} | {s['neither']:,} |"
    )


def svg(cost, groups):
    ink, grey, periwinkle = "#191740", "#525778", "#c5c9ff"
    colors = ("#4e4bd3", "#ff9c40", "#c7cbdf")
    approved, held = groups["pass"], groups["held"]
    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="960" height="446" viewBox="0 0 960 446" role="img" aria-labelledby="title desc">',
        '<title id="title">First-person gameplay accounts in Steam reviews</title>',
        f'<desc id="desc">Flash read {cost["drafts"]:,} passages and checked {cost["checks"]:,} drafts. '
        f"Of {approved['graded']:,} model approvals, both AI readers fully endorsed {approved['both']:,}, "
        f"one endorsed {approved['split']:,} and neither endorsed {approved['neither']:,}. "
        f"Both found {approved['core']:,} supported and useful. "
        f"Of {held['graded']:,} graded controls, both endorsed {held['both']:,}, one endorsed {held['split']:,} "
        f"and neither endorsed {held['neither']:,}. All controls stayed out.</desc>",
        '<rect width="960" height="446" rx="20" fill="#f7f7ff"/>',
        '<path d="M20 0H940Q960 0 960 20V163H0V20Q0 0 20 0Z" fill="#191740"/>',
        '<g font-family="Arial, Helvetica, sans-serif">',
    ]

    def text(x, y, value, size=18, weight=400, color=ink, align="start"):
        parts.append(
            f'<text x="{x}" y="{y}" text-anchor="{align}" font-size="{size}" font-weight="{weight}" fill="{color}">{escape(value)}</text>'
        )

    text(32, 44, "First-person gameplay accounts", 29, 700, "#ffffff")
    text(928, 42, "FUNATLAS   /   v0.5", 16, 700, periwinkle, "end")
    for i, (count, label) in enumerate(
        (
            (cost["drafts"], "Passages"),
            (cost["checks"], "Drafts checked"),
            (approved["graded"], "Model approvals"),
            (approved["core"], "Useful & sourced"),
            (approved["both"], "All fields pass"),
        )
    ):
        x = 32 + 184 * i
        if i:
            parts.append(
                f'<path d="M{x - 44} 103h20m-7 -7 7 7-7 7" stroke="{periwinkle}" stroke-width="2.5" fill="none"/>'
            )
        text(
            x,
            110,
            f"{count:,}",
            29 if count >= 100_000 else 35,
            700,
            "#ffce74" if i == 4 else "#ffffff",
        )
        text(x, 140, label, 16, 600, periwinkle)

    text(32, 207, "How many AI readers fully endorsed each account?", 24, 700)
    text(32, 248, "GRADED PROPOSALS", 15, 700, grey)
    text(263, 248, "SHARE WITHIN EACH GROUP", 15, 700, grey)
    columns = (701, 810, 928)
    for x, label, color in zip(columns, ("BOTH", "ONE", "NEITHER"), colors, strict=True):
        width = {"BOTH": 71, "ONE": 60, "NEITHER": 98}[label]
        parts.append(
            f'<rect x="{x - width}" y="235" width="14" height="14" rx="2" fill="{color}"/>'
        )
        text(x, 248, label, 15, 700, grey, "end")

    for i, (key, label) in enumerate(GROUPS.items()):
        y = 287 + 67 * i
        group = groups[key]
        n = group["graded"]
        text(32, y, label, 19, 700)
        text(32, y + 23, f"{n:,} of {group['available']:,} graded", 16, 400, grey)
        left = 263
        for x, k, color in zip(columns, ("both", "split", "neither"), colors, strict=True):
            value = group[k]
            if value:
                width = value * 325 / n
                parts.append(
                    f'<rect x="{left:.3f}" y="{y - 8}" width="{width:.3f}" height="24" fill="{color}"/>'
                )
                left += width
            text(x, y, f"{value:,}", 21, 700, align="end")
            text(x, y + 23, f"{value / n:.1%}" if n else "—", 16, 400, grey, "end")
        if not n:
            text(263, y + 10, "No grades", 17, 400, grey)
    parts.append('<path d="M32 396H928" stroke="#d4d7f4" stroke-width="2"/>')
    text(
        32,
        427,
        "These are candidates. A separate check distinguishes decisions from milestones.",
        18,
    )
    return "\n".join([*parts, "</g>", "</svg>", ""])


def render(waves):
    waves = tuple(waves)
    check(waves and waves == trial.WAVES[: len(waves)], "Expected consecutive ranges from coverage")
    inputs, flows, grades, expenses = [], [], [], []
    receipts = set()
    cost = Counter()
    counts = {tag: Counter() for tag in (*trial.TAGS, "total")}
    votes = {tag: {group: Counter() for group in GROUPS} for tag in counts}

    def link(label, path):
        return f"[{label}]({SOURCE}/audits/{path.name})"

    for wave in waves:
        seal, summary, proposals, _, ratings, result = trial.paths(wave)
        frame, run = map(index_report.read_json, (seal, summary))
        charge = charges(run)
        receipt = run["incremental"]["receipts"]
        check(receipt not in receipts, "Repeated first-person receipt set")
        receipts.add(receipt)
        audit, _ = personal_audit.verified(wave)
        selected = frame["selected"]
        languages = Counter(selected["languages"])
        check(
            index_report.counts(languages, {"english", "schinese"}, sparse=True)
            and languages.total() == run["count"] == selected["count"]
            and type(selected["games"]) is int
            and 0 < selected["games"] <= selected["count"],
            "Inconsistent first-person selection",
        )
        inputs.append(
            f"| {link(wave, seal)} | {frame['retained']['count']:,} | {selected['count']:,} | "
            f"{selected['games']:,} | {languages['english']:,} | {languages['schinese']:,} | "
            f"{frame['strata']['linked-cue']:,} | {frame['strata']['person']:,} |"
        )
        flows.append(outcomes_row(link(wave, proposals), Counter(run["outcomes"])))
        for tag in counts:
            outcomes = Counter(run["outcomes"] if tag == "total" else run["strata"][tag])
            counts[tag].update(outcomes)
            for group in GROUPS:
                stats = scores(audit, group, tag, outcomes)
                votes[tag][group].update(stats)
                if tag == "total":
                    grades.append(vote_row(link(wave, ratings), group, stats))
        if wave == trial.FIRST:
            first = link(f"{audit['full']:,}", result)
            decision = "met" if audit["full"] >= 12 else "fell short of"
        cost.update(charge)
        expenses.append(cost_row(link(wave, summary), charge))

    for tag, label in TAGS.items():
        flows.append(outcomes_row(label, counts[tag]))
        grades.extend(vote_row(label, group, votes[tag][group]) for group in GROUPS)
    all_outcomes = counts["total"]
    overall = votes["total"]
    yes, held = overall["pass"], overall["held"]
    if len(waves) > 1:
        flows.append(outcomes_row("All", all_outcomes))
        grades.extend(vote_row("All", group, overall[group]) for group in GROUPS)
        expenses.append(cost_row("All", cost))
    selected = all_outcomes.total()
    report = f"""# Finding player actions in first-person reviews

**Two AI readers fully endorsed {yes["both"]:,} of {yes["graded"]:,} model approvals**
from {selected:,} first-person review passages ({yes["both"] / selected:.2%} of passages).
Both readers found {yes["core"]:,} supported and useful. Of those, {yes["core"] - yes["both"]:,}
still lacked agreement on the fields. Even an accurate account of progress
can leave the player's decision unclear. These are **candidates** for a
[separate check of gameplay responses](response-review.md).

![Model checks and paired AI endorsements of first-person gameplay accounts](personal-actions.svg)

The [first batch of existing notes](interaction-index.md) yielded 491 game
effects and 54 evaluations. None of those 545 links captured an action the
player took. This study asked directly about actions in a separate set
of previously unassigned review passages.

## Which reviews entered the study?

We started with passages that Gemini Decision 2 marked `retain`.
The [registered plan]({SOURCE}/personal-plan.md) excluded prior assignments,
controls and study material, including all 432 passages in the
[source diagnostic](player-actions.md). We selected every remaining
passage with a first-person expression.
A connective marks time, condition, reason or contrast. Games can recur
across ranges, so each game count applies only to its own row.

| Range | Retained pool | Selected | Games selected | English | Simplified Chinese | With connective | Without |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
{chr(10).join(inputs)}

The first range yielded {first} approvals with two full endorsements.
That {decision} the threshold of 12 for reading further ranges. The threshold
only tests feasibility. The [earlier procedures](action-comparison.md)
remain unqualified for automatic acceptance.

## What did the model check?

DeepSeek Flash could propose at most one English account per passage.
Each draft needed separate excerpts for the situation and the action.
Flash then made {cost["checks"]:,} checks against the original passages
in new conversations. Each range row counts a passage once. Invalid drafts include
unfinished replies and failures of format, safety or source matching.
Invalid checks include unusable responses and malformed final records.
Unresolved calls can occur at either step. The two connective rows
regroup the same passages across ranges.

| Range or group | Passages | Skipped | Invalid draft | Invalid check | Unresolved | Vetoed | Approved |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
{chr(10).join(flows)}

Vetoes count the first failed check in order. A proposal also needed
a matching topic after all six checks passed.

| Actor | Action | Situation | Link | Precision | Usefulness | No topic |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| {all_outcomes["check-actor"]:,} | {all_outcomes["check-act"]:,} | {all_outcomes["check-situation"]:,} | {all_outcomes["check-link"]:,} | {all_outcomes["check-precision"]:,} | {all_outcomes["check-useful"]:,} | {all_outcomes["no-topic"]:,} |

## How often did the readers endorse an account?

Two AI readers independently graded each packet of up to 220 proposals
without seeing the verdicts. Packets mixed every approval with a sample
of up to one veto per four approvals. Under the [rubric]({SOURCE}/rubrics/personal.md),
**core** requires both readers to endorse source support and design
usefulness. **Full** also requires both to endorse every field. A split
means just one reader gave full endorsement. Neither means both withheld it.

Graded shows the number reviewed out of all proposals with that verdict.
Percentages and descriptive 95% Wilson intervals use only graded cases.
A dash indicates an empty denominator.

| Range or group | Verdict | Graded | Core | Full | 95% interval for full | Split | Neither |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
{chr(10).join(grades)}

The audit withheld {yes["graded"] - yes["both"]:,} model approvals. All vetoes
stayed out, including {held["both"]:,} fully endorsed controls. The controls
cannot measure missed actions among skipped passages. Readers can share
errors. The counts describe judgments on self-reports. They cannot establish
how often players take an action, why they chose it or what caused it.
Publication requires separate source and uniqueness checks.

## What did the additional readings cost?

Receipt summaries put the estimated Flash charges plus reserves at
**{cost["upper"]:.8f} CNY**. The totals include unfinished replies and
any reserves for unresolved calls. They exclude collection, the original
Gemini screen and the separate AI readers.

| Range | Draft calls | Check calls | All calls | Unfinished | Unresolved | Estimated CNY | Reserved CNY |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
{chr(10).join(expenses)}

Run `python -m research.data_recovery.personal_report {" ".join(waves)} --check`
from the checkout to verify the public summaries, replay the masked votes
and compare this page and its figure offline. Use `--write` to regenerate
both files. Raw reviews and individual provider receipts remain private.
"""
    return report, svg(cost, overall)


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    cli.add_argument(
        "waves", nargs="+", choices=trial.WAVES, help="Consecutive ranges from coverage"
    )
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--write", action="store_true")
    mode.add_argument("--check", action="store_true")
    args = cli.parse_args(argv)
    for path, text in zip((REPORT, CHART), render(args.waves), strict=True):
        raw = text.encode()
        if args.write:
            path.write_bytes(raw)
        check(path.read_bytes() == raw, f"Stale gameplay study file {path}")
        print(path)


if __name__ == "__main__":
    main()
