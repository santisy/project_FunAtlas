"""Rebuild the public historical change report or reconcile one cohort's private receipts offline."""

import re
import sys
from collections import Counter, defaultdict
from contextlib import redirect_stderr, redirect_stdout
from decimal import Decimal
from hashlib import sha256
from pathlib import Path

from funatlas.flash import request_digest
from funatlas.studio import billing, usage
from research.evidence_loop.editions import parent
from research.label_recovery.panel import check, same_or_new
from scripts.studio.field import decision_ledger as decision

from . import (
    cohort_expenses,
    expansion,
    expenses,
    news_assessment,
    news_census,
    news_changes,
    news_draw,
    news_edition,
    news_inventory,
    news_screen,
    receipts,
)
from .queue import PARENT, file_hash
from .receipts import canonical, digest

VERSION = "funatlas-news-costs-1"
OUTPUT = Path(__file__).with_name("costs")
SCREEN, DRAFT, REVIEW = STAGES = (news_screen.STAGE, "news-change", "news-review")
VALID = ("prioritize", "retain", "defer")
TOKENS = ("prompt", "cached", "generated")


def ledger_keys(part, rows, inputs, fragments, results):
    """Bind the actual path, including a failure before either Flash key could be saved."""
    screens, flash = {}, {}
    for (uid, row), item, x, record in zip(rows.items(), inputs, fragments, results, strict=True):
        route, outcome = row["route"], row["outcome"]
        proposed = "proposal" in record
        screen = digest(news_screen.request(x.text))
        check(
            uid == news_draw.identifier(part, x.key)
            and x.key == record["key"] == item["key"]
            and route == record["route"]
            and outcome == record["outcome"]
            and proposed == (row["proposal"] == "1")
            and screen == record["screen"]
            and screen not in screens,
            "Changed request path",
        )
        screens[screen] = route
        if outcome == "supported":
            evidence = news_changes.observation(item, x, record).model_dump(mode="json")
            check(news_assessment.binding(part, record, evidence) == row["binding"], "Claim drift")
        if outcome in ("screen-hold", "context-hold"):
            continue
        hold = record.get("hold")
        check((hold is not None) == (outcome == "transport"), "Changed transport hold")
        for stage in (DRAFT, REVIEW) if proposed else (DRAFT,):
            card = (
                news_changes.Change.model_validate(record["proposal"]) if stage == REVIEW else None
            )
            body = news_changes.request(x, card)
            key = request_digest(body)
            field = "final_request" if stage == REVIEW else "request"
            status = "complete"
            if hold and stage == (REVIEW if proposed else DRAFT):
                check(
                    field not in record and hold["request"] == key and hold["stage"] == stage,
                    "Different held request",
                )
                status = hold["status"]
            else:
                check(record[field] == key, "Different Flash request")
            check(key not in flash, "Repeated Flash request")
            flash[key] = route, stage, status, billing.reserved(body)
    return screens, flash


def measure(screens, flash):
    """Count only keys reconstructed from this run, including prior Decision HTTP attempts."""
    grouped = defaultdict(lambda: defaultdict(Counter))
    seal = sha256()
    with cohort_expenses.reader(decision.LEDGER) as db:
        for key, route in screens.items():
            attempts = db.execute(
                "SELECT * FROM calls WHERE digest=? ORDER BY id", (key,)
            ).fetchall()
            charges = cohort_expenses.decision_charges(attempts, SCREEN)
            expected = "unsettled" if route == "transport" else "ok"
            check(attempts[-1]["status"] == expected, "Unexpected Decision hold")
            grouped[route][SCREEN].update(charges)
            fields = ("status", "units", "ts", "elapsed_ms", "checksum")
            proof = [[row[k] for k in fields] for row in attempts]
            seal.update(canonical([route, key, SCREEN, proof]))
    remaining = set(flash)
    with cohort_expenses.reader(receipts.DB) as db:
        for meter in cohort_expenses.meter_rows(flash):
            key = meter["digest"]
            check(key in remaining, "Duplicate or unrelated meter entry")
            remaining.remove(key)
            route, stage, status, reservation = flash[key]
            row = db.execute("SELECT * FROM calls WHERE key=?", (key,)).fetchone()
            check(
                row is not None
                and row["body"] == key
                and row["stage"] == stage
                and row["status"] == status
                and row["reservation"] == reservation,
                "Changed Flash receipt",
            )
            charges = cohort_expenses.flash_charges(row, meter)
            if charges["peak"]:
                charges.update({"peak_" + k: charges[k] for k in TOKENS})
            grouped[route][stage].update(charges)
            proof = [status, reservation, row["units"], row["response_hash"], list(meter)]
            seal.update(canonical([route, key, stage, proof]))
    check(not remaining, "Missing Flash meter entry")
    return grouped, seal.hexdigest()


