"""Trace Steam review documents from captured rows to the two-update v0.4 edition."""

import argparse
import csv
import hashlib
import io
import json
from collections import Counter, defaultdict
from itertools import pairwise
from math import isclose
from pathlib import Path
from statistics import median, quantiles

from .flow import STEPS
from .review_counts import table

ROOT = Path(__file__).resolve().parents[3]
EVAL = ROOT / "eval/v04"
DEST = ROOT / "docs/v05/data"
GENRES = ("deckbuilder", "puzzle", "management", "idle", "arcade", "tabletop")
PLANS = ("light", "depth", "original")
UPDATES = {"first": "backfill", "second": "depth-round"}
# Final outcomes partition the original draws. Cumulative checks overlap these codes.
OUTCOMES = (
    "filtered",
    "unconfirmed",
    "challenged",
    "unresolved-fields",
    "admission",
    "precision",
    "held",
    "sensitive",
    "repeated-passage",
    "repeated-claim",
    "editorial",
    "calibration",
    "validation",
    "published",
)
UNRESOLVED = (
    "topic",
    "skip",
    "no-cue",
    "index-invalid",
    "no-lever",
    "vague",
    "fields-invalid",
    "opposed",
)
COLUMNS = (
    "received",
    "invalid",
    "overlap",
    "captured",
    "earlier",
    "no_window",
    "window",
    "outside_study",
    "supplement_draws",
    "supplement_kept",
    *(f"study_{k}" for k in STEPS),
    *(f"outcome_{k.replace('-', '_')}" for k in OUTCOMES),
    *(f"unresolved_{k.replace('-', '_')}" for k in UNRESOLVED),
    *(f"{name}_{k}" for name in UPDATES for k in ("draws", "checked", "proposed", "kept")),
    "sampled",
    "unsampled",
    "retained",
)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def lines(path):
    with path.open("rb") as stream:
        yield from map(json.loads, stream)


def check_hash(path, expected):
    with path.open("rb") as stream:
        require(
            hashlib.file_digest(stream, "sha256").hexdigest() == expected, f"Changed {path.name}"
        )


def capture(folder, reasons):
    """Only the first plans own Steam pages. A review supplies at most one window here."""
    counts = {}
    for item in lines(folder / "sampling.jsonl"):
        if item["stage"] in ("supplement", "forum"):
            continue
        app = item["app"]
        require(app not in counts and item["stage"] in ("steam", "casual"), "Repeated frame")
        c = counts[app] = Counter()
        for key, page in item["channels"].items():
            if key == "patch":
                continue
            require(key.startswith(("en-", "zh-")), "Unexpected page type")
            c["received"] += page["received"]
            c["invalid"] += sum(page["rejected"].values())
            reasons["input"].update(page["rejected"])
            c["captured"] += page["distinct"]
        c["overlap"] = c["received"] - c["invalid"] - c["captured"]
        c["earlier"] = item["counts"].get("already-cited", 0)
        c["window"] = sum(n for k, n in item["eligible"].items() if k.startswith(("en-", "zh-")))
        c["no_window"] = c["captured"] - c["earlier"] - c["window"]
    return counts


def field_reason(index, fields):
    """Assign one reason in the same order as refine.project, only on unresolved rows."""
    if index in ("topic", "skip", "no-cue", "invalid") and not fields:
        return "index-invalid" if index == "invalid" else index
    if index in ("agree", "stance"):
        if fields in ("no-lever", "vague", "invalid"):
            return "fields-invalid" if fields == "invalid" else fields
        if index == "stance" and fields in ("ok", "no-appraisal"):
            # The rejected claim itself is private. This is inferred from the projection rule.
            return "opposed"
    raise ValueError("Unexplained unresolved review")


