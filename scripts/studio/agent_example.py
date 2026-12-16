"""Run a small MCP client against the installed edition. Only --live enables consultation."""

import argparse
import asyncio
import json
import os
import sys
from pathlib import Path

from mcp import Client, StdioServerParameters

from funatlas.config import Settings

KEY = "g544730-r0abaf730568148-8f4bb32d19"
BRIEF = "In my tabletop game a turn lasts 30 seconds. A forced dice animation locks input for five."
QUESTIONS = (
    "Should those five seconds count against the turn? What does the pinned player account tell us?",
    "The online match must keep a fixed 30-second deadline. What could I change and test instead?",
)


def stdio(version="v04", *, live=False):
    # No archive selection, project observations, browser permissions or unrelated credentials.
    settings = Settings()
    env = {
        "FUNATLAS_EDITION": version,
        "FUNATLAS_SCHEMA": settings.schema,
        "FUNATLAS_DB": settings.dsn,
        "FUNATLAS_CACHE": str(settings.cache),
        "HOME": str(Path.home()),
        "PATH": os.environ["PATH"],
        "OPENBLAS_NUM_THREADS": "1",
    }
    # A Compose installation supplies the application password outside the connection URI.
    for key in ("PGPASSWORD", "PGPASSFILE"):
        if key in os.environ:
            env[key] = os.environ[key]
    if live:
        if not os.environ.get("DEEPSEEK_API_KEY"):
            raise ValueError("Set DEEPSEEK_API_KEY for --live or omit --live for local search.")
        env["DEEPSEEK_API_KEY"] = os.environ["DEEPSEEK_API_KEY"]
        if "FUNATLAS_DAILY_CNY" in os.environ:
            env["FUNATLAS_DAILY_CNY"] = os.environ["FUNATLAS_DAILY_CNY"]
    return StdioServerParameters(
        command=sys.executable,
        args=["-I", "-B", "-m", "funatlas.studio.design_mcp"],
        env=env,
    )


async def call(client, tool, **args):
    response = await client.call_tool(tool, args)
    if response.is_error or not response.structured_content:
        message = getattr(response.content[0], "text", "") if response.content else ""
        raise RuntimeError(f"{tool} did not return a result. {message[:240]}")
    return response.structured_content


def example_server(*, live=False, selected_update=False):
    """The starter client can opt into one approved archive without opening a project."""
    params = stdio(live=live)
    if selected_update:
        update = os.getenv("FUNATLAS_UPDATE")
        if not update:
            raise ValueError("Set FUNATLAS_UPDATE to the approved update matching the index.")
        params.env["FUNATLAS_UPDATE"] = update
    return params


async def example(client, *, live=False):
    catalog = await call(client, "browse_games", filters={"title": "Catan Universe"})
    edition = catalog["edition"]
    game = next((game for game in catalog["games"] if game["app"] == 544730), None)
    if not game:
        raise ValueError("The example needs the expanded catalog. Check the installed edition.")
    search = await call(
        client,
        "find_examples",
        filters={"app": game["app"], "query": "rolling", "kind": "reaction"},
    )
    if search["edition"] != edition or KEY not in {r["key"] for r in search["results"]}:
        raise ValueError("The expected example was absent. Check the dataset and index.")
    record = await call(client, "inspect_evidence", edition=edition, keys=[KEY])
    evidence = record["records"][0]
    if record["edition"] != edition or evidence["key"] != KEY:
        raise ValueError("Inspection returned a different record.")
    report = {
        "edition": edition,
        "records_by_channel": game["matched_sources"],
        "example": {
            k: evidence[k]
            for k in (
                "game",
                "key",
                "statement",
                "recommended",
                "experience",
                "limit",
                "recorded",
                "url",
            )
        },
        "consultation_requested": live,
        "turns": [],
    }
    if "screening" in evidence:
        report["example"]["screening"] = evidence["screening"]
    if live:
        report["brief"] = BRIEF
        for turn, question in enumerate(QUESTIONS, start=1):
            context = {"brief": BRIEF, "pins": [KEY], "new_project": True} if turn == 1 else {}
            reply = await call(client, "consult_design", question=question, **context)
            if reply["edition"] != edition or reply["turn"] != turn or not reply["receipts"]:
                raise ValueError(
                    "The consultation has no matching edition, turn or provider receipt."
                )
            report["turns"].append(
                {
                    "question": question,
                    "status": reply["status"],
                    "answer": reply["answer"],
                    "revision": reply["revision"],
                    "mechanism": reply["mechanism"],
                    "contrast": reply["contrast"],
                    "experiment": reply["experiment"],
                    "clarification": reply["question"],
                    "grounding": reply["grounding"]["status"],
                    "cited": [r["key"] for r in reply["sources"]],
                    "transfer_questions": [r["connection"] for r in reply["references"]],
                    "provider_stages": [r["stage"] for r in reply["receipts"]],
                    "rejected_conditions": [
                        r["discarded"]["problem"] for r in reply["receipts"] if r.get("discarded")
                    ],
                }
            )
    return report


async def run(live, selected_update=False):
    params = example_server(live=live, selected_update=selected_update)
    async with Client(params, read_timeout_seconds=180) as client:
        return await example(client, live=live)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--live", action="store_true", help="Send the two example questions to Flash"
    )
    parser.add_argument(
        "--selected-update", action="store_true", help="Use the approved FUNATLAS_UPDATE archive"
    )
    args = parser.parse_args()
    try:
        print(json.dumps(asyncio.run(run(args.live, args.selected_update)), indent=2))
    except (ValueError, RuntimeError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