def check_charges(stage, amounts, expected):
    """Reprice token totals in integer units and reconcile calls to the masked row counts."""
    values = Counter(amounts)
    status = Counter({k[7:]: v for k, v in values.items() if k.startswith("status/")})
    n, held = expected["requests"], expected["holds"]
    fields = {"requests", "confirmed", "reserved", *("status/" + s for s in status)}
    check(
        all(type(v) is int and v >= 0 for v in values.values())
        and values["requests"] == n
        and all(
            v > 0 and (s in ("complete", "ok") or expenses.failure(s)) for s, v in status.items()
        ),
        "Unexpected request counts or status",
    )
    if stage == SCREEN:
        check(
            status["ok"] == n - held
            and status["unsettled"] == held
            and not status["complete"]
            and n - held <= values["confirmed"] <= (n - held) * decision.MAX_INPUT
            and values["reserved"] == (status.total() - status["ok"]) * decision.MAX_INPUT,
            "Inconsistent Decision charges",
        )
    else:
        fields.update(("peak", "off_peak", "non_stop", *TOKENS, *("peak_" + k for k in TOKENS)))
        peak = [values["peak_" + k] for k in TOKENS]
        off = [values[k] - values["peak_" + k] for k in TOKENS]
        check(
            status.total() == n
            and not status["ok"]
            and status["complete"] == values["peak"] + values["off_peak"] == n - held
            and values["non_stop"] == expected["truncated"]
            and bool(held) == bool(values["reserved"])
            and (values["peak"] or not any(peak))
            and (values["off_peak"] or not any(off))
            and values["confirmed"] == billing.peak_units(*peak) + billing.peak_units(*off) // 2,
            "Inconsistent Flash charges",
        )
    check(values.keys() <= fields, "Unexpected aggregate fields")


def reconcile(part, rows, grouped, seal):
    expected = defaultdict(lambda: defaultdict(Counter))
    for row in rows.values():
        route, outcome = row["route"], row["outcome"]
        check((route in VALID) == (outcome != "screen-hold"), "Wrong screening outcome")
        expected[route][SCREEN].update(requests=1, holds=int(route == "transport"))
        if outcome in ("screen-hold", "context-hold"):
            continue
        proposed = row["proposal"] == "1"
        expected[route][DRAFT].update(
            requests=1,
            holds=int(outcome == "transport" and not proposed),
            truncated=int(outcome == "truncated"),
        )
        if proposed:
            expected[route][REVIEW].update(
                requests=1,
                holds=int(outcome == "transport"),
                truncated=int(outcome == "review-truncated"),
            )
    totals = {stage: Counter() for stage in STAGES}
    check(grouped.keys() == expected.keys(), "Changed routes")
    for route, stages in grouped.items():
        check(stages.keys() == expected[route].keys(), "Changed stages")
        for stage, amounts in stages.items():
            check_charges(stage, amounts, expected[route][stage])
            totals[stage].update(amounts)
    screen = decision.decode((expansion.PUBLIC / f"news-screen-{part}.json").read_bytes())
    check(
        re.fullmatch("[a-f0-9]{64}", seal) and totals[SCREEN]["confirmed"] == screen["tokens"],
        "Invalid receipt seal or Decision total",
    )
    modules = (cohort_expenses, expenses, receipts, decision, billing, usage)
    return dict(
        schema=VERSION,
        part=part,
        method=file_hash(Path(__file__)),
        pricing=digest(canonical([file_hash(Path(m.__file__)) for m in modules])),
        inventory=file_hash(news_inventory.PUBLIC),
        manifest=file_hash(news_edition.raw_files(part)[1]),
        receipts=seal,
        units_per_usd=decision.UNITS,
        units_per_cny=billing.SCALE,
        by_route=grouped,
        stages={k: cohort_expenses.summary(v, k == SCREEN) for k, v in totals.items()},
        flash=cohort_expenses.summary(totals[DRAFT] + totals[REVIEW], False),
    )


