"""Price the matched routing comparison from completed receipts."""

from collections import Counter

from funatlas.studio.billing import SCALE
from funatlas.studio.usage import peak, token_charges, token_costs
from research.label_recovery.panel import same_or_new
from scripts.studio.field.decision_ledger import usd

from .decision_pass import PRIVATE
from .filter_draw import PUBLIC
from .queue import file_hash
from .receipts import Cache, canonical, unpack
from .run import read_lines
from .screen_report import read_public


def quote(rows):
    charges = Counter()
    flash = Counter()
    google = Counter()
    for r in rows:
        google.update(
            checks=int(bool(r.get("independent"))),
            check_tokens=r.get("independent", {}).get("tokens", 0),
            screen_tokens=r["screen_tokens"],
        )
        for reply in r["replies"]:
            u = reply.usage
            at_peak = peak(reply.requested_at, set())
            costs = token_charges(
                u.prompt_tokens, u.prompt_cache_hit_tokens, u.completion_tokens, at_peak=at_peak
            )
            charges.update(costs)
            flash.update(
                calls=1,
                prompt=u.prompt_tokens,
                cached=u.prompt_cache_hit_tokens,
                generated=u.completion_tokens,
                truncated=int(reply.finish != "stop"),
                peak_calls=int(at_peak),
            )
    units = sum(charges[k] for k in ("input_miss_cny", "input_hit_cny", "output_cny"))
    return {
        "items": len(rows),
        "accepted": sum(r["ok"] for r in rows),
        "reference": dict(Counter(r["reference"] for r in rows)),
        "accepted_reference": dict(Counter(r["reference"] for r in rows if r["ok"])),
        "flash": dict(flash),
        "estimated_cny": units / SCALE,
        "by_token": token_costs(charges, units),
        "google": dict(google),
        "screen_usd": usd(google["screen_tokens"]),
        "checks_usd": usd(google["check_tokens"]),
    }


def price(phase, first=False):
    if first and phase != "study":
        raise ValueError("The initial workflow only ran in development")
    records = read_public(phase)
    path = PRIVATE / ("paired-study.jsonl" if first else f"specific-{phase}.jsonl")
    decisions = PRIVATE / f"decision-{phase}.jsonl"
    raw = list(read_lines(path))
    observed = set()
    with Cache().db() as db:
        for ref, row, scr in zip(records, raw, read_lines(decisions), strict=True):
            if scr["key"] != row["key"] or scr["tokens"] != ref["tokens"]:
                raise ValueError("Decision mismatch")
            if not first and scr["request"] != row["screen"]:
                raise ValueError("Receipt changed")
            ids = [row[k] for k in ("request", "check_request", "final_request") if k in row]
            if not ids or observed.intersection(ids) or len(ids) != len(set(ids)):
                raise ValueError("Missing or reused downstream receipts")
            observed.update(ids)
            row["replies"] = [
                unpack(db.execute("SELECT * FROM calls WHERE key=?", (key,)).fetchone())
                for key in ids
            ]
            row["screen_tokens"] = scr["tokens"]
            row["ok"] = row.get("verdict") == "supported"
            row["reference"] = ref["reference"]
            row["pu"] = ref["useful"]
            row["would_defer"] = ref["noise"] >= 0.55 and ref["useful"] <= 0.06
    return {
        "trace": file_hash(path),
        "decisions": file_hash(decisions),
        "rows": file_hash(PUBLIC / f"{phase}.tsv"),
        "all": quote(raw),
        "deferred_including_audits": quote([r for r in raw if r["would_defer"]]),
        "deferred_excluding_audits": quote([r for r in raw if r.get("route") == "defer"])
        if not first
        else None,
        "priority": quote([r for r in raw if r["pu"] >= 0.5]),
        "high": quote([r for r in raw if r["pu"] >= 0.7]),
    }


def build():
    return {
        "initial": price("study", True),
        "development": price("study"),
        "confirmation": price("confirm"),
    }


if __name__ == "__main__":
    result = build()
    same_or_new(PUBLIC / "paired-cost.json", canonical(result) + b"\n")
    for name, arm in result.items():
        for k in (
            "all",
            "deferred_including_audits",
            "deferred_excluding_audits",
            "priority",
            "high",
        ):
            if row := arm[k]:
                print(
                    name,
                    k,
                    row["items"],
                    row["accepted"],
                    row["accepted_reference"],
                    row["estimated_cny"],
                    row["screen_usd"],
                    row["checks_usd"],
                )
