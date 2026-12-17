"""Contain a genre/title conflict at the affected request. No question, score or ranking is changed."""

import argparse
import asyncio

from mcp import Client

from funatlas.studio.evidence_gateway import server
from funatlas.studio.evidence_search import constraints

from .answers import make_question
from .cohort import ROOT, immutable, read, require
from .confirmation_run import PUBLIC, questions
from .meter import SCALE
from .pilot import opened, reference
from .plans import plans
from .purpose import infer
from .recorded import Recorder, run
from .routes import generate, windows

CEILING = 407 * SCALE // 100
APPLIED = PUBLIC / "successful-scopes"


def supports(lib, tasks):
    failed = {}
    for q, t in tasks.items():
        try:
            constraints(lib.pack, make_question(t))
        except ValueError as exc:
            require(
                str(exc) == "The selected game or pinned source is outside the requested genre",
                "Unclassified failure",
            )
            try:
                reference(lib, t)
            except ValueError as primary:
                require(str(exc) == str(primary), "Asymmetric rejection")
            else:
                raise ValueError("Expected failure in both methods")
            failed[q] = dict(
                error="title_genre_conflict",
                inferred=lib.pack.names.match(t["question"]),
                genre=t["genre"],
            )
    require(
        failed == {"e24": dict(error="title_genre_conflict", inferred=[1584840], genre="tabletop")},
        "Different scope outcome",
    )
    return failed


def resume(live):
    tasks = questions()
    mode = infer(tasks, False, CEILING)
    queries = plans(tasks)
    immutable(PUBLIC / "inference.json", mode)
    immutable(PUBLIC / "plans.json", {q: p.model_dump() if p else None for q, p in queries.items()})
    with opened() as lib:
        failed = supports(lib, tasks)
        immutable(PUBLIC / "failed.json", failed)
        valid = {q: t for q, t in tasks.items() if q not in failed}
        print("Preserved failures", list(failed), "remaining", len(valid), flush=True)
        arms, traces, ms = windows(
            lib, valid, mode, queries, live, CEILING, also_legacy=True, challenge=True, bound=True
        )
        for q in failed:
            traces[q] = dict(
                status="title_genre_conflict", offered=[], first=[], second=[], gap=None, added=[]
            )
            for a in arms:
                arms[a][q] = []
        immutable(PUBLIC / "windows.json", arms)
        immutable(PUBLIC / "selector.json", traces)
        if not (PUBLIC / "ms.json").exists():
            immutable(PUBLIC / "ms.json", ms)
        bodies = generate(lib.pack, tasks, arms, mode, live, CEILING, challenge=True)
        immutable(PUBLIC / "answers.json", bodies)


async def replay():
    trial = questions()
    with opened() as lib:
        failed = supports(lib, trial)
        counter = Recorder()
        async with Client(server(lib, ROOT / "notes.f32", counter)) as client:
            for q in failed:
                req = make_question(trial[q]).model_dump(exclude_none=True)
                for tool in (
                    "consult_player_evidence",
                    "prepare_player_brief",
                    "gather_player_evidence",
                    "find_examples",
                ):
                    arg = {"question" if tool != "find_examples" else "filters": req}
                    result = await client.call_tool(tool, arg)
                    require(result.is_error and not counter.items, "Wrong scope or paid rejection")
    for name in ("answers", "windows", "selector", "inference"):
        immutable(APPLIED / f"{name}.json", read(PUBLIC / f"{name}.json"))
    await run(APPLIED, {q: t for q, t in trial.items() if q not in failed})
    immutable(PUBLIC / "mcp.json", {**read(APPLIED / "mcp.json"), **failed})
    immutable(PUBLIC / "mcp-ms.json", read(APPLIED / "mcp-ms.json"))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--live", action="store_true")
    ap.add_argument("--replay", action="store_true")
    args = ap.parse_args()
    if args.replay:
        asyncio.run(replay())
    else:
        resume(args.live)