def cost_path(part):
    check(part in news_screen.COHORTS, "Unknown cohort")
    path = OUTPUT / f"news-{part}.json"
    check(path.absolute() == path.resolve() and not path.is_symlink(), "Linked cost file")
    return path


def cost(part, *, write=False):
    """Do not construct a live client, create a private run or overwrite an existing seal."""
    path = cost_path(part)
    base = parent()
    check(base.pack.revision == PARENT, "Wrong baseline")
    news_edition.load(base, part)
    _, rows, _ = news_census.audit(part)
    with redirect_stdout(None), redirect_stderr(None):
        original = news_changes.run(part, live=False, workers=1)
    grouped, seal = measure(*ledger_keys(part, rows, *original))
    raw = canonical(reconcile(part, rows, grouped, seal)) + b"\n"
    if write:
        OUTPUT.mkdir(exist_ok=True)
        same_or_new(path, raw)
    if path.exists():
        check(path.read_bytes() == raw, "Cost seal changed")
    return raw


def public_cost(part, rows):
    raw = cost_path(part).read_bytes()
    obj = decision.decode(raw)
    replay = reconcile(part, rows, obj["by_route"], obj["receipts"])
    check(raw == canonical(replay) + b"\n", "Cost aggregate changed")
    return replay


def verify(through):
    """Replay public votes, edition membership and cost arithmetic without private files."""
    base = parent()
    state = news_edition.load(base, through)
    pack = state.pack
    original = {base.pack.apps[k] for k in base.pack.changes}
    inventory = decision.decode(news_inventory.PUBLIC.read_bytes())
    check(
        base.pack.revision == inventory["parent"] == PARENT
        and inventory["seals"]["queue_sha256"] == news_inventory.QUEUE_SHA
        and inventory["catalog"] == len(pack.catalog)
        and inventory["games_without_parent_changes"] == len(pack.catalog) - len(original)
        and not state.high_water
        and state.original_cutoff == base.original_cutoff,
        "Wrong starting edition or inventory",
    )
    groups = {}
    remaining = pack.changes.keys() - base.pack.changes.keys()
    for part in news_screen.COHORTS:
        audit, rows, eligible = news_census.audit(part)
        manifest = decision.decode(news_edition.raw_files(part)[1].read_bytes())
        prices = public_cost(part, rows)
        issued = eligible.keys() - manifest["excluded"].keys()
        records = {k: news_draw.identifier(part, k) for k in remaining}
        published = {k: rows[uid]["route"] for k, uid in records.items() if uid in issued}
        extra = {}
        if part == "confirmation":
            extra = decision.decode(news_census.SUMMARY.read_bytes())["by_group"]
        outcomes = Counter(r["outcome"] for r in rows.values())
        judged = [
            g["candidate"]["all_three"] for g in (audit["by_group"], extra) if "candidate" in g
        ]
        check(
            sum(r["n"] for r in judged) == outcomes["supported"]
            and sum(r["both_yes"] for r in judged) == len(eligible)
            and set(eligible.values()) == {"paired"}
            and manifest["excluded"].keys() <= eligible.keys()
            and {records[k] for k in published} == issued
            and len(published) == len(issued) == manifest["additions"]
            and Counter(published.values()) == manifest["by_route"],
            "Missing reading, exclusion or release",
        )
        remaining.difference_update(published)
        groups[part] = dict(
            audit=audit,
            extra=extra,
            rows=rows,
            eligible=eligible,
            published=published,
            manifest=manifest,
            costs=prices,
            outcomes=outcomes,
        )
        if part == through:
            break
    check(not remaining, "Unexpected release")
    return inventory, original, pack, groups


def ratio(n, total):
    return f"{n:,}/{total:,} ({n / total:.1%})" if total else "—"