def study(folder, counts, reasons):
    refined = {
        row["key"]: (row["index"]["status"], row.get("fields", {}).get("status"))
        for row in lines(folder / "refinement.jsonl")
    }
    admission = defaultdict(dict)
    for row in lines(folder / "admission.jsonl"):
        for key, verdict in row["judgments"]:
            admission[key][row["mode"]] = verdict
    precision = {r["key"]: r["checks"][-1]["verdict"] for r in lines(folder / "precision.jsonl")}
    seen = set()
    for row in table(folder / "decisions.tsv"):
        if row["sample"] in ("patch", "discussion"):
            continue
        key, outcome, app = row["key"], row["outcome"], int(row["app"])
        require(row["sample"].startswith(("en-", "zh-")) and outcome in OUTCOMES, "Unknown review")
        doc = (app, key.rsplit("-", 1)[0])
        require(doc not in seen, "Repeated review")
        seen.add(doc)
        c = counts[app]
        index, fields = refined.get(key, (None, None))
        passed_fields = index in ("agree", "stance") and fields in ("ok", "no-appraisal")
        flags = (
            True,
            row["assessment"] == "pass",
            row["alignment"] == "ok",
            row["entailment"] == "yes",
            passed_fields,
            key in admission,
            key in precision,
            precision.get(key) == "pass",
            outcome == "published",
        )
        require(
            flags[3] == (key in refined) and all(a or not b for a, b in pairwise(flags)),
            "Missing or out-of-order screening result",
        )
        for stage, reached in zip(STEPS, flags, strict=True):
            c[f"study_{stage}"] += reached
        c["outcome_" + outcome.replace("-", "_")] += 1
        if row["stage"] == "supplement":
            c["supplement_draws"] += 1
            c["supplement_kept"] += outcome == "published"
        if outcome == "unresolved-fields":
            reason = field_reason(index, fields)
            c["unresolved_" + reason.replace("-", "_")] += 1
        elif outcome == "held":
            reasons["held_by_check"][
                "no_support"
                if not flags[3]
                else "no_fields"
                if not passed_fields
                else "eligible_fields"
            ] += 1
        elif outcome == "admission":
            checks = admission[key]
            reasons[outcome][checks["direct4"] + "/" + checks["fields4"]] += 1
        elif outcome == "precision":
            reasons[outcome][precision[key]] += 1
        elif outcome in ("filtered", "unconfirmed", "challenged"):
            column = {
                "filtered": "assessment",
                "unconfirmed": "alignment",
                "challenged": "entailment",
            }
            reasons[outcome][row[column[outcome]]] += 1
    return seen


def additions(folder, name, counts, seen, reasons):
    """The update ledgers expose individual checks only after earlier screening."""
    report = json.loads((folder / "summary.json").read_bytes())
    check_hash(folder / "seal.json", report["seal_sha256"])
    seal = json.loads((folder / "seal.json").read_bytes())
    check_hash(folder / "ledger.jsonl", seal["ledger_sha256"])
    check_hash(folder / "selection.json", seal["selection_sha256"])
    check_hash(folder / "review.tsv", report["judgments_sha256"])
    packets = json.loads((folder / "selection.json").read_bytes())["packets"]
    cases = {r["app"]: r for r in report["cases"]}
    expected = report["all"].get("union", report["all"])
    stats = Counter()
    for batch in lines(folder / "ledger.jsonl"):
        app = batch["app"]
        keys = packets.pop(str(app))
        for key in keys:
            doc = app, key.rsplit("-", 1)[0]
            require(key.startswith(f"g{app}-r") and doc not in seen, "Repeated or foreign update")
            seen.add(doc)
        c, case = counts[app], cases.pop(app)
        checks = batch["checks"]
        checked = {r["key"] for r in checks}
        require(len(checked) == len(checks) and checked <= set(keys), "Invalid update check")
        proposed = sum(r.get("edition_check") == "published" for r in checks)
        require(
            case["before"] == c["retained"]
            and proposed == case["proposed"]
            and 0 <= case["reviews"] <= proposed,
            "Broken update sequence",
        )
        reasons[f"{name}_checks"].update(r["verdict"] for r in checks)
        c[f"{name}_draws"] = len(keys)
        c[f"{name}_checked"] = len(checks)
        c[f"{name}_proposed"] = proposed
        c[f"{name}_kept"] = case["reviews"]
        c["retained"] += case["reviews"]
        stats.update(games=1, passages=len(keys), proposed=proposed, reviews=case["reviews"])
    decisions = Counter(r["decision"] for r in table(folder / "review.tsv"))
    require(
        not cases
        and not packets
        and all(v == expected[k] for k, v in stats.items())
        and stats["proposed"] == decisions.total() == seal["proposals"]
        and stats["reviews"] == decisions["pass"],
        "Update counts changed",
    )
    return {k: expected[k] for k in ("requests", "estimated_cny")}


