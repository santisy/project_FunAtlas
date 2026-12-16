"""Exercise source questions over stdio and bind the public evidence presented to the client."""

import argparse
import asyncio
import json
from pathlib import Path

from mcp import Client

from funatlas.studio.discovery import describe
from funatlas.studio.engine import Request
from funatlas.studio.fieldwork import expanded_pack

from .agent_example import call, stdio
from .field.audit import lines, require, tsv
from .host import digest
from .reference_questions import QUESTIONS
from .v4_dialogue_live import usage, verify_turn

DEST = QUESTIONS.parent
TRANSCRIPT = DEST / "followup.jsonl"


def tests():
    """These two input projections have no identifiers in the message itself."""
    for row in tsv(QUESTIONS):
        yield row["id"], dict(question=row["question"], brief=row["history"])
    for row in tsv(DEST / "negative.tsv"):
        yield "n" + row["id"][1:], dict(question=row["question"])


async def run(path):
    with path.open("x") as log:
        async with Client(stdio(live=True), read_timeout_seconds=180) as client:
            for ident, request in tests():
                entry = dict(id=ident, request=request)
                try:
                    result = await call(client, "consult_design", **request, new_project=True)
                    entry["response"] = result
                    keys = [r["key"] for r in result["references"]]
                    if keys:
                        proof = await call(
                            client, "inspect_evidence", edition=result["edition"], keys=keys
                        )
                        entry["inspection"] = digest(proof)
                except RuntimeError:
                    entry["failed"] = True
                print(json.dumps(entry, separators=(",", ":")), file=log, flush=True)
                print(ident, entry.get("response", {}).get("status", "failed"), flush=True)


def assessment(records, *, versions=False):
    """The assessor sees no prior response, search attempts or source-selection metadata."""
    boundaries = {"n" + r["id"][1:]: r["boundary"] for r in tsv(DEST / "negative.tsv")}
    rows = []
    for row in records:
        ident = row["id"]
        if ident not in boundaries:
            continue
        data = row.get("response", {})
        fields = (
            ("game", "statement", "limit", "version")
            if versions
            else ("game", "statement", "limit")
        )
        rows.append(
            dict(
                id=ident,
                question=row["request"]["question"],
                boundary=boundaries[ident],
                answer=data.get("answer"),
                sources=[{k: s.get(k) for k in fields} for s in data.get("sources", [])],
            )
        )
    require(len(rows) == len(boundaries) == 18, "Missing boundary case")
    return rows


def score(pack, rows, *, same_game=False):
    from .reference_questions import questions

    expected = {r["id"]: r["key"] for r in questions(pack)}
    receipts = []
    results = []
    for (ident, args), row in zip(tests(), rows, strict=True):
        require(ident == row["id"] and args == row["request"], "Changed public question")
        require(not row.get("failed") and "response" in row, "Missing MCP response")
        response = row["response"]
        result, _ = verify_turn(
            pack, Request(**args), [], response, source_policy="same_game" if same_game else True
        )
        keys = [r.key for r in result.references]
        if keys:
            proof = describe(pack, result.edition, keys)
            require(
                digest(proof.model_dump(mode="json")) == row["inspection"],
                "Changed source inspection",
            )
        require(
            set(row) == {"id", "request", "response"} | ({"inspection"} if keys else set()),
            "Unknown transcript field",
        )
        trace = result.source_review
        status = dict(id=ident, status=result.status, check=trace.outcome if trace else None)
        if ident in expected:
            key = expected[ident]
            status.update(
                first_supplied=key in (trace.original_keys if trace else result.retrieved),
                initial=key in (trace.original_citations if trace else keys),
                final=key in keys,
                final_supplied=key in result.retrieved,
            )
        results.append(status)
        receipts.extend(response["receipts"])
    return dict(
        dataset=pack.revision,
        transcript=digest(rows),
        totals={
            k: sum(r.get(k, False) for r in results)
            for k in ("first_supplied", "initial", "final", "final_supplied")
        },
        usage=usage(receipts),
        results=results,
    )


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--live", type=Path, help="Send all questions once and write a new log")
    mode.add_argument("--assess", nargs=2, type=Path, metavar=("TRANSCRIPT", "PANELS"))
    mode.add_argument("--verify", type=Path, default=TRANSCRIPT)
    cli.add_argument(
        "--same-game", action="store_true", help="Verify the second, single-game policy"
    )
    args = cli.parse_args()
    if args.live:
        asyncio.run(run(args.live))
    elif args.assess:
        source, out = args.assess
        with out.open("x") as f:
            print(json.dumps(assessment(lines(source), versions=args.same_game), indent=2), file=f)
    else:
        print(
            json.dumps(
                score(expanded_pack(), list(lines(args.verify)), same_game=args.same_game), indent=2
            )
        )


if __name__ == "__main__":
    main()