def quality(groups):
    yield "## What the two readers endorsed"
    yield ""
    yield (
        "Two AI readers worked separately, without seeing the route or model verdict. "
        "The [registered rule](../../../research/data_recovery/news-plan.md) requires at least "
        "80 graded model approvals in each original sample. Both readers must endorse source "
        "support and design usefulness on at least 90%, and those plus topic, phase and "
        "operator on at least 85%."
    )
    yield ""
    yield "| Reading | Model decision | Supported | Supported and useful | Also correct fields | Meets rule |"
    yield "| --- | --- | ---: | ---: | ---: | --- |"
    for part, group in groups.items():
        audit = group["audit"]
        for name, panel in ((part.title(), audit["by_group"]), ("Additional", group["extra"])):
            for key, label in (("candidate", "Approved"), ("control", "Held")):
                if key not in panel:
                    continue
                verdict = "—"
                if key == "candidate" and name != "Additional":
                    verdict = "Yes" if audit["qualified"] else "No"
                counts = [
                    ratio(panel[key][p]["both_yes"], panel[key][p]["n"])
                    for p in ("support", "supported_and_useful", "all_three")
                ]
                yield f"| {name} | {label} | {' | '.join(counts)} | {verdict} |"
    yield ""
    yield (
        "The pilot missed both thresholds. Under the [individual review plan]"
        "(../../../research/data_recovery/news-census-plan.md), every publication requires "
        "unanimous approval, regardless of the confirmation result. Additional readings cannot "
        "change either sample result. Held controls stay unpublished even when both readers "
        "endorse them. They reveal potential losses after drafting only. Selecting records by "
        "agreement prevents using that agreement as an independent accuracy estimate."
    )


def screening(groups, pack, original):
    yield "## What a priority cutoff would lose"
    yield ""
    yield (
        "Decision saw only the passage. A useful score of at least 0.50 gave priority. "
        "Both lower routes continued to extraction when the context was safe. "
        "Flash costs include all confirmed drafts and checks. Games can occur in several rows."
    )
    yield ""
    yield "| Cohort | Route | Screened | Draft calls | Proposals | Approved | Both readers | Published | Games | Flash CNY |"
    yield "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"
    total, lost = Counter(), Counter()
    lower, priority = set(), set()
    for part, group in groups.items():
        by_route = defaultdict(Counter)
        games = defaultdict(set)
        for uid, row in group["rows"].items():
            by_route[row["route"]].update(
                leads=1,
                proposals=int(row["proposal"]),
                approved=int(row["outcome"] == "supported"),
                eligible=int(uid in group["eligible"]),
            )
        for key, route in group["published"].items():
            games[route].add(pack.apps[key])
            by_route[route]["issued"] += 1
        for route, stages in group["costs"]["by_route"].items():
            for stage in (DRAFT, REVIEW):
                by_route[route]["flash"] += stages.get(stage, {}).get("confirmed", 0)
            by_route[route]["drafts"] += stages.get(DRAFT, {}).get("requests", 0)
        for route in (*VALID, "blocked", "invalid", "transport"):
            if route not in by_route:
                continue
            row = by_route[route]
            total.update(row)
            if route == "prioritize":
                priority.update(games[route])
            else:
                lost.update(row)
                lower.update(games[route])
            fields = ("leads", "drafts", "proposals", "approved", "eligible", "issued")
            line = " | ".join(f"{row[k]:,}" for k in fields)
            yield (
                f"| {part.title()} | {route.title()} | {line} | {len(games[route]):,} "
                f"| {cohort_expenses.cny(row['flash'])} |"
            )
    unique = lower - priority
    yield ""
    yield (
        f"Keeping only priority passages would drop **{ratio(lost['issued'], total['issued'])}** "
        f"of the published changes. The supplement would lose {len(unique):,} games, "
        f"including {len(unique - original):,} with no earlier change record. "
        f"The cutoff would omit {lost['drafts']:,} drafts and CNY {cohort_expenses.cny(lost['flash'])} "
        "of measured Flash usage. All screens would still be needed. This comparison holds "
        "review decisions fixed. Rerunning could change cache hits and prices. Recall across "
        "all announcements remains unknown."
    )


