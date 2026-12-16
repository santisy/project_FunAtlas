"""Verify registered retrieval ranks, consultation receipts and masked judgments offline."""

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path

from funatlas.encoder_assets import MODEL_REV
from funatlas.studio import design_dialogue as dialog
from funatlas.studio.depth import current_pack
from funatlas.studio.design_evidence import Coverage, scope_for
from funatlas.studio.engine import Request, encode
from funatlas.studio.fieldwork import expanded_pack
from funatlas.studio.indexing import edition_id
from funatlas.studio.perspectives import ViewQuery, compare_views

from . import v4_dialogue_blind as blind
from . import v4_dialogue_live as live
from . import v4_dialogue_retrieval as rank
from .field.questions import GROUPS, SCOPES
from .host import verify
from .v4_dialogue_collect import (
    EDITION,
    QUESTIONS,
    ROOT,
    brief,
    checked_plan,
    read,
    registration,
    rejection,
)

METHODS = (
    "question_vector",
    "context_lexical",
    "context_vector",
    "legacy",
    "without_expansions",
    "without_diversity",
    "combined",
)
HELD_OUT = (*METHODS, "without_genre_balance", "scoped")
CONSULT = ROOT / "consult"
PRIMARY = "d820019ff9041ca1bddf6f2e32567eb3088d84ce5d78fdafed7c195cf2e6d48d"
SECOND = "495dcc029ddedbcd578e58a41ace296cb838f2497697337be725d56d8ced3795"


def digest(file):
    return rank.digest(file.read_bytes())


def usage(entries):
    for r in entries:
        verify(
            all(type(r[k]) is int for k in ("prompt_tokens", "completion_tokens", "cache_hits"))
            and 0 <= r["cache_hits"] <= r["prompt_tokens"]
            and r["ms"] >= 0,
            "Invalid token count or latency",
        )
    totals = live.usage(entries)
    return {
        **totals,
        "estimated_offpeak_cny": totals["estimated_peak_cny"] / 2,
        "stages": dict(Counter(r["stage"] for r in entries)),
    }


def reconcile(entries):
    """Compare the public projection to the study-only, read-only metering join."""
    rows = [{k: v for k, v in r.items() if k != "discarded"} for r in entries]
    verify(len({r["input_sha256"] for r in rows}) == len(rows), "Reused billed request")
    fingerprint = live.digest(sorted(rows, key=lambda r: r["input_sha256"]))
    verify(
        fingerprint == "869f974bf4a3ebeb2fafe96325ce64fa5aaabd78fad3b1035ed6701af96c7ec7",
        "Receipt projection differs from the metered run",
    )
    return {"projection_sha256": fingerprint, **usage(entries)}


def check_ranks(pack, keys):
    verify(
        len(set(keys)) == len(keys) <= 10
        and all(k in pack.notes or k in pack.proposals for k in keys),
        "Repeated, unknown or oversized evidence ranking",
    )


def validate_rankings(pack, report, expected, methods):
    verify(report["edition"] == edition_id(pack, MODEL_REV), "Different vector edition")
    rows = report["rows"]
    verify(
        [(r["track"], r["id"], r["target"]) for r in rows] == expected,
        "Question order, source or target changed",
    )
    for row in rows:
        verify(tuple(row["rankings"]) == methods, "Changed methods")
        for keys in row["rankings"].values():
            check_ranks(pack, keys)
    verify(rank.summarize(pack, rows) == report["summary"], "Recomputed rank summary differs")


def seen_questions(pack, report):
    targets = []
    sources = {}
    for path in rank.DEVELOPMENT:
        sources[path.stem] = digest(path)
        for i, question in enumerate(rank.load_cases(path, False), 1):
            rank.cached_phrases(path, question, sources[path.stem])
            targets.append((path.stem, question.get("id", f"t{i:02d}"), question["key"]))
    verify(
        report["sources"] == sources and all(row["planner"] is None for row in report["rows"]),
        "Changed development inputs",
    )
    validate_rankings(pack, report, targets, METHODS)


def broad(pack, report):
    verify([row["question"] for row in report] == list(rank.BROAD), "Different broad prompts")
    result = {}
    for arm in ("unbalanced", "balanced"):
        first = []
        last = []
        for row in report:
            values = row[arm]
            check_ranks(pack, values["keys"])
            groups = [pack.genres[pack.apps[k]] for k in values["keys"]]
            first.append(len(set(groups[:5])))
            last.append(len(set(groups)))
            verify(
                values["groups10"] == dict(Counter(groups)) and values["distinct5"] == first[-1],
                "Broad coverage differs",
            )
        result[arm] = {"distinct5": first, "distinct10": last}
    return result


