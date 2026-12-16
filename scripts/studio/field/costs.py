"""Reconcile the same fieldwork requests by token type and discovery group."""

from collections import Counter

from funatlas.studio.billing import SCALE
from funatlas.studio.usage import token_charges, token_costs

from .allocation import allocate, priced_units, receipt_totals
from .audit import lines, require


def token_breakdown(calls, total):
    charges = Counter()
    units = 0
    for call in calls.values():
        ceiling, amount = priced_units(call)
        units += amount
        usage = call.usage
        charges.update(
            token_charges(
                usage.prompt_tokens,
                usage.prompt_cache_hit_tokens,
                usage.completion_tokens,
                at_peak=amount == ceiling,
            )
        )
    require(units / SCALE == total, "Field token charges do not reconcile")
    return token_costs(charges, units)


def genres_for_requests(root, plans, stages, pack):
    """A joint check across samples may still belong to a single discovery group."""
    owners = allocate(root, plans, stages, labeler=lambda plan: pack.genres[plan["app"]])
    for stage in ("comparisons", "chronology"):
        for row in lines(root / (stage + ".jsonl")):
            app = row["app"] if stage == "comparisons" else pack.apps[row["change"]]
            group = pack.genres[app]
            for call in row["calls"]:
                key = call["input_sha256"]
                require(stages[key] == stage, "Unexpected stage for a comparison request")
                if owners[key] == stage:
                    owners[key] = group
                elif owners[key] != group:
                    owners[key] = "shared"
    require(set(owners.values()) <= set(pack.genres.values()) | {"shared"}, "Unassigned charge")
    return owners


def pipeline(root, plans, calls, stages, labels, pack):
    totals = receipt_totals(calls, stages, samples=labels)
    groups = genres_for_requests(root, plans, stages, pack)
    grouped = receipt_totals(calls, groups)
    require(
        all(grouped[k] == totals[k] for k in grouped if k != "by_stage"),
        "Discovery group charges do not reconcile",
    )
    totals["by_genre"] = grouped["by_stage"]
    totals["token_costs"] = token_breakdown(calls, totals["estimated_cny"])
    return totals
