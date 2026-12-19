"""Replay one public MCP exchange offline. Only --live with a fresh path can spend money."""

import argparse
import asyncio
import json
import os
import sys
from contextlib import closing
from pathlib import Path

from mcp import Client, StdioServerParameters

from funatlas.flash import MODEL, request_digest
from scripts.companion import advice
from scripts.companion.knowledge import load
from scripts.companion.search import Query, Search
from scripts.companion.session import Ask, Challenge, Conversation

HERE = Path(__file__).parent
ASK = Ask(
    question=(
        "A one-screen puzzle always lets players request a hint. "
        "How could the first hint clarify a rule while leaving the solution to them?"
    ),
    search_terms="hints reveal solution puzzle",
    scope={"genre": "puzzle", "role": "player"},
    limit=4,
    send_to_flash=True,
)


def objection(turn, key):
    return Challenge(
        turn=turn,
        key=key,
        category="scope",
        observation="A single account cannot establish which hint all players should see first.",
    )


def keys(answer):
    return tuple(r["key"] for r in answer["references"])


async def live():
    args = StdioServerParameters(
        command=sys.executable,
        args=["-m", "scripts.companion", "--hosted"],
        cwd=HERE.parents[1],
        env={
            k: os.environ[k]
            for k in ("HOME", "DEEPSEEK_API_KEY", "FUNATLAS_DAILY_CNY")
            if k in os.environ
        },
    )
    async with Client(args, read_timeout_seconds=100) as client:

        async def call(name, **kwargs):
            result = await client.call_tool(name, kwargs)
            if result.is_error or not isinstance(result.structured_content, dict):
                raise RuntimeError(f"Failed MCP tool {name}")
            return result.structured_content

        guide = await call("reference_guide")
        if not guide["hosted_enabled"] or guide["project_enabled"] or guide["browser_grant"]:
            raise ValueError("Unexpected capability.")
        reply = await call("consult_design", **ASK.model_dump(exclude_none=True))
        first = reply["references"][0]
        ref = await call("inspect_evidence", key=first["key"], receipt=first["receipt"])
        challenge = objection(reply["turn"], first["key"])
        result = await call("challenge_reference", challenge=challenge.model_dump())
        return {
            "request": ASK.model_dump(exclude_none=True),
            "reply": reply,
            "inspection": ref,
            "challenge": challenge.model_dump(),
            "result": result,
        }


def verify(doc):
    reply = doc["reply"]
    writer = reply["writer"]
    usage = writer["usage"]
    chosen = keys(reply)
    with closing(Search(load())) as search:
        query = Query(text=ASK.search_terms, scope=ASK.scope, limit=ASK.limit)
        first = search.run(query, public=True, subject=ASK.question)
        check = search.run(query, blocked={chosen[0]}, subject=ASK.question)
        inspected = Conversation(search).inspect(chosen[0], reply["references"][0]["receipt"])
        outgoing = advice.request(ASK.question, search.model_rows(chosen))
        challenge = objection(reply["turn"], chosen[0])
        if (
            Ask.model_validate(doc["request"]) != ASK
            or first.keys != chosen
            or check.keys != keys(doc["result"]["reconsider"])
            or reply["edition"] != search.k.revision
            or reply["question"] != ASK.question
            or reply["search_terms"] != ASK.search_terms
            or reply["scope"] != ASK.scope.model_dump(exclude_none=True)
            or any(
                any(row[k] != v for k, v in search.card(row["key"]).items())
                for row in reply["references"]
            )
            or usage["request"] != request_digest(outgoing)
            or usage["model"] != MODEL
            or writer["status"] != "draft for review"
            or not set(writer["cited_keys"]).issubset(chosen)
            or doc["inspection"] != inspected
            or doc["challenge"] != challenge.model_dump()
        ):
            raise ValueError("The references, model request or inspection do not match.")
    rerun = doc["result"]["reconsider"]
    if (
        doc["result"]["withdrawn_in_session"] != chosen[0]
        or doc["result"]["review"] is not None
        or rerun["previous"] != reply["turn"]
        or rerun["writer"] is not None
        or chosen[0] in keys(rerun)
    ):
        raise ValueError("Expected a local recheck with one source withdrawn.")
    return {
        "public_references": len(chosen),
        "cited_by_writer": len(writer["cited_keys"]),
        "local_recheck": len(keys(rerun)),
        "peak_cny_estimate": usage["estimated_peak_cny"],
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--live", type=Path, help="Spend one metered request. Supply a fresh output path."
    )
    args = p.parse_args()
    if args.live:
        with args.live.open("x", encoding="utf-8") as out:
            json.dump(asyncio.run(live()), out, ensure_ascii=False, indent=2)
            out.write("\n")
    doc = json.loads((args.live or HERE / "hosted.json").read_text())
    print(verify(doc))


if __name__ == "__main__":
    main()
