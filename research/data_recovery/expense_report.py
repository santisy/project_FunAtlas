"""Rebuild the data processing cost report offline from the final public aggregate."""

import argparse
import json
import re
from collections import Counter, defaultdict
from decimal import Decimal
from html import escape
from pathlib import Path

from funatlas.studio.reader import no_duplicates

from . import expenses
from .expenses import require

REPORT = Path("docs/v05/data/processing-costs.md")
CHART = REPORT.with_suffix(".svg")
PUBLIC = Path(__file__).with_name("processing-usage.json")
SOURCE = "../../../research/data_recovery"

# Assign a request to its recorded stage, even when several studies used the result.
DECISION = {
    "Review screening": (
        "Test the screen and rank review passages for closer reading.",
        "probe study confirm fresh recover extension screen",
    ),
    "Older reviews": ("Screen passages from older reviews.", "older"),
    "Alternate passages": ("Screen another passage from the same review.", "alternate"),
    "Topic and claim checks": (
        "Classify topics and check proposed claims against their sources.",
        "blind-index card-check claim-details",
    ),
    "News screening": ("Find update notes that may describe changes to play.", "news-screen"),
}
FLASH = {
    "Review drafts": (
        "Extract claims from reviews and repair labels on existing notes.",
        "extract label passage-off passage-low relabel-off relabel-low atomic one-topic "
        "clause constraint literal-claim short-reason short-compact metadata-completion",
    ),
    "Claim checks": (
        "Check drafts, labels and supporting excerpts against the review.",
        "review verify index-check atomic-quick atomic-reason one-topic-critique clause-review "
        "contrast-off contrast-low contrast-high strict-off strict-low strict-high "
        "evidence-fast evidence-slow",
    ),
    "Second readings": (
        "Reread claims for changes in meaning, certainty or scope.",
        "reread scope-reader",
    ),
    "Interaction links": (
        "Link an interaction to an effect or evaluation and verify the connection.",
        "interaction-highlight interaction-review",
    ),
    "Player actions": (
        "Identify and verify what players said they did in a specific situation.",
        "episode-write episode-role episode-short episode-check personal-draft personal-check",
    ),
    "News changes": (
        "Draft and verify descriptions of gameplay changes in update notes.",
        "news-change news-review news-numbered",
    ),
}
OTHER = "Other requests"


def public_data(data):
    """Select the public fields at every level. Validate them before publication."""
    require(data["schema"] == expenses.VERSION and data["ready"] is True, "Expected final expenses")

    def select(row, keys):
        return {key: row[key] for key in keys.split()}

    def usage(row):
        result = select(
            row,
            "returned non_stop non_stop_cny prompt_tokens cached_tokens input_miss_tokens "
            "generated_tokens estimated_cny unpriced_returns",
        )
        result["token_costs"] = select(
            row["token_costs"], "input_hit_cny input_miss_cny output_cny"
        )
        return result

    def project(row, provider):
        if provider == "decision":
            return select(
                row,
                "status attempts retry_attempts confirmed_input_tokens estimated_usd reserved_usd upper_usd",
            )
        return {
            **select(row, "status requests meter_entries unresolved unresolved_reservation_cny"),
            **usage(row),
            "by_tariff": {k: usage(row["by_tariff"][k]) for k in ("peak", "off_peak")},
        }

    result = {"schema": expenses.VERSION, "ready": True}
    for provider in ("decision", "flash"):
        source = data[provider]
        result[provider] = {
            "distinct_requests": source["distinct_requests"],
            "total": project(source["total"], provider),
            "stages": {s: project(row, provider) for s, row in source["stages"].items()},
        }
    return result


def money(value, places=8):
    require(
        type(value) in (int, float)
        or (isinstance(value, str) and re.fullmatch(r"[0-9]+\.[0-9]+", value)),
        "Invalid expense amount",
    )
    amount = Decimal(str(value))
    require(
        amount.is_finite() and amount >= 0 and amount == round(amount, places),
        "Invalid expense amount",
    )
    return amount


def flash_usage(row):
    costs = row["token_costs"]
    c = Counter(
        returned=row["returned"],
        unfinished=row["non_stop"],
        unfinished_cost=money(row["non_stop_cny"]),
        input=row["prompt_tokens"],
        cached=row["cached_tokens"],
        misses=row["input_miss_tokens"],
        output=row["generated_tokens"],
        hit_cost=money(costs["input_hit_cny"]),
        miss_cost=money(costs["input_miss_cny"]),
        output_cost=money(costs["output_cny"]),
        estimate=money(row["estimated_cny"]),
    )
    require(
        all(type(v) is int and v >= 0 for v in c.values() if not isinstance(v, Decimal))
        and c["input"] == c["cached"] + c["misses"]
        and c["estimate"] == c["hit_cost"] + c["miss_cost"] + c["output_cost"]
        and c["unfinished"] <= c["returned"]
        and c["unfinished_cost"] <= c["estimate"]
        and row["unpriced_returns"] == 0,
        "Inconsistent Flash usage",
    )
    return c


