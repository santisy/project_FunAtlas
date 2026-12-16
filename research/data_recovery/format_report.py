"""Rebuild the missing-field diagnostic from blinded grades and aggregate receipts."""

import argparse
from decimal import Decimal
from pathlib import Path

from research.label_recovery.panel import check
from scripts.studio.field.decision_ledger import decode

from . import format_audit, format_trial

REPORT = Path("docs/v05/data/format-recovery.md")


def case(domain, part):
    name = f"format-{domain}-{part}"
    receipt, _, _, _ = format_audit.paths(name)
    frame = decode(receipt.read_bytes())
    results = format_audit.public(name)["groups"]
    reads = results["candidate"]
    n = reads["support"]["n"]
    outcomes = frame["outcomes"]
    recorded = frame["cost"]
    cost = recorded["estimate"]
    selected = frame["selected"]
    check(
        n == outcomes["supported"]
        and selected == sum(outcomes.values())
        and cost["attempts"] == sum(recorded["stages"].values()) == sum(cost["status"].values())
        and cost["attempts"] == cost["distinct_requests"]
        and 0 <= cost["cached_tokens"] <= cost["prompt_tokens"]
        and cost["generated_tokens"] >= 0
        and Decimal(cost["confirmed_cny"]) + Decimal(cost["reserved_cny"])
        == Decimal(cost["upper_cny"])
        and recorded["stages"]["metadata-completion" if domain == "review" else "news-numbered"]
        == selected
        and selected
        == (
            min(frame["counts"]["eligible"], format_trial.STUDIES[part][2])
            if domain == "review"
            else frame["counts"]["eligible"]
        ),
        "Incomplete format trial",
    )
    full = reads["all_three"]
    core = reads["supported_and_useful"]
    path = "../../../research/data_recovery/audits/" + name
    held = results.get("held", {}).get("all_three", {})
    low, high = full["both_interval95"]
    title = domain.capitalize() + " " + part
    row = (
        f"| [{title}]({path}.json) | {frame['population']:,} | {frame['counts']['eligible']:,} | "
        f"{selected:,} | {n} | {core['both_yes']} | {full['both_yes']} | "
        f"{cost['confirmed_cny']} | {cost['reserved_cny']} |"
    )
    detail = (
        f"**{title}.** The two readers endorsed {full['both_yes']}/{n} candidates on all "
        f"dimensions (descriptive 95% Wilson interval {low:.1%} to {high:.1%}). "
        f"Of the held controls, {held.get('both_yes', 0)}/{held.get('n', 0)} received both endorsements. "
        f"The extra {cost['attempts']:,} Flash calls used {cost['prompt_tokens']:,} input tokens "
        f"({cost['cached_tokens']:,} cached) and {cost['generated_tokens']:,} output tokens. "
        f"[Masked votes]({path}-votes.tsv) · [Agreement]({path}-assessment.json)"
    )
    return row, detail


def render(confirm=()):
    frames = [
        case(domain, part)
        for part in format_trial.STUDIES
        for domain in ("review", "news")
        if part == "development" or domain in confirm
    ]
    table = "\n".join(r for r, _ in frames)
    text = "\n\n".join(d for _, d in frames)
    return f"""# When the model returns incomplete fields

A malformed response leaves an open question. The [registered experiment](../../../research/data_recovery/format-plan.md)
preserves the original failure and changes only how the missing information is requested.
No record is released by this experiment.

For reviews, the writer sometimes supplied a single rule without classification or
text anchors. The test fixes that clause and asks for its missing fields. The answer
can still be a refusal. For announcements, the reviewer sometimes returned the
labels themselves when asked to judge each label. The test gives those questions
numbers and requires an explicit verdict for each one. All source and attribution
checks still apply. Earlier readings and negative verdicts are excluded.

## What the extra call recovered

The frame counts all original inputs in the study range. Eligible counts failures
of the specified shape. Tested is the number selected for another attempt.
Passed counts complete machine checks. Core requires both masked AI readers to
endorse support and usefulness. Full also requires both to endorse all fields.

| Arm | Frame | Eligible | Tested | Passed | Core | Full | Flash CNY | Held CNY |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
{table}

In development, 235 of 320 review clauses prompted a refusal when a second
request required the missing source evidence. Only 9 of the 320 ultimately
received two full endorsements. Numbered announcement checks produced 53
machine candidates from 61 cases, but 16 of the 53 lacked two full endorsements.
The difference illustrates how improving the response format can leave errors in
meaning, attribution and labels. The populations and the interventions differ.

{text}

## Limits

The original passages, original screening requests and earlier Flash checks were
replayed. Only the additional Flash calls are priced here. They also appear in the
overall operator ledger. The charges exclude reader time and compute. Both readers
can share biases. Intervals are conditional on the small candidate populations.
Repeated games and correlated judgments reduce their usefulness for extrapolation.
The selected cases cannot establish recall on all reviews or the effect of a
mechanic on enjoyment.
"""


def run(*, confirm=(), write=False):
    expected = render(confirm).encode("utf-8")
    if write:
        REPORT.write_bytes(expected)
    check(REPORT.read_bytes() == expected, "Regenerate the missing-field report")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--confirm", action="append", choices=("review", "news"), default=[])
    cli.add_argument("--write", action="store_true")
    run(**vars(cli.parse_args()))
