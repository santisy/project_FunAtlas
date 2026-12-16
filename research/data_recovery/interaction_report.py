"""Verify both interaction cohorts and reproduce the public study from masked ratings."""

import argparse
from decimal import Decimal
from pathlib import Path

from research.label_recovery.panel import check

from . import edition, index_report, interaction_audit, interactions
from .claim_report import AUDITS
from .queue import file_hash
from .receipts import canonical, digest

REPORT = Path("docs/v05/data/interactions.md")


def validate(part, seal, stats, audit, previous):
    n = {"development": 256, "confirmation": 803}[part]
    place = AUDITS / f"interactions-{part}-inputs.json"
    check(
        stats["input"] == file_hash(place)
        and seal["code"] == file_hash(Path(interactions.__file__))
        and seal["plan"] == file_hash(interactions.PLAN)
        and seal["part"] == part
        and seal["writer"] == digest(interactions.WRITER.encode())
        and seal["reader"] == digest(interactions.READER.encode())
        and seal["edition"] == edition.read("reach")[0]["revision"],
        "Interaction method or cohort changed",
    )
    if part == "confirmation":
        check(
            previous["populations"]["pass"] >= 40
            and seal["development"] == digest(canonical(previous)),
            "Missing development grades",
        )
    cost = stats["cost"]
    estimate = cost["estimate"]
    outcomes = stats["outcomes"]
    approvals = audit["populations"]["pass"]
    vetoes = audit["populations"]["veto"]
    checks = cost["stages"]["interaction-review"]
    blocked = outcomes.get("invalid-review", 0)
    check(
        n == stats["notes"] == sum(outcomes.values()) == cost["stages"]["interaction-highlight"]
        and set(stats["types"]) <= set(interactions.TYPES)
        and sum(stats["types"].values()) == approvals == outcomes["supported"]
        and vetoes == sum(outcomes.get(k, 0) for k in interactions.CHECKS)
        and approvals + vetoes + blocked <= checks <= n
        and checks - approvals - vetoes - blocked <= outcomes.get("transport", 0)
        and estimate["attempts"] == sum(estimate["status"].values()) == n + checks
        and 0 <= estimate["cached_tokens"] <= estimate["prompt_tokens"]
        and Decimal(estimate["confirmed_cny"]) + Decimal(estimate["reserved_cny"])
        == Decimal(estimate["upper_cny"]),
        "Inconsistent interaction counts",
    )


def score(row):
    n = row["n"]
    return f"{row['both_yes']}/{n} ({row['both_yes'] / n:.1%})"


def render():
    flows, grades = [], []
    previous = {}
    for part in ("development", "confirmation"):
        key = "interactions-" + part
        prefix = "../../../research/data_recovery/audits/" + key
        seal = index_report.read_json(AUDITS / (key + "-inputs.json"))
        stats = index_report.read_json(AUDITS / (key + ".json"))
        audit = interaction_audit.public(part)
        validate(part, seal, stats, audit, previous)
        previous = audit
        cost = stats["cost"]["estimate"]
        types = " | ".join(str(stats["types"].get(k, 0)) for k in interactions.TYPES)
        flows.append(
            f"| [{part.title()}]({prefix}.json) | {stats['notes']} | "
            f"{stats['cost']['stages']['interaction-review']} | "
            f"{audit['populations']['pass']} | {types} | "
            f"{cost['attempts']} | {cost['confirmed_cny']} | {cost['reserved_cny']} |"
        )
        for label, verdict in (("pass", "Approved"), ("veto", "Vetoed")):
            if label not in audit["groups"]:
                continue
            group = audit["groups"][label]
            full = group["all_three"]
            low, high = full["both_interval95"]
            grades.append(
                f"| [{part.title()}]({prefix}-votes.tsv) | [{verdict}]({prefix}-audit.json) | "
                f"{audit['populations'][label]} | {score(group['supported_and_useful'])} | "
                f"{score(full)} | {low:.1%}–{high:.1%} | {full['agree']}/{full['n']} |"
            )
    decision = (
        "Confirmation passed. This permits a separate study on later data."
        if previous["qualified"]
        else "Confirmation failed. The interaction index cannot be deployed."
    )
    return f"""# What happens after a game action?

**{decision}** This experiment adds zero records to search. The question
is whether we can expose an existing relationship without implying a
cause or changing the player's account.

For example, consider an illustrative note about a failed delivery.
Losing a ticket describes a game effect. Taking a shorter route on the
next attempt describes an action. Feeling reluctant to retry describes
an experience. Evidence of the first alone cannot establish the others.

## Two readings

The [registered cohort](../../../research/data_recovery/interactions-plan.md)
contains 1,059 review notes from the [reach edition](../../../eval/v05/editions/reach.json).
All lack an explicit condition and response field. DeepSeek Flash copied
two nonoverlapping spans from a note or abstained. Another Flash call
read the original passage alongside the note. A missing or uncertain
answer to any required check withheld the proposed link.

| Cohort | Notes | Second readings | Approved | System effect | Player action | Feeling | Calls | CNY estimated | CNY reserved |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
{chr(10).join(flows)}

The three types count model approvals before audit. A permission,
obligation or suggestion does not document what a player actually did.
Counts describe the selected notes and the extraction method. They do
not measure how often any response occurs.

## Independent assessment

Two isolated AI readers assessed a shuffled sample without the model
verdict. Core endorsement requires both to judge the link supported and
useful to a designer. Full endorsement also requires accurate boundaries
and type. Agreement includes cases where neither reader fully endorsed
the proposal. Intervals are descriptive 95% Wilson intervals on joint
full endorsement. The strata were sampled separately.

| Cohort | Verdict | Population | Core | Full | Interval | Agreement |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
{chr(10).join(grades)}

Only approved confirmation proposals count toward the thresholds of
120 or more audited, 90% core and 85% full. Vetoed proposals measure
opportunities the second reading may have missed. Both readers can
make the same mistake. This study measures agreement with the source
and does not establish user preference or causal effects.

Recompute the masked results and check the receipts from the checkout
with `python -m research.data_recovery.interaction_report`. Operators
with authorized captures can replay `research.data_recovery.interaction_audit`
for each cohort.
"""


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--write", action="store_true")
    args = cli.parse_args()
    body = render()
    if args.write:
        REPORT.write_text(body)
    check(REPORT.read_bytes() == body.encode(), "Stale interaction report")
    print(REPORT)
