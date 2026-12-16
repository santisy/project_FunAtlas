"""Exercise real failing questions and the maker's correction over private stdio MCP."""

import argparse
import asyncio
import json
from pathlib import Path

from mcp import Client

from funatlas.studio.continuity import remember
from funatlas.studio.design_dialogue import planner_input
from funatlas.studio.discovery import describe
from funatlas.studio.engine import Request
from funatlas.studio.fieldwork import expanded_pack

from .agent_example import BRIEF, KEY, QUESTIONS, call, stdio
from .field.audit import lines, require, tsv
from .host import digest
from .isolation import ROOT
from .v4_dialogue_cases import CASES, probes
from .v4_dialogue_live import usage, validate_receipts, verify_turn

ARCHIVE = ROOT / "eval/v04"
COLLECTION = ("q08", "q15", "q62", "q69")
SESSIONS = (("unknown", "opening"), ("fresh", *COLLECTION, "deadline", "maker"))


def cases():
    """Return inputs and a separate answer key. Never send retrieval labels to the server."""
    tests = {label: CASES[label] for label in ("unknown", "opening", "fresh")}
    targets = {}
    for row in tsv(ARCHIVE / "dialogue/collection.tsv"):
        label = row["id"]
        if label in COLLECTION:
            tests[label] = [dict(question=row["question"], brief=row["history"])]
            targets[label] = row["key"]
    tests["deadline"] = [
        dict(brief=BRIEF, pins=[KEY], question=QUESTIONS[0]),
        dict(question=QUESTIONS[1]),
    ]
    path = ARCHIVE / "trials/revision/slot-1/final/events.jsonl"
    tests["maker"] = [
        row["arguments"]
        for row in lines(path)
        if row.get("server") == "funatlas" and row.get("tool") == "consult_design"
    ]
    require(tuple(targets) == COLLECTION and len(tests["maker"]) == 3, "Changed test questions")
    return tests, targets


def requests():
    tests, _ = cases()
    for labels in SESSIONS:
        yield [
            (label, args, bool(index and not turn))
            for index, label in enumerate(labels)
            for turn, args in enumerate(tests[label])
        ]


async def exercise(path):
    """Append each turn once. A failed call remains visible and ends its conversation."""
    with path.open("x") as out:
        for session in requests():
            failed = None
            async with Client(stdio(live=True), read_timeout_seconds=180) as client:
                for label, args, reset in session:
                    row = dict(label=label, request=args, reset=reset)
                    if label == failed:
                        row["skipped"] = True
                    else:
                        try:
                            body = await call(client, "consult_design", **args, new_project=reset)
                            row["response"] = body
                            keys = [r["key"] for r in body["references"]]
                            if keys:
                                proof = await call(
                                    client, "inspect_evidence", edition=body["edition"], keys=keys
                                )
                                row["inspection"] = digest(proof)
                        except RuntimeError:
                            row["failed"] = True
                            failed = label
                    print(json.dumps(row), file=out, flush=True)
                    print(label, row.get("response", {}).get("status", "incomplete"), flush=True)


def audit(pack, rows, *, source_policy=True):
    tests, targets = cases()
    counts = []
    receipts = []
    previous = None
    history = []
    for spec, row in zip((r for session in requests() for r in session), rows, strict=True):
        label, args, _ = spec
        require((row["label"], row["request"], row["reset"]) == spec, "Changed MCP request")
        if label != previous:
            history.clear()
            previous = label
        request = Request(**args)
        if "failed" in row:
            failure = row["failed"]
            require(
                not history
                and set(row) == {"label", "request", "reset", "failed"}
                and isinstance(failure, dict)
                and failure["type"] == "mcp_error"
                and len(failure["receipts"]) == 2,
                "A failed request needs two reconciled planner receipts",
            )
            validate_receipts(
                failure["receipts"], "understand", planner_input(request, [], pack)[0]
            )
            receipts.extend(failure["receipts"])
            counts.append(
                dict(
                    id=label + "/1",
                    status="failed",
                    target=[targets[label]],
                    checks=dict(target_supplied=False, target_cited=False),
                )
            )
            continue
        body = row["response"]
        result, _ = verify_turn(pack, request, history, body, source_policy=source_policy)
        history.append(
            remember(request, result)
            if source_policy == "serving"
            else result.prior(request.question)
        )
        keys = [r.key for r in result.references]
        check = probes(label, len(history), request, result)
        if label in targets:
            check["target"] = [targets[label]]
            check["checks"].update(
                target_supplied=targets[label] in result.retrieved,
                target_cited=targets[label] in keys,
            )
        require(
            not result.replay and not row.get("failed") and not row.get("skipped"),
            "Incomplete public turn",
        )
        if keys:
            proof = describe(pack, result.edition, keys).model_dump(mode="json")
            require(row["inspection"] == digest(proof), "Citation inspection mismatch")
        require(
            set(row)
            == {"label", "request", "reset", "response"} | ({"inspection"} if keys else set()),
            "Unexpected transcript metadata",
        )
        receipts.extend(body["receipts"])
        counts.append(check)
    require(len(counts) == sum(map(len, tests.values())), "Incomplete run")
    return dict(turns=len(counts), sessions=len(SESSIONS), probes=counts, usage=usage(receipts))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path, help="Public-safe response log")
    parser.add_argument("--live", action="store_true", help="Use hosted Flash once at a new path")
    parser.add_argument("--initial", action="store_true", help="Replay the earlier writer")
    parser.add_argument("--same-game", action="store_true", help="Check the later source search")
    parser.add_argument("--serving", action="store_true", help="Replay the session-aware service")
    args = parser.parse_args()
    if sum((args.live or args.serving, args.same_game, args.initial)) > 1:
        parser.error("Choose one protocol. Archived versions are replay only.")
    if args.live:
        asyncio.run(exercise(args.path))
    policy = "same_game" if args.same_game else not args.initial
    if args.live or args.serving:
        policy = "serving"
    report = audit(expanded_pack(), lines(args.path), source_policy=policy)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
