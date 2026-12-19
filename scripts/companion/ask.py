"""Try the local MCP client with an English design question, without an agent or provider key."""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import tempfile
from pathlib import Path
from typing import Any

from mcp import Client, StdioServerParameters

from funatlas.studio.genres import LABELS

ROOT = Path(__file__).resolve().parents[2]
EXAMPLE = dict(
    question="What choices remain after a farm starts planting automatically?",
    search_terms="automatic sowing planning",
    scope={"app": 2666510},
)


async def example(
    question: dict[str, Any], *, objection: tuple[int, str] | None = None
) -> dict[str, Any]:
    """Even a custom query has no file grant, project, model credential or network transport."""
    with tempfile.TemporaryDirectory() as tmp:
        launch = StdioServerParameters(
            command=sys.executable,
            args=["-m", "scripts.companion"],
            cwd=ROOT,
            env={"HOME": tmp, "PYTHONDONTWRITEBYTECODE": "1"},
        )
        async with Client(launch, read_timeout_seconds=90) as api:

            async def call(tool: str, **params: Any) -> dict[str, Any]:
                result = await api.call_tool(tool, params)
                if result.is_error or not isinstance(result.structured_content, dict):
                    raise ValueError(
                        f"Could not run {tool}. Check the question, filters and reference edition."
                    )
                return result.structured_content

            first = await call("consult_design", **question)
            refs = first["references"]
            packet = {"initial": first}
            if objection:
                pos, reason = objection
                if pos < 1 or pos > len(refs):
                    raise ValueError("Choose a reference number from the first search.")
                item = refs[pos - 1]
                packet["inspection"] = await call(
                    "inspect_evidence", key=item["key"], receipt=item["receipt"]
                )
                packet["challenge"] = await call(
                    "challenge_reference",
                    challenge=dict(
                        key=item["key"], turn=first["turn"], category="scope", observation=reason
                    ),
                )
            return packet


def display(answer: dict[str, Any]) -> None:
    if not answer["references"]:
        print(answer["clarification"] or "No matches in this scope.")
        print(answer["next_step"])
        return
    for i, row in enumerate(answer["references"], 1):
        print(f"\n{i}. {row['game']} · {row['role']} · {row['date']}")
        print(row["statement"])
        print(row["limit"])
        print(f"   {row['key']}")
    if answer["editorial_questions"]:
        idea = answer["editorial_questions"][0]
        print("\nA test to consider")
        print(idea["test"])


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("question", nargs="?", help="Leave blank to try a farm example.")
    p.add_argument("--terms", help="Try words a player might use to describe the action.")
    p.add_argument("--app", type=int)
    p.add_argument("--role", choices=("player", "developer", "rule"))
    p.add_argument("--genre", choices=LABELS)
    p.add_argument("--limit", type=int, choices=range(1, 9), default=4)
    p.add_argument(
        "--challenge",
        nargs=2,
        metavar=("NUMBER", "OBSERVATION"),
        help="Inspect and set aside one result for this session only.",
    )
    p.add_argument("--json", action="store_true")
    args = p.parse_args()
    scope = {k: v for k in ("app", "genre", "role") if (v := getattr(args, k)) is not None}
    q = EXAMPLE.copy() if not args.question else dict(question=args.question)
    if scope:
        q["scope"] = scope
    if args.terms:
        q["search_terms"] = args.terms
    try:
        challenge = (int(args.challenge[0]), args.challenge[1]) if args.challenge else None
        result = asyncio.run(example(dict(**q, limit=args.limit), objection=challenge))
    except ValueError as exc:
        p.error(str(exc))
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return
    print(q["question"])
    display(result["initial"])
    if "challenge" in result:
        print("\nSearching again without", result["challenge"]["withdrawn_in_session"])
        display(result["challenge"]["reconsider"])


if __name__ == "__main__":
    main()