def check_plan(pack, row, case, plans):
    req = brief(case)
    key, plan = checked_plan(req, plans)
    verify(key == row["planner"], "A planner response belongs to another question")
    entry = plans[key]
    data, _ = dialog.planner_input(req, [])
    live.validate_receipts(entry["receipts"], "understand", data)
    if plan is None:
        verify(
            row["scope"] is None
            and not row["rankings"]["scoped"]
            and not row["rankings"]["without_genre_balance"],
            "Ranked an invalid plan",
        )
        return
    verify(plan.model_dump() == entry["plan"], "Planner output changed after validation")
    scope = scope_for(
        pack,
        designer_text=" ".join(["", req.brief, req.question, req.observation]),
        question=req.question,
        titles=plan.titles,
        roles=plan.roles,
        app=req.app,
        channel=req.channel,
        intent=plan.intent,
        coverage=plan.coverage if plan.intent != "rules" else Coverage(),
    )
    verify(row["scope"] == scope.model_dump(), "Scope differs from planner and designer inputs")
    if not scope.balanced:
        verify(
            row["rankings"]["scoped"] == row["rankings"]["without_genre_balance"],
            "Changing an inactive balance flag affected the ranking",
        )


def comparison(pack, rows):
    def hit(row, arm):
        return row["target"] in row["rankings"][arm][:5]

    results = rank.summarize(pack, rows)["all"]
    return {
        "n": len(rows),
        "top5": {method: group["hit5"] for method, group in results.items()},
        "gains": [r["id"] for r in rows if hit(r, "scoped") and not hit(r, "legacy")],
        "losses": [r["id"] for r in rows if hit(r, "legacy") and not hit(r, "scoped")],
        "missed": [r["id"] for r in rows if not hit(r, "scoped")],
    }