def check_game(row, depth):
    require(all(row[k] >= 0 for k in COLUMNS), "Negative review count")
    require(
        row["genre"] in GENRES
        and row["plan"] in PLANS
        and row["genre"] == depth["genre"]
        and row["plan"] == depth["plan"],
        "Changed cohort",
    )
    require(
        sum(row["outcome_" + k.replace("-", "_")] for k in OUTCOMES) == row["study_sampled"]
        and sum(row["unresolved_" + k.replace("-", "_")] for k in UNRESOLVED)
        == row["outcome_unresolved_fields"],
        "Unreconciled outcome counts",
    )
    require(
        row["captured"] == int(depth["captured_docs"])
        and row["earlier"] == int(depth["legacy_docs"]) == int(depth["legacy_captured_docs"])
        and not int(depth["legacy_sampled_docs"])
        and row["study_published"] + row["earlier"] == int(depth["base_docs"])
        and row["sampled"] == int(depth["sampled_docs"]) == int(depth["sampled_passages"])
        and row["earlier"] <= row["unsampled"]
        and all(row[k + "_kept"] == int(depth[k + "_added_docs"]) for k in UPDATES)
        and row["retained"] == int(depth["retained_docs"]),
        "Coverage mismatch",
    )
    if row["plan"] == "light":
        require(row["sampled"] <= 6 and not row["earlier"], "Light quota exceeded")
    if row["plan"] == "depth":
        require(row["study_sampled"] <= 32, "Depth quota exceeded")
    else:
        require(row["sampled"] == row["study_sampled"], "Update outside depth plan")


def distribution(values):
    cuts = quantiles(values, n=100, method="inclusive")
    return dict(
        p25=cuts[24],
        median=median(values),
        p75=cuts[74],
        p90=cuts[89],
        p95=cuts[94],
        maximum=max(values),
        zero=values.count(0),
        ten_plus=sum(v >= 10 for v in values),
    )


def summary(rows):
    """Report both the number of documents and the distribution across games, including zeroes."""
    return dict(
        games=len(rows),
        counts={k: sum(r[k] for r in rows) for k in COLUMNS},
        per_game={
            k: distribution([r[k] for r in rows])
            for k in ("captured", "window", "study_sampled", "sampled", "retained")
        },
        games_with_updates=sum(r["sampled"] > r["study_sampled"] for r in rows),
        games_in_first=sum(r["first_draws"] > 0 for r in rows),
        games_in_second=sum(r["second_draws"] > 0 for r in rows),
        zero_retained=dict(
            no_text=sum(not r["captured"] for r in rows),
            no_window=sum(
                r["captured"] > 0 and not r["window"] and not r["sampled"] and not r["retained"]
                for r in rows
            ),
            no_draw=sum(r["window"] > 0 and not r["sampled"] and not r["retained"] for r in rows),
            no_note=sum(r["sampled"] > 0 and not r["retained"] for r in rows),
        ),
    )