def amounts(row, google):
    require(isinstance(row["status"], dict), "Invalid receipt statuses")
    status = Counter(row["status"])
    success = "ok" if google else "complete"
    require(
        all(
            (s == success or expenses.failure(s)) and type(n) is int and n > 0
            for s, n in status.items()
        ),
        "Unexpected receipt status",
    )
    if google:
        c = Counter(
            calls=row["attempts"],
            retries=row["retry_attempts"],
            returned=status[success],
            held=row["attempts"] - status[success],
            input=row["confirmed_input_tokens"],
            estimate=money(row["estimated_usd"], 7),
            reserve=money(row["reserved_usd"], 7),
        )
        require(
            c["estimate"] + c["reserve"] == money(row["upper_usd"], 7)
            and c["retries"] <= c["calls"],
            "Inconsistent Decision totals",
        )
    else:
        c = flash_usage(row)
        peak, off = (flash_usage(row["by_tariff"][k]) for k in ("peak", "off_peak"))
        require(
            c == peak + off and row["requests"] == row["meter_entries"],
            "Flash tariff or meter mismatch",
        )
        c.update(
            calls=row["requests"],
            held=row["unresolved"],
            reserve=money(row["unresolved_reservation_cny"]),
            peak_calls=peak["returned"],
            peak_cost=peak["estimate"],
        )
    require(
        all(type(v) is int and v >= 0 for v in c.values() if not isinstance(v, Decimal))
        and c["calls"] == status.total() == c["returned"] + c["held"]
        and c["returned"] == status[success]
        and bool(c["reserve"]) == bool(c["held"]),
        "Inconsistent call counts or reservations",
    )
    return c


def share(part, total):
    if not total:
        return "—"
    result = f"{part / total:.1%}"
    if part and result == "0.0%":
        return "<0.1%"
    return ">99.9%" if part < total and result == "100.0%" else result


def count(n, noun, plural=None):
    return f"{n:,} {noun if n == 1 else plural or noun + 's'}"