def prices(groups):
    yield "## Provider costs"
    yield ""
    yield "| Cohort | Stage | Requests | Attempts | Currency | Confirmed | Reserved | Upper bound |"
    yield "| --- | --- | ---: | ---: | --- | ---: | ---: | ---: |"
    total = Counter()
    issued = 0
    for part, group in groups.items():
        issued += len(group["published"])
        for stage in STAGES:
            row = group["costs"]["stages"][stage]
            unit = "usd" if stage == SCREEN else "cny"
            amounts = []
            for kind in ("confirmed", "reserved", "upper"):
                amount = row[f"{kind}_{unit}"]
                total[kind, unit] += Decimal(amount)
                amounts.append(amount)
            yield (
                f"| [{part.title()}](../../../research/data_recovery/costs/news-{part}.json) | "
                f"`{stage}` | {row['distinct_requests']:,} | {row['attempts']:,} | "
                f"{unit.upper()} | {' | '.join(amounts)} |"
            )
    usd, cny = total["confirmed", "usd"], total["confirmed", "cny"]
    yield ""
    bound = (
        f"With reserves, the upper bound is USD {total['upper', 'usd']} and CNY {total['upper', 'cny']}."
        if total["reserved", "usd"] or total["reserved", "cny"]
        else "No reservations remain."
    )
    yield (
        f"From screening through model review, confirmed usage cost **USD {usd} and CNY {cny}** "
        f"across all inputs, or USD {usd / issued:.7f} and CNY {cny / issued:.8f} per published "
        f"change. {bound}"
    )
    yield ""
    yield (
        "The [ledger method](cohort-expenses.md) prices Google Decision input and DeepSeek "
        "Flash cached input, uncached input and output at the applicable request-start tariff. "
        "Failed HTTP attempts retain their reservations even after a retry. Estimates include "
        "unpublished cases and exclude "
        "the masked readers, capture, storage, labor, serving and separate format trials. "
        "Neither the final invoice nor the full cost of publication is known."
    )


