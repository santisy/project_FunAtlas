"""Reconcile the cost of whole requests with the sampling plans that needed them."""

from collections import Counter, defaultdict
from itertools import islice
from pathlib import Path

from funatlas.flash import Completion
from funatlas.studio.billing import SCALE, charged
from funatlas.studio.usage import peak

from .audit import lines, require, tsv
from .yield_report import review_bucket, sample_label


def allocate(
    root: Path, plans: dict, stages: dict[str, str], *, labeler=sample_label
) -> dict[str, str]:
    """Keep cross-sample charges separate. Never divide a bill among surviving notes."""
    owners: dict[str, str] = {}

    def attach(digest, label):
        if owners.setdefault(digest, label) != label:
            owners[digest] = "shared"

    receipts = lines(root / "receipts.jsonl")
    for plan in plans.values():
        label = labeler(plan)
        length = plan["receipt_rows"]
        require(type(length) is int and length >= 0, "Invalid receipt block size")
        count = 0
        found = []
        for row in islice(receipts, length):
            count += 1
            if "batch" in row:
                found.append(row["batch"])
                for call in row["calls"]:
                    attach(call["input_sha256"], label)
            else:
                (call,) = row.values()
                attach(call["input_sha256"], label)
        require(count == length and found == plan["batches"], "Misaligned sample receipts")
    require(next(receipts, None) is None, "Unallocated sample receipts")

    # A final response may cover multiple observations. Some upstream attempts
    # have no decision pointer at all, so retain the full block above.
    observations = {}
    for decision in tsv(root / "decisions.tsv"):
        plan = plans[int(decision["app"]), decision["stage"]]
        label = labeler(plan)
        observations[decision["key"]] = label
        for pointer in ("check", "verifier"):
            if key := decision[pointer]:
                require(owners[key] in {label, "shared"}, "Check belongs to another sample")
    for row in lines(root / "refinement.jsonl"):
        label = observations[row["key"]]
        for pointer in ("independent", "anchors"):
            if key := row.get(pointer):
                require(owners[key] in {label, "shared"}, "Refinement from another sample")
    for row in lines(root / "admission.jsonl"):
        for key, _ in row["judgments"]:
            attach(row["input_sha256"], observations[key])
    for row in lines(root / "precision.jsonl"):
        for check in row["checks"]:
            for call in check["calls"]:
                attach(call["input_sha256"], observations[row["key"]])
    for digest, stage in stages.items():
        if stage in {"comparisons", "chronology"}:
            attach(digest, stage)
    require(stages.keys() == owners.keys(), "Cost attribution requires every request once")
    return owners


def priced_units(c: Completion) -> tuple[int, int]:
    """Return the peak ceiling and time-based charge in integer ledger units."""
    require(c.requested_at.tzinfo is not None, "Missing receipt time zone")
    ceiling = charged(c)
    return ceiling, ceiling if peak(c.requested_at, set()) else ceiling // 2


def expansion_rows(root, pack, plans, calls, stages, labels, released, listing):
    """Keep prices and outcomes separate from what a first pass could have observed."""

    def separate(plan):
        if plan["stage"] == "supplement":
            return "supplement/" + str(plan["app"])
        return sample_label(plan)

    charges = Counter()
    for key, label in allocate(root, plans, stages, labeler=separate).items():
        sample, _, app = label.partition("/")
        require(sample == labels[key], "Supplemental request shared across titles")
        if sample == "supplement":
            charges[int(app)] += priced_units(calls[key])[1]
    documents, topics = defaultdict(set), defaultdict(set)
    kept, candidates = Counter(), Counter()
    for decision in tsv(root / "decisions.tsv"):
        app, stage = int(decision["app"]), decision["stage"]
        if stage not in ("steam", "supplement") or not review_bucket(decision["sample"]):
            continue
        candidates[app, stage] += 1
        if decision["outcome"] == "published":
            row = released[decision["key"]]
            require(row.app == app and row.source.channel == "review", "Incorrect review sample")
            kept[app, stage] += 1
            documents[app, stage].add(row.source.sha256)
            topics[app, stage].update(row.note.topics)

    for app, stage in sorted(plans):
        if stage != "supplement":
            continue
        volume = pack.catalog[app].reviews
        before = (app, "steam")
        after = (app, "supplement")
        yield {
            "app": app,
            "volume": volume if volume is not None else -1,
            "clear": int(listing[app] == "clear"),
            "windows": candidates[before],
            "documents": len(documents[before]),
            "topics": len(topics[before]),
            "passages": plans[after]["candidates"],
            "notes": kept[after],
            "added_documents": len(documents[after] - documents[before]),
            "added_topics": len(topics[after] - topics[before]),
            "units": charges[app],
        }


def receipt_totals(
    calls: dict[str, Completion], stages: dict[str, str], *, samples: dict[str, str] | None = None
):
    """Reprice unique public receipts, including unsuccessful checks and split attempts."""
    require(calls.keys() == stages.keys(), "Missing cost attribution")
    if samples is not None:
        require(calls.keys() == samples.keys(), "Missing sampling costs")
    steps = defaultdict(Counter)
    groups = defaultdict(Counter)
    for key, c in calls.items():
        ceiling, amount = priced_units(c)
        expense = Counter(
            unique_requests=1,
            prompt=c.usage.prompt_tokens,
            cached=c.usage.prompt_cache_hit_tokens,
            generated=c.usage.completion_tokens,
            truncated=int(c.finish != "stop"),
            truncated_cny=amount if c.finish != "stop" else 0,
            estimated_cny=amount,
            peak_cny=ceiling,
            off_peak_cny=ceiling // 2,
        )

        steps[stages[key]].update(expense)
        if samples is not None:
            groups[samples[key]].update(expense)

    def amounts(group):
        return {k: v / SCALE if k.endswith("_cny") else v for k, v in group.items()}

    total = Counter()
    for counts in steps.values():
        total.update(counts)
    result = {
        **amounts(total),
        "by_stage": {k: amounts(v) for k, v in sorted(steps.items())},
    }
    if samples is not None:
        require(sum(groups.values(), Counter()) == total, "Sampling costs do not reconcile")
        result["by_sample"] = {k: amounts(v) for k, v in sorted(groups.items())}
    return result