def collect():
    field = EVAL / "field"
    audit = json.loads((field / "audit.json").read_bytes())
    for file in (
        "sampling.jsonl",
        "decisions.tsv",
        "refinement.jsonl",
        "admission.jsonl",
        "precision.jsonl",
        "by-game.tsv",
    ):
        check_hash(field / file, audit["files"][file])
    reasons = defaultdict(Counter)
    counts = capture(field, reasons)
    seen = study(field, counts, reasons)
    for c in counts.values():
        c["retained"] = c["study_published"] + c["earlier"]
        c["outside_study"] = c["window"] - c["study_sampled"]
    costs = {
        name: additions(EVAL / folder, name, counts, seen, reasons)
        for name, folder in UPDATES.items()
    }
    pipeline = audit["pipeline_receipts"]
    stages = {
        k: dict(requests=v["unique_requests"], estimated_cny=v["estimated_cny"])
        for k, v in pipeline["by_stage"].items()
    }
    require(
        sum(v["requests"] for v in stages.values()) == pipeline["unique_requests"]
        and isclose(
            sum(v["estimated_cny"] for v in stages.values()),
            pipeline["estimated_cny"],
            abs_tol=1e-8,
            rel_tol=0,
        ),
        "Field cost mismatch",
    )
    rows = []
    depth = {int(r["app"]): r for r in table(DEST.parent / "passage-depth.tsv")}
    for game in table(field / "by-game.tsv"):
        app = int(game["app"])
        c = counts.pop(app)
        c["sampled"] = c["study_sampled"] + c["first_draws"] + c["second_draws"]
        c["unsampled"] = c["captured"] - c["sampled"]
        require(
            c["captured"] == int(game["review_inputs"])
            and c["study_published"] + c["earlier"] == int(game["review_documents"]),
            "Capture or earlier edition changed",
        )
        row = dict(
            app=app, genre=game["genre"], plan=game["design_sample"], **{k: c[k] for k in COLUMNS}
        )
        check_game(row, depth.pop(app))
        rows.append(row)
    require(not counts and not depth, "Missing game")
    groups = {g: summary([r for r in rows if r["genre"] == g]) for g in GENRES}
    plans = {p: summary([r for r in rows if r["plan"] == p]) for p in PLANS}
    overall = summary(rows)
    for name, block in {"all": overall, **groups}.items():
        flow = {k: block["counts"]["study_" + k] for k in STEPS}
        require(flow == audit["screening_flow"][name]["review"], "Field audit changed")
        require(
            sum(block["zero_retained"].values()) == block["per_game"]["retained"]["zero"],
            "Missing games without retained reviews",
        )
    buckets = audit["sample_yield"]["reviews"]["by_sampling_bucket"].values()
    require(
        sum(b["eligible_windows"] for b in buckets) == overall["counts"]["window"],
        "Unexpected initial candidate count",
    )
    plans["light"]["games_at_cap"] = sum(r["plan"] == "light" and r["sampled"] == 6 for r in rows)
    return rows, dict(
        all=overall,
        by_genre=groups,
        by_plan=plans,
        reasons=reasons,
        estimates_cny=dict(field_all_sources_by_stage=stages, review_updates=costs),
    )


def breakdown(c):
    """Mutually exclusive decisions, distinct from the cumulative checks."""
    return [
        ("Filtered at extraction", c["outcome_filtered"], "#55717a"),
        ("Alignment failed", c["outcome_unconfirmed"], "#55717a"),
        ("Source check failed", c["outcome_challenged"], "#55717a"),
        ("Topic or fields unresolved", c["outcome_unresolved_fields"], "#a74a21"),
        ("Admission failed", c["outcome_admission"], "#55717a"),
        ("Precision check failed", c["outcome_precision"], "#55717a"),
        (
            "Other exclusions",
            sum(c["outcome_" + k.replace("-", "_")] for k in OUTCOMES[6:-1]),
            "#55717a",
        ),
        ("Published", c["study_published"], "#087568"),
    ]