def breakdown(provider, *, google):
    workflows = DECISION if google else FLASH
    labels = {s: name for name, (_, stages) in workflows.items() for s in stages.split()}
    currency, places, detail = ("USD", 7, "Retries") if google else ("CNY", 8, "Unfinished")
    total = amounts(provider["total"], google)
    require(
        type(provider["distinct_requests"]) is int
        and provider["distinct_requests"] == total["calls"] - total["retries"],
        "Distinct request count mismatch",
    )

    def row(stage, name, c):
        extra = c["retries"] if google else c["unfinished"]
        return (
            f"| {stage} | {name} | {c['calls']:,} | {c['returned']:,} | {extra:,} | "
            f"{c['held']:,} | {c['estimate']:.{places}f} | {c['reserve']:.{places}f} |"
        )

    appendix = [
        f"| Stage | Workflow | Calls | Returns | {detail} | Held | Estimated {currency} | Reserved {currency} |",
        "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    groups = defaultdict(Counter)
    for stage, data in sorted(provider["stages"].items()):
        require(
            re.fullmatch(r"[a-z0-9-]+", stage) and len(stage) <= (36 if google else 38),
            "Invalid request stage",
        )
        key = "older" if google and re.fullmatch(r"older-[0-9]+", stage) else stage
        name = labels.get(key, OTHER)
        c = amounts(data, google)
        groups[name].update(c)
        appendix.append(row(f"`{stage}`", name, c))
    require(sum(groups.values(), Counter()) == total, "Stage totals do not reconcile")
    appendix.append(row("**Total**", "All", total))
    table = [
        f"| Workflow | Task | Calls | Estimated {currency} | Share | Reserved {currency} |",
        "| --- | --- | ---: | ---: | ---: | ---: |",
    ]
    ranked = sorted(groups.items(), key=lambda item: (-item[1]["estimate"], item[0]))
    for name, c in ranked:
        task = workflows[name][0] if name in workflows else "See the additional stages below."
        table.append(
            f"| {name} | {task} | {c['calls']:,} | {c['estimate']:.{places}f} | "
            f"{share(c['estimate'], total['estimate'])} | {c['reserve']:.{places}f} |"
        )
    return total, ranked, "\n".join(table), "\n".join(appendix)


def svg(decision, flash):
    d, f = decision[0], flash[0]
    ink, grey, periwinkle = "#191740", "#525778", "#c5c9ff"
    height = 422 + 36 * (len(decision[1]) + len(flash[1]))
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="960" height="{height}" viewBox="0 0 960 {height}" role="img" aria-labelledby="title desc">',
        '<title id="title">Data processing costs by workflow</title>',
        f'<desc id="desc">Gemini Decision 2 cost an estimated {d["estimate"]:.7f} USD '
        f"and DeepSeek Flash {f['estimate']:.8f} CNY. Flash reported {f['cached']:,} cached "
        f"input tokens and {count(f['unfinished'], 'unfinished reply', 'unfinished replies')}. "
        f"Separate reservations total {d['reserve']:.7f} USD and {f['reserve']:.8f} CNY.</desc>",
        f'<rect width="960" height="{height}" rx="20" fill="#f7f7ff"/>',
        '<path d="M20 0H940Q960 0 960 20V91H0V20Q0 0 20 0Z" fill="#191740"/>',
        '<g font-family="Arial, Helvetica, sans-serif">',
    ]

    def text(x, y, value, size=18, weight=400, color=ink, align="start"):
        parts.append(
            f'<text x="{x}" y="{y}" text-anchor="{align}" font-size="{size}" font-weight="{weight}" fill="{color}">{escape(value)}</text>'
        )

    text(32, 40, "Data processing costs by workflow", 29, 700, "#ffffff")
    text(928, 39, "FUNATLAS   /   v0.5", 16, 700, periwinkle, "end")
    text(
        32,
        70,
        "Each bar shows a share of one provider’s estimated charges. Reserves are separate.",
        18,
        400,
        periwinkle,
    )
    y = 130
    for label, currency, places, color, (total, ranked, *_) in (
        ("Gemini Decision 2", "USD", 7, "#4e4bd3", decision),
        ("DeepSeek Flash", "CNY", 8, "#b65016", flash),
    ):
        text(32, y, label, 24, 700)
        text(928, y, f"{total['estimate']:.{places}f} {currency}", 24, 700, color, "end")
        y += 30
        text(32, y, "WORKFLOW", 15, 700, grey)
        for x, col in ((365, "CALLS"), (705, "SHARE"), (928, f"ESTIMATED {currency}")):
            text(x, y, col, 15, 700, grey, "end")
        for name, c in ranked:
            y += 36
            text(32, y, name, 18, 600)
            text(365, y, f"{c['calls']:,}", align="end")
            parts.append(
                f'<rect x="390" y="{y - 14}" width="223" height="15" rx="3" fill="#e2e4fa"/>'
            )
            if c["estimate"]:
                width = 223 * c["estimate"] / total["estimate"]
                parts.append(
                    f'<rect data-currency="{currency}" x="390" y="{y - 14}" width="{width:.4f}" '
                    f'height="15" fill="{color}"/>'
                )
            text(705, y, share(c["estimate"], total["estimate"]), 18, 700, color, "end")
            text(928, y, f"{c['estimate']:.{places}f}", align="end")
        y += 34
        text(32, y, count(total["held"], "unresolved call"), 17, 600, grey)
        text(928, y, f"{total['reserve']:.{places}f} {currency} reserved", 17, 600, grey, "end")
        parts.append(f'<path d="M32 {y + 17}H928" stroke="#c7cbdf" stroke-width="2"/>')
        y += 52
    text(
        32,
        y,
        f"Flash reused {f['cached']:,} of {f['input']:,} input tokens ({share(f['cached'], f['input'])}).",
        18,
        600,
    )
    text(
        32,
        y + 29,
        f"The Flash estimate includes {f['unfinished_cost']:.8f} CNY for "
        f"{count(f['unfinished'], 'unfinished reply', 'unfinished replies')}.",
    )
    return "\n".join([*parts, "</g>", "</svg>", ""])