def held_out(pack, report, plans):
    meta = registration()
    questions = rank.load_cases(QUESTIONS, True)
    verify(
        report["sources"] == {"holdout": meta["sha256"]}
        and pack.revision == meta["dataset"]
        and report["edition"] == EDITION
        and len(questions) == len(plans) == meta["unique_titles"]
        and len({pack.apps[q["key"]] for q in questions}) == len(questions)
        and sum(bool(q["history"]) for q in questions) == meta["contexts"]
        and Counter(rank.channel_of(pack, q["key"]) for q in questions) == meta["channels"],
        "Changed collection inputs",
    )
    targets = [("holdout", q["id"], q["key"]) for q in questions]
    validate_rankings(pack, report, targets, HELD_OUT)
    rows = report["rows"]
    verify([row["planner"] for row in rows] == list(plans), "Plan keys are incomplete")
    groups = defaultdict(list)
    for i, (case, row) in enumerate(zip(questions, rows, strict=True)):
        key = case["key"]
        genre = pack.genres[pack.apps[key]]
        style = SCOPES[i % len(SCOPES)]
        verify(
            GROUPS[i // len(SCOPES)] == genre
            and (style == "brief") == bool(case["history"])
            and key not in case["history"] + case["question"],
            "Wrong genre or designer input",
        )
        check_plan(pack, row, case, plans)
        groups[style].append(row)
        if style != "implicit":
            groups["named"].append(row)
        source = pack.sources[pack.notes[key].source]
        group = source.language if source.channel == "review" else source.channel
        groups[group].append(row)
        groups[genre].append(row)
    complete = [r for r in rows if r["scope"] is not None]
    verify(rank.boundaries(pack, complete) == report["scope"], "Changed boundary counts")
    return {
        "all": comparison(pack, rows),
        "completed": comparison(pack, complete),
        "rejected": [r["id"] for r in rows if r["scope"] is None],
        "cuts": {k: comparison(pack, v) for k, v in groups.items()},
        "scope": {
            **report["scope"],
            "balanced": sum(row["scope"]["balanced"] for row in complete),
            "unresolved": [row["id"] for row in complete if row["scope"]["unresolved"]],
            "excluded_channel": [
                row["id"]
                for row in complete
                if row["scope"]["channels"]
                and rank.channel_of(pack, row["target"]) not in row["scope"]["channels"]
            ],
        },
        "broad": broad(pack, report["broad"]),
        "usage": usage([r for p in plans.values() for r in p["receipts"]]),
    }


def retired(pack):
    seal = read(ROOT / "holdout-lock.json")
    file = ROOT / "holdout.tsv"
    verify(
        seal["sha256"] == digest(file)
        and seal["retrieval_lock"] == digest(ROOT / "retrieval-lock-1.json"),
        "Retired study drift",
    )
    old = rank.load_cases(file, True)
    missing = {r["id"]: r["key"] for r in old if r["key"] not in pack.apps}
    return {"unscored": len(old), "missing_from_final": missing}


def agreement(first, second):
    """Simple binary agreement. Each rater sees both sides in the same masked order."""
    matches = dict.fromkeys(blind.AXES, 0)
    verify(first["panels_sha256"] == second["panels_sha256"], "Different panels")
    verify(set(first["cases"]) == set(second["cases"]), "Different cases")
    for label, row in first["cases"].items():
        for side in blind.SIDES:
            left = row[side]["passes"]
            right = second["cases"][label][side]["passes"]
            for key, a, b in zip(blind.AXES, left, right, strict=True):
                matches[key] += a == b
    n = len(first["cases"]) * len(blind.SIDES)
    return {
        "ratings_per_criterion": n,
        "agreements": matches,
        "total_agreements": sum(matches.values()),
        "total_ratings": n * len(blind.AXES),
    }


def prefix_digest(value):
    return rank.digest((json.dumps(value, indent=2) + "\n").encode())


def transport_check(expected, records, transport, plans):
    """Reconstruct and hash the original interrupted run before counting its continuation."""
    first, second = live.sessions(expected)
    sessions = [first[:-1], first[-1:], second]
    for run, labels in zip(transport, sessions, strict=True):
        verify(
            run["name"] == "FunAtlas"
            and run["version"] == "0.4.0"
            and run["transport"] == "stdio"
            and run["scenarios"] == labels
            and {"consult_design", "inspect_evidence", "compare_player_views"} <= set(run["tools"])
            and not live.PROJECT_TOOLS.intersection(run["tools"]),
            "Changed MCP transport or scenario order",
        )
    before = {k: records[k] for k in first[:-1]}
    before["unknown"] = before["unknown"][:1]
    verify(
        prefix_digest(dict(list(plans.items())[:7]))
        == "61664481cd3cb6b0e10e75cb651c80fb82dba5a12a5f1f637d0de434a4162ba5"
        and prefix_digest([{**transport[0], "scenarios": first}])
        == "23cd9025472d574da5ba582b5a099ea3eafd737948bc30477443dc7d16cf8b85"
        and prefix_digest(before)
        == "7fce4c99d5d557ecd6e3c5a1cc109b3e0dc6ac96c131576ac1609a6e99668d92",
        "Changed initial attempts",
    )
    return {first[0], second[0]}


def failed_turn(pack, label, request, history, failed):
    bills = failed["receipts"]
    data, _ = dialog.planner_input(request, history, pack)
    verify(failed["type"] == "mcp_error", "Unknown failure")
    if label == "unknown":
        # The original tool error retained only usage digests. The earlier two designer
        # lines and the explicit game and channel uniquely reproduce this writer body.
        verify(len(history) == 1 and len(bills) == 3, "Incomplete failed source request")
        live.validate_receipts(bills[:1], "understand", data)
        scope = scope_for(
            pack,
            designer_text=request.question,
            titles=[],
            roles=[],
            app=request.app,
            channel=request.channel,
            intent="source",
        )
        writer = dialog.writer_input(request, history, "source", history[0].context, scope, None)
        live.validate_receipts(bills[1:], "answer", writer)
        return "source_writer_failed_after_retry"
    verify(label in {"opening", "fresh"} and not history, "Unexpected failed scenario")
    live.validate_receipts(bills, "understand", data)
    invalid = failed["invalid"]
    verify(len(invalid) == len(bills) == 2, "Missing failed attempt")
    for plan in invalid:
        verify(
            not plan["searches"]
            and rejection(encode(plan), data) == [{"path": ["searches"], "type": "too_short"}],
            "Different planner failure",
        )
    return "empty_searches_twice"


def reviewed_turn(pack, label, index, row, history):
    request = Request(**row["request"])
    result, content = live.verify_turn(pack, request, history, row["response"])
    keys = [r.key for r in result.references]
    if keys:
        opened = live.describe(pack, result.edition, keys)
        verify(row["inspection"] == live.digest(opened.model_dump(mode="json")), "Inspection drift")
    else:
        verify("inspection" not in row, "Spurious evidence inspection")
    if label == "stances" and not index:
        view = compare_views(pack, result.edition, ViewQuery(limit=1))
        verify(row["comparison"] == live.digest(view.model_dump(mode="json")), "Changed views")
    paired = label in live.CONTRASTS and not index and bool(content["evidence"])
    verify(("withheld" in row) == paired, "Missing or unexpected control")
    if paired:
        empty = dict(content, evidence=[])
        control = row["withheld"]
        decision = dialog.Decision.model_validate(control["decision"], context=empty)
        verify(not request.pins and not decision.references, "Bad control references")
        live.validate_receipts(control["receipts"], "answer", empty)
    history.append(result.prior(request.question))
    item = live.probes(label, index + 1, request, result)
    if result.receipts[-1].discarded:
        item["checks"]["feasible_answer"] = False
    return item


def consultations(pack, plans):
    expected = live.cases(pack)
    records = read(CONSULT / "turns.json")
    transport = read(CONSULT / "transport.json")
    verify(list(records) == list(expected), "Omitted or reordered consultation")
    starts = transport_check(expected, records, transport, plans)
    failed, skipped, withheld, probes = {}, [], [], []
    status, grounding = Counter(), Counter()
    bills, controls = [], []
    inspections = 0
    for label, inputs in expected.items():
        history = []
        rows = records[label]
        verify(0 < len(rows) <= len(inputs), "Wrong scenario length")
        for i, request in enumerate(inputs):
            turn = f"{label}/{i + 1}"
            if i >= len(rows):
                verify("failed" in rows[-1], "Dropped reachable turn")
                skipped.append(turn)
                continue
            row = rows[i]
            verify(
                row["request"] == request and row["reset"] == (not i and label not in starts),
                "Changed consultation request or reset",
            )
            if "failed" in row:
                verify(i == len(rows) - 1 and "response" not in row, "Failure counted as a reply")
                failed[turn] = failed_turn(pack, label, Request(**request), history, row["failed"])
                bills.extend(row["failed"]["receipts"])
                continue
            item = reviewed_turn(pack, label, i, row, history)
            if item["checks"].get("feasible_answer") is False:
                withheld.append(turn)
            probes.append(item)
            status[item["status"]] += 1
            grounding[row["response"]["grounding"]["status"]] += 1
            inspections += "inspection" in row
            bills.extend(row["response"]["receipts"])
            controls.extend(row.get("withheld", {}).get("receipts", []))
    return {
        "planned": sum(map(len, expected.values())),
        "attempted": sum(map(len, records.values())),
        "returned": len(probes),
        "sessions": len(transport),
        "status": dict(status),
        "grounding": dict(grounding),
        "inspections": inspections,
        "failed": failed,
        "unavailable_after_failure": skipped,
        "abstentions": withheld,
        "consultations": usage(bills),
        "withheld": usage(controls),
        "probes": probes,
    }, bills + controls


def ratings():
    records = read(CONSULT / "turns.json")
    shown, seed = blind.check_mask(CONSULT, records)
    first, second = CONSULT / "review.json", CONSULT / "review-2.json"
    verify(digest(first) == PRIMARY and digest(second) == SECOND, "Changed sealed review")
    reviews = [read(first), read(second)]
    ratings = [blind.score(shown, seed, review) for review in reviews]
    for rating in ratings:
        rating["totals"] = {k: sum(v.values()) for k, v in rating["checks"].items()}
        changes = [x["response"] - x["withheld"] for x in rating["scores"].values()]
        rating["pairs"] = {
            "higher": sum(x > 0 for x in changes),
            "equal": sum(x == 0 for x in changes),
            "lower": sum(x < 0 for x in changes),
        }
    return {
        "primary": ratings[0],
        "second": ratings[1],
        "agreement": agreement(*reviews),
    }


def audit():
    plans = read(ROOT / "plans.json")
    pack = expanded_pack()
    held = held_out(pack, read(ROOT / "retrieval.json"), plans)
    seen_questions(current_pack(), read(ROOT / "dev-v03.json"))
    seen_questions(pack, read(ROOT / "dev-v04.json"))
    summary, entries = consultations(pack, plans)
    verify(summary == read(CONSULT / "summary.json"), "Consultation summary changed")
    verify(ratings() == read(CONSULT / "ratings.json"), "Review scores changed")
    entries.extend(r for plan in plans.values() for r in plan["receipts"])
    files = [
        "collection.tsv",
        "collection-lock.json",
        "holdout.tsv",
        "holdout-lock.json",
        "retrieval-lock.json",
        "dev-v03.json",
        "dev-v04.json",
        "retrieval.json",
        "plans.json",
        "consult/transport.json",
        "consult/turns.json",
        "consult/summary.json",
        "consult/assignment.json",
        "consult/panels.json",
        "consult/review.json",
        "consult/review-2.json",
        "consult/ratings.json",
    ]
    return {
        "dataset": pack.revision,
        "vector_edition": EDITION,
        "files": {name: digest(ROOT / name) for name in files},
        "retrieval": held,
        "retired": retired(pack),
        "all_metered_calls": reconcile(entries),
    }


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, help="Export the recomputed audit to a new file")
    args = cli.parse_args()
    result = audit()
    if args.out:
        with args.out.open("x") as out:
            print(json.dumps(result, indent=2), file=out)
    else:
        verify(read(ROOT / "audit.json") == result, "Dialogue audit drift")
        print("Verified development ranks, registered comparison, MCP attempts and paired reviews")


if __name__ == "__main__":
    main()