def figure(report):
    overall = report["all"]
    c = overall["counts"]
    drawn, study_n = c["sampled"], c["study_sampled"]
    later = drawn - study_n
    added = c["first_kept"] + c["second_kept"]
    title = f"What happened to {c['captured']:,} Steam reviews?"
    desc = [
        f"{c['unsampled']:,} reviews were outside all draws, including {c['earlier']:,} already retained.",
        f"{drawn:,} reviews were sampled. The original study examined {study_n:,}.",
    ]
    rows = breakdown(c)
    bars = []
    scale = 384 / max(n for _, n, _ in rows)
    for i, (label, n, color) in enumerate(rows):
        y = 223 + 36 * i
        desc.append(f"{label}, {n:,}.")
        bars.append(f"""<text x="28" y="{y}">{label}</text>
<rect x="310" y="{y - 15}" width="{n * scale:.3f}" height="16" fill="{color}"/>
<text x="794" y="{y}" text-anchor="end" font-weight="700">{n:,}</text>
<text x="908" y="{y}" text-anchor="end">{n / study_n:.1%}</text>""")
    desc.append(
        f"Two updates retained {added:,} of {later:,} further draws, bringing the total to {c['retained']:,}."
    )
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="936" height="594" viewBox="0 0 936 594" role="img" aria-labelledby="title" aria-describedby="desc">
<title id="title">{title}</title>
<desc id="desc">{" ".join(desc)}</desc>
<rect width="936" height="594" fill="#fbfcfa"/>
<rect width="936" height="62" fill="#12393b"/>
<g font-family="Arial, Helvetica, sans-serif" font-size="20" fill="#17383c">
<text x="28" y="40" fill="white" font-size="27" font-weight="700">{title}</text>
<text x="908" y="39" fill="#d3ece3" text-anchor="end">v0.4  ·  {overall["games"]:,} games</text>
<text x="28" y="99" font-weight="700">{c["unsampled"]:,} outside all draws ({c["unsampled"] / c["captured"]:.1%})</text>
<text x="908" y="99" font-weight="700" fill="#056357" text-anchor="end">{drawn:,} sampled ({drawn / c["captured"]:.1%})</text>
<rect x="28" y="114" width="880" height="17" fill="#cbd8d9"/>
<rect x="{908 - 880 * drawn / c["captured"]:.3f}" y="114" width="{880 * drawn / c["captured"]:.3f}" height="17" fill="#087568"/>
<g font-weight="700">
<text x="28" y="177" font-size="23">Original study · {study_n:,} sampled reviews</text>
<text x="794" y="177" text-anchor="end">Reviews</text>
<text x="908" y="177" text-anchor="end">Share</text>
</g>
<path d="M28 190H908 M28 493H908" stroke="#b7cbc6"/>
{chr(10).join(bars)}
<text x="28" y="525" font-weight="700">Two updates · {later:,} more sampled reviews</text>
<text x="908" y="525" text-anchor="end">{added:,} published ({added / later:.1%})</text>
<rect y="543" width="936" height="51" fill="#d8eee5"/>
<text x="468" y="576" text-anchor="middle" font-size="22" font-weight="700">{c["study_published"]:,} original + {added:,} later + {c["earlier"]:,} earlier = {c["retained"]:,} retained reviews</text>
</g>
</svg>
"""


def tsv(rows):
    out = io.StringIO()
    writer = csv.DictWriter(
        out, fieldnames=("app", "genre", "plan", *COLUMNS), delimiter="\t", lineterminator="\n"
    )
    writer.writeheader()
    writer.writerows(rows)
    return out.getvalue()


def markdown(rows, report):
    overall, plans = report["all"], report["by_plan"]
    c, depths = overall["counts"], overall["per_game"]
    reasons = report["reasons"]
    held = reasons["held_by_check"]
    original = plans["original"]["counts"]
    sample_n = c["study_sampled"]
    no_note = c["captured"] - c["retained"]
    untried = c["unsampled"] - c["earlier"]
    added = c["first_kept"] + c["second_kept"]
    example = next(r for r in rows if r["app"] == 265890)
    zero = overall["zero_retained"]
    groups = []
    for name, data in (*plans.items(), *report["by_genre"].items(), ("All games", overall)):
        v = data["counts"]
        label = {"light": "Light plan", "depth": "Depth plan", "original": "Original plan"}.get(
            name, name.capitalize()
        )
        groups.append(
            f"| {label} | {data['games']:,} | {v['captured']:,} | {v['window']:,} | {v['study_sampled']:,} | {v['study_published']:,} | {v['first_draws'] + v['second_draws']:,} | {v['first_kept'] + v['second_kept']:,} | {v['earlier']:,} | {v['retained']:,} |"
        )
    quantile_table = []
    for name, data in (*plans.items(), ("All games", overall)):
        d = data["per_game"]
        r = d["retained"]
        quantile_table.append(
            f"| {name.capitalize()} | {d['captured']['median']:g} | {d['sampled']['median']:g} | {r['p25']:g} | {r['median']:g} | {r['p75']:g} | {r['p90']:g} | {r['p95']:g} | {r['maximum']:,} | {r['zero']:,} |"
        )
    outcomes = [f"| {label} | {n:,} | {n / sample_n:.1%} |" for label, n, _ in breakdown(c)]
    updates = []
    costs = report["estimates_cny"]
    for name in (*UPDATES, "both"):
        data = [name] if name in UPDATES else list(UPDATES)
        draws, checked, proposed, kept = (
            sum(c[n + "_" + k] for n in data) for k in ("draws", "checked", "proposed", "kept")
        )
        expense = sum(costs["review_updates"][n]["estimated_cny"] for n in data)
        games = overall["games_in_" + name] if name in UPDATES else overall["games_with_updates"]
        updates.append(
            f"| {name.capitalize()} | {games:,} | {draws:,} | {draws - checked:,} | {checked - proposed:,} | {proposed:,} | {proposed - kept:,} | {kept:,} | {expense:.2f} |"
        )
    stages = costs["field_all_sources_by_stage"]
    expense = sum(r["estimated_cny"] for r in stages.values())
    requests = sum(r["requests"] for r in stages.values())
    return f"""# Why does the median game have one Steam review note?