def report(through):
    inventory, original, pack, groups = verify(through)
    additions = {k for group in groups.values() for k in group["published"]}
    apps = {pack.apps[k] for k in additions}
    dates = {(pack.apps[k], pack.changes[k].when) for k in additions}
    multiple = sum(v > 1 for v in Counter(a for a, _ in dates).values())
    release_keys = {k for k in additions if pack.notes[k].limit == news_changes.WARNING}
    release_games = {pack.apps[k] for k in release_keys}
    before = len(additions) - len(release_keys)
    check(before == sum(g["manifest"]["before_release"] for g in groups.values()), "Wrong timing")
    check(all(pack.catalog[a].release for a in apps), "Unknown release date")
    processed = sum(len(g["rows"]) for g in groups.values())
    scope = inventory["total"]["leads"]
    coverage = f"{processed:,} of {scope:,}" if processed < scope else f"all {scope:,}"
    lines = [
        "# Historical gameplay changes from Steam announcements",
        "",
        f"The optional supplement adds **{len(additions):,} dated changes across "
        f"{len(apps):,} games** from {coverage} [archived leads](news-inventory.md). "
        f"It gives {len(apps - original):,} games their first change record. Coverage rises from "
        f"{len(original):,} to {len(original | apps):,} of {len(pack.catalog):,} listed games, "
        f"with {len(pack.changes):,} change records in the combined edition.",
        "",
        f"**{before:,} additions predate the listed Steam release day.** "
        f"The other {len(release_keys):,} appeared on or after it and cover {len(release_games):,} "
        f"games, including {len(release_games - original):,} with no previous change record. "
        "Dates identify when the developer published the announcement. A reported change "
        "can concern an earlier build. The `prior` field stays empty. An announcement cannot "
        "establish current behavior, player reaction or the effect of the change on play.",
        "",
        "## From passage to publication",
        "",
        "| Cohort | Passages | Proposals | Model approvals | Paired approvals | Published | Games | First change |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for part, group in groups.items():
        release = group["manifest"]
        lines.append(
            f"| [{part.title()}](../../../eval/v05/changes/{part}/manifest.json) "
            f"| {len(group['rows']):,} | {group['costs']['stages'][REVIEW]['distinct_requests']:,} "
            f"| {group['outcomes']['supported']:,} | {len(group['eligible']):,} "
            f"| {release['additions']:,} | {release['games']:,} | {release['first']:,} |"
        )
    outcomes = sum((g["outcomes"] for g in groups.values()), Counter())
    excluded = sum(
        (Counter(g["manifest"]["excluded"].values()) for g in groups.values()), Counter()
    )
    stops = outcomes["screen-hold"] + outcomes["context-hold"]
    unresolved = outcomes["transport"] + sum(
        r["route"] == "transport" for g in groups.values() for r in g["rows"].values()
    )
    drafts = sum(g["costs"]["stages"][DRAFT]["distinct_requests"] for g in groups.values())
    proposals = sum(g["costs"]["stages"][REVIEW]["distinct_requests"] for g in groups.values())
    approved = outcomes["supported"]
    truncated = outcomes["truncated"] + outcomes["review-truncated"]
    repeat = (
        f"Additions span multiple dates for {multiple:,} games."
        if multiple
        else "Each game has one addition in this cohort."
    )
    partial = (
        f"Truncated replies numbered {truncated:,}, and unresolved requests affected "
        f"{unresolved:,} passages."
        if truncated or unresolved
        else "No replies were truncated and no requests remain unresolved."
    )
    exclusions = " and ".join(
        f"{n:,} for {label.replace('-', ' ')}s" for label, n in sorted(excluded.items())
    )
    final_check = f"Final checks removed {exclusions}. " if exclusions else ""
    lines.extend(
        [
            "",
            "The first 512 passages form the pilot and the remaining 3,831 form confirmation. "
            "The queue rotates through games and favors strong English cues, limiting comparisons "
            f"between cohorts. First changes are relative to the preceding edition. {repeat}",
            "",
            f"Screening or context checks stopped {stops:,} {'passage' if stops == 1 else 'passages'}. "
            f"Of {drafts:,} draft requests, {drafts - proposals:,} yielded no usable proposal. "
            f"A separate model check withheld {proposals - approved:,} proposals. These losses "
            f"include {outcomes['schema']:,} drafts and {outcomes['review-schema']:,} reviews "
            f"with schema errors. {partial} An incomplete reply supplies no grade.",
            "",
            f"Of the model approvals, {approved - len(additions) - excluded.total():,} lacked "
            f"unanimous reader endorsement. {final_check}Each published record retains a source "
            "link, a date, a passage hash and two anchor hashes. The edition preserves the "
            "original cutoff and leaves live update cursors unchanged.",
            "",
            *quality(groups),
            "",
            *screening(groups, pack, original),
            "",
            *prices(groups),
            "",
            "## Reproduce the report",
            "",
            "From the repository root, replay the votes and publication checks, recount games "
            "and verify aggregate requests and token prices without private files or network access.",
            "",
            "```sh",
            f".venv/bin/python -B -m research.data_recovery.news_report --through {through}",
            ".venv/bin/python -B -m pytest -q tests/studio/test_news_report.py",
            "```",
            "",
            "Verification of passages and individual receipts requires the local archive, frozen "
            "runs and ledgers. The offline cost replay refuses changed files. Add `--write` to "
            "seal a missing aggregate.",
            "",
            "```sh",
            *(
                f".venv/bin/python -B -m research.data_recovery.news_report --cost {part}"
                for part in groups
            ),
            "```",
            "",
        ]
    )
    return "\n".join(lines)


def main(argv=None):
    parser = cohort_expenses.Parser(description=__doc__, allow_abbrev=False)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--through", choices=news_screen.COHORTS, help="print the public report")
    mode.add_argument("--cost", choices=news_screen.COHORTS, help="reconcile local receipts")
    parser.add_argument("--write", action="store_true", help="seal a missing cost aggregate")
    try:
        args = parser.parse_args(argv)
        check(args.cost or not args.write, "Public reporting is read only")
        text = cost(args.cost, write=args.write).decode() if args.cost else report(args.through)
    except Exception:
        # Errors from private records and providers can contain source text, keys and paths.
        print("Historical change verification failed.", file=sys.stderr)
        return 1
    print(text, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