def render(data):
    require(data["schema"] == expenses.VERSION and data["ready"] is True, "Expected final expenses")
    decision = breakdown(data["decision"], google=True)
    flash = breakdown(data["flash"], google=False)
    d, _, d_table, d_stages = decision
    f, _, f_table, f_stages = flash
    report = f"""# Data processing costs

Screening, drafting and checking evidence cost an
estimated **{d["estimate"]:.7f} USD for Gemini Decision 2** and
**{f["estimate"]:.8f} CNY for DeepSeek Flash**. The figures cover the shared
Decision 2 ledger and the `data05-` Flash stages across trials, controls
and production work. They exclude collection, storage, separate reader
audits, staff time and serving. They cannot establish an invoice, total
project spending or a cost per published item.

![Estimated costs by workflow within each provider, with reserves shown separately](processing-costs.svg)

## What did the models do?

The tables group calls by the stage that recorded them. Several
studies can reuse one response. Adding [cohort costs](cohort-expenses.md) or
individual experiment estimates would count some calls again. Each share
uses the estimate for that provider alone. A dash means there is no denominator.

### Gemini Decision 2

The model processed **{count(d["input"], "confirmed input token")}** across
{count(d["returned"], "successful attempt")}. We counted {count(d["calls"], "attempt")}
for {count(data["decision"]["distinct_requests"], "distinct request")}, including {count(d["retries"], "retry", "retries")}.
The estimate uses the recorded global Standard input rate.

{d_table}

### DeepSeek Flash

We counted **{count(f["calls"], "distinct request")}** once each. Flash returned
{count(f["returned"], "reply", "replies")}. The estimate includes work on skipped
drafts, rejected proposals and unfinished replies. A call can process several items.

{f_table}

## How much input did Flash reuse?

Flash reported cache hits for **{f["cached"]:,} of {f["input"]:,} input tokens**
({share(f["cached"], f["input"])}). This measures repeated input within provider requests.
Loading a saved reply locally creates no new request. The receipts measure
usage under the observed conditions and cannot show what a different
processing strategy would have cost.

| Flash usage | Tokens | Estimated CNY |
| --- | ---: | ---: |
| Cached input | {f["cached"]:,} | {f["hit_cost"]:.8f} |
| Uncached input | {f["misses"]:,} | {f["miss_cost"]:.8f} |
| Generated output | {f["output"]:,} | {f["output_cost"]:.8f} |

The [receipt verifier]({SOURCE}/expenses.py) applies the 14 December 2026 Flash
tariff at request start with no holiday overrides. The next table splits
the same charges by time of day.

| Request start | Returns | Estimated CNY |
| --- | ---: | ---: |
| Peak | {f["peak_calls"]:,} | {f["peak_cost"]:.8f} |
| Off-peak | {f["returned"] - f["peak_calls"]:,} | {f["estimate"] - f["peak_cost"]:.8f} |

## What happened when a call did not finish?

Flash returned **{count(f["unfinished"], "unfinished reply", "unfinished replies")}** with a finish reason
other than `stop`. The estimate already includes **{f["unfinished_cost"]:.8f} CNY** for these calls.
Calls without confirmed usage keep a separate reservation, including a failed
Decision attempt even if its retry succeeded. A reservation represents possible
additional cost. Only the provider can confirm a charge.

| Provider | Held calls | Estimated | Reserved | Estimate plus reserves |
| --- | ---: | ---: | ---: | ---: |
| Decision 2 (USD) | {d["held"]:,} | {d["estimate"]:.7f} | {d["reserve"]:.7f} | {d["estimate"] + d["reserve"]:.7f} |
| Flash (CNY) | {f["held"]:,} | {f["estimate"]:.8f} | {f["reserve"]:.8f} | {f["estimate"] + f["reserve"]:.8f} |

## Appendix by request stage

Returns plus held calls equal calls. Retries are part of Decision attempts.
Unfinished replies are part of Flash returns.

### Decision 2 stages

{d_stages}

### Flash stages

{f_stages}

Run `python -m research.data_recovery.expense_report --check` from the
repository root to compare this page and figure with the
[public usage summary]({SOURCE}/processing-usage.json) offline. Use `--write` to rebuild
both files. This check reconciles the stage totals using public counts
and amounts. Individual receipts remain private.
"""
    return report, svg(decision, flash)


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--prepare", action="store_true", help="Publish only aggregate usage fields")
    mode.add_argument("--write", action="store_true")
    mode.add_argument("--check", action="store_true")
    args = cli.parse_args(argv)
    path = expenses.OUTPUT if args.prepare else PUBLIC
    require(path.is_file() and not path.is_symlink(), "Missing or linked expense aggregate")
    source = path.read_bytes()
    data = public_data(json.loads(source, object_pairs_hook=no_duplicates))
    report = render(data)
    raw = expenses.receipts.canonical(data) + b"\n"
    if args.prepare:
        require(not PUBLIC.is_symlink(), "Linked usage summary")
        PUBLIC.write_bytes(raw)
        print(PUBLIC)
        return
    require(raw == source, "Unexpected fields or format in public usage summary")
    for path, text in zip((REPORT, CHART), report, strict=True):
        require(not path.is_symlink(), "Linked report output")
        raw = text.encode()
        if args.write:
            path.write_bytes(raw)
        require(path.is_file() and path.read_bytes() == raw, f"Stale processing cost report {path}")
        print(path)


if __name__ == "__main__":
    main()