Across **{overall["games"]:,} games**, the medians were **{depths["captured"]["median"]:g} captured reviews, {depths["sampled"]["median"]:g} sampled and {depths["retained"]["median"]:g} retained**. The light plan capped {plans["light"]["games"]:,} games at six passages each. A selected passage still had to support a specific claim about play. Each retained review contributes one note, an English paraphrase linked to its source.

![Of {c["captured"]:,} review texts, {c["unsampled"]:,} were outside all draws. The original study published {c["study_published"]:,}. Two updates added {added:,}. With {c["earlier"]:,} earlier notes, the total reached {c["retained"]:,}.](review-loss.svg)

For **Hexcells (Steam 265890)**, {example["window"]:,} of {example["captured"]:,} captured reviews supplied a candidate passage. The light plan sampled {example["study_sampled"]} and all {example["study_supported"]} passed the source check. A separate model reading disagreed on {example["unresolved_topic"]} topic labels, failed to locate a supporting phrase once and skipped one passage. One note remained. [Trace those decisions](../../v04/collection.md#how-many-passages-survived-review) or look up another game in the [per-game TSV](review-loss.tsv).

## Where did sampling stop?

Steam returned {c["received"]:,} English and Simplified Chinese review rows for the [December 15, 2026 cutoff](../../v04/collection.md#selection-before-model-calls). Input checks excluded {c["invalid"]:,} rows. Repeated IDs or identical text accounted for {c["overlap"]:,} more. The remaining {c["captured"]:,} documents count distinct texts within each game. Authors can appear more than once. Announcements and discussions are excluded throughout the review counts.

| Original selection | Documents | What happened |
| --- | ---: | --- |
| Already cited | {c["earlier"]:,} | Earlier notes carried forward outside all three draws. |
| No candidate passage | {c["no_window"]:,} | No window survived the original length, formatting, safety and reuse rules. |
| Candidate outside the study draw | {c["outside_study"]:,} | Ranking, score thresholds and quotas limited selection. |
| Sampled in the study | {sample_n:,} | One passage per review, including the deckbuilder supplement. |

The [sampling plans](../../../eval/v04/field/sampling.jsonl) record {c["window"]:,} review windows before per-game selection, at most one per document. They give counts per game but cannot isolate how many the cap alone excluded. Two updates drew previously unsampled reviews from the same pages. The three runs retained {c["retained"] - c["earlier"]:,} of {c["sampled"]:,} sampled reviews ({(c["retained"] - c["earlier"]) / c["sampled"]:.1%}). The {c["unsampled"]:,} reviews outside all draws include the {c["earlier"]:,} earlier records.

Of {no_note:,} captured reviews without a retained note, **{untried:,} ({untried / no_note:.1%}) never entered a draw**. Another {sample_n - c["study_published"]:,} were screened out of the study and {c["sampled"] - sample_n - added:,} were screened out of the updates.

The [private passage index](../passage-depth.md#where-do-the-sets-overlap) uses different rules. It excludes edited reviews and allows multiple windows per document. Its usable count cannot serve as an intermediate step in this study.

## How much did the plan matter?

The first three rows group games by sampling plan. The next six regroup the same games by discovery cohort. **Study** and **Updates** count draws. **Kept** and **Added** count the respective publications. **Final** includes earlier notes.

| Plan or cohort | Games | Captured | With window | Study | Kept | Updates | Added | Earlier | Final |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
{chr(10).join(groups)}

* The **light** [selector](../../../scripts/studio/field/selection.py) interleaved language and recommendation groups, required a lexical score of at least two and took up to six passages. {plans["light"]["games_at_cap"]:,} games filled all six slots. No game in this plan could reach ten retained reviews.
* Each additional cohort contributed 80 games to the **depth** plan. The original limit was 26 ranked passages plus six selected by hash. Only {overall["games_with_updates"]:,} of these games received later draws.
* The **original** deckbuilder plan allowed nine passages per vote-filtered language and recommendation group and four per recent group. It drew {original["study_sampled"] - original["supplement_draws"]:,} reviews and kept {original["study_published"] - original["supplement_kept"]:,}. The supplement took {original["supplement_draws"]:,} remaining passages scoring at least two and kept {original["supplement_kept"]:,}.

These plans allocated different budgets, so comparisons between cohorts also reflect sampling choices. The first two numeric columns below give per-game medians. The percentiles and maximum count retained reviews. Percentiles include games with zero reviews and use linear interpolation between ordered values.

| Plan | Captured | Sampled | P25 | Median | P75 | P90 | P95 | Max | Games with zero retained |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
{chr(10).join(quantile_table)}

Of the **{depths["retained"]["zero"]:,} games with zero retained**, {zero["no_text"]:,} had no captured review, {zero["no_window"]:,} had text but no candidate window, {zero["no_draw"]:,} had candidates but no draw and {zero["no_note"]:,} had draws but no publication. The mean was {c["retained"] / overall["games"]:.2f} retained reviews per game. Only {depths["retained"]["ten_plus"]:,} games reached ten. The separate [coverage target](../../v04/depth-round.md) also requires three topics.

## Which checks kept a passage out?

Each original passage has one [final outcome](../../../eval/v04/field/decisions.tsv). The share uses all {sample_n:,} study draws. A decision concerns the proposed observation from one passage. A different passage from that review could support another observation.

| Final outcome | Reviews | Share |
| --- | ---: | ---: |
{chr(10).join(outcomes)}

* At **extraction**, the ledger marked {reasons["filtered"]["skipped"]:,} rows skipped, {reasons["filtered"]["weak"]:,} weak and {reasons["filtered"]["duplicate-id"]:,} with duplicate model response IDs. The **alignment** check flagged {reasons["unconfirmed"]["request"]:,} cases where a wish, prediction or suggestion became evidence of play.
* Of {c["outcome_challenged"]:,} observations challenged at the **source check**, {reasons["challenged"]["topic"]:,} had a topic objection, {reasons["challenged"]["condition"]:,} a condition problem and {reasons["challenged"]["certainty"]:,} a certainty problem. Only {reasons["challenged"]["unsupported"]:,} carried the literal `unsupported` verdict at this check.
* Two **admission checks** covered factual support, scope, usefulness and labels. The individual [precision check](../../v04/precision-audits.md) flagged {reasons["precision"]["label"]:,} cases for label problems and returned {reasons["precision"]["incomplete"]:,} incomplete verdicts among its exclusions.
* **Other exclusions** include {c["outcome_held"]} prior holds, {c["outcome_sensitive"]} sensitive cases, {c["outcome_repeated_passage"]} repeated passages, {c["outcome_repeated_claim"]} repeated claim, {c["outcome_editorial"]} editorial holds, {c["outcome_calibration"]} calibration exclusions and {c["outcome_validation"]} validation exclusions.

### What did “unresolved fields” mean?

The [second reading](../../../eval/v04/field/refinement.jsonl) assigned topics from the source passage alone. Among the {c["outcome_unresolved_fields"]:,} unresolved observations, **{c["unresolved_topic"]:,} ({c["unresolved_topic"] / c["outcome_unresolved_fields"]:.1%}) lacked the proposed primary topic** in that reading. The reader skipped {c["unresolved_skip"]:,} passages, supplied no valid supporting phrase in {c["unresolved_no_cue"]:,} and returned {c["unresolved_index_invalid"]:,} invalid labels. The field check found {c["unresolved_no_lever"]:,} missing feature phrases, {c["unresolved_fields_invalid"]:,} invalid responses and one vague case. Another {c["unresolved_opposed"]:,} passed both status checks but had conflicting appraisals. The [projection rule](../../../scripts/studio/field/refine.py) implies opposite positive and negative labels for these cases. The rejected claims are private.

The [cumulative audit](../../../eval/v04/field/audit.json) answers a different question. {c["study_proposed"]:,} proposals yielded {c["study_aligned"]:,} aligned claims, {c["study_supported"]:,} supported claims and {c["study_fields"]:,} eligible field results. The drop of {c["study_supported"] - c["study_fields"]:,} includes {held["no_fields"]} cases already marked held. It excludes the {c["unresolved_opposed"]:,} conflicts above. Hence **{c["study_supported"] - c["study_fields"]:,} − {held["no_fields"]} + {c["unresolved_opposed"]:,} = {c["outcome_unresolved_fields"]:,}**. Another {held["no_support"]} held cases failed the source check. Adding stage differences to final exclusions would double-count passages.

Of the {c["study_fields"]:,} eligible field results, {c["study_admission"]:,} entered admission and {c["study_precision"]:,} reached individual precision checks. Those checks passed {c["study_passed"]:,} observations. The calibration and validation reviews withheld {c["study_passed"] - c["study_published"]:,}, leaving **{c["study_published"]:,} published notes**.

## What did the later draws buy?

The [first update](../../v04/backfill.md) took 40 new passages per selected game, counting shared games once. The [second](../../v04/depth-round.md) allowed up to 80 depending on the coverage gap and remaining supply. Both excluded edited reviews and previous attempts. The loss columns count passages that stopped before or at the individual model check. The update ledgers give no finer breakdown of the {c["sampled"] - sample_n - c["first_checked"] - c["second_checked"]:,} passages that stopped earlier. A coding assistant reviewed the surviving proposals and recorded holds.

| Update | Games | Draws | Lost before check | Lost at check | Proposed | Held | Added | Est. CNY |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
{chr(10).join(updates)}

The [original field pipeline](../../v04/costs.md#what-a-reader-can-verify) cost an estimated **CNY {expense:.2f}** across {requests:,} recorded requests, including CNY {stages["entailment"]["estimated_cny"]:.2f} for source support and CNY {stages["precision"]["estimated_cny"]:.2f} for precision. It also covered announcements, discussions and links. The two updates were separate review-only runs. They added {added:,} notes on {overall["games_with_updates"]:,} games that already had evidence. Estimates use recorded token usage and the historical tariff. These figures do not establish a review-only price for the original study, a future acceptance rate or the yield of relaxing any check.

## Reproduce the counts

Run `python -m scripts.studio.field.review_loss` from the repository root to check all four files offline. Add `--write` to regenerate them. The [script](../../../scripts/studio/field/review_loss.py) checks the original audit, [first](../../../eval/v04/backfill/summary.json) and [second](../../../eval/v04/depth-round/summary.json) updates, and [per-game intersections](../passage-depth.tsv). Verifying full document hashes against captured text requires the private archive.

The [TSV](review-loss.tsv) joins to the [title lookup](../../v04/reviews.csv) on `app`. The `window` column counts original candidates and `outside_study` counts those without an original draw. The `study_*` columns count cumulative stages, including the deckbuilder supplement. The admission and precision stages count entries into each check. The `outcome_*` columns partition study draws. The `unresolved_*` columns partition just the unresolved outcomes. The `first_*` and `second_*` columns describe the updates. The [JSON](review-loss.json) groups the same counts by cohort and plan, including distributions, detailed reason codes, paired admission verdicts (`direct4/fields4`) and cost estimates.
"""


def artifacts(rows, report):
    return {
        "tsv": tsv(rows),
        "json": json.dumps(report, indent=2, sort_keys=True) + "\n",
        "svg": figure(report),
        "md": markdown(rows, report),
    }


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--write", action="store_true", help="Regenerate all four public reports")
    args = cli.parse_args()
    generated = artifacts(*collect())
    if args.write:
        DEST.mkdir(parents=True, exist_ok=True)
    for suffix, text in generated.items():
        path = DEST / f"review-loss.{suffix}"
        if args.write:
            path.write_bytes(text.encode())
        elif not path.exists() or path.read_bytes() != text.encode():
            raise SystemExit(f"Stale {path.name}. Run with --write to rebuild.")


if __name__ == "__main__":
    main()
