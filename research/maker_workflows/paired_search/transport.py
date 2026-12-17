"""Cold stdio round trip for the pre-release pair search extension with no provider access."""

from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

from mcp import Client, StdioServerParameters

from research.maker_workflows.architecture.common import (
    EDITION,
    GENRES,
    INDEX,
    REVISION,
    check,
    digest,
    read,
    save,
)
from research.maker_workflows.architecture.resources import quantities
from research.maker_workflows.change_pairs import link
from research.maker_workflows.engine.agent_cases import call

from .design import ANNOUNCEMENTS, BASE, check_lock

TOOL = "find_change_examples"
COLD = """
import sys
from pathlib import Path
from funatlas.config import Settings
from funatlas.studio import case_index, case_mcp, investigation_mcp, release, statement_index
from funatlas.studio.case_search import CaseSearch
from funatlas.studio.evidence_search import Finder

with release.open_snapshot(Settings()) as lib:
    finder=Finder(lib,statement_index.load(Path(sys.argv[1]),lib.pack))
    service=investigation_mcp.server(lib,Path(sys.argv[1]))
    cases=CaseSearch(finder,case_index.load(Path(sys.argv[2]),lib.pack))
    case_mcp.register(service,cases)
    service.run(transport="stdio")
"""


def client(home, rebuilt):
    args = ["-B", "-I"]
    if rebuilt:
        args.extend(
            [
                "-m",
                "funatlas.studio.investigation_mcp",
                "--index",
                str(INDEX.resolve()),
                "--announcements",
                str(ANNOUNCEMENTS.resolve()),
            ]
        )
    else:
        args.extend(["-c", COLD, str(INDEX.resolve()), str(ANNOUNCEMENTS.resolve())])
    return Client(
        StdioServerParameters(
            command=sys.executable,
            args=args,
            cwd=home,
            env={
                "HOME": home,
                "OPENBLAS_NUM_THREADS": "1",
                "FUNATLAS_EDITION": "v05",
                "FUNATLAS_DB": "postgresql:///funatlas",
                "FUNATLAS_SCHEMA": "funatlas",
                "FUNATLAS_CACHE": str(Path(".cache").resolve()),
                "HF_HUB_OFFLINE": "1",
                "TRANSFORMERS_OFFLINE": "1",
                "DEEPSEEK_API_KEY": "",
            },
        ),
        read_timeout_seconds=120,
    )


def checks(data):
    text = "Changing the consequence of a missed choice"
    yield dict(query=text)
    for g in GENRES:
        for constraints in (
            {},
            {"review_timing": "earlier"},
            {"review_timing": "later"},
            {"channel": "discussion"},
        ):
            yield dict(query=text, genre=g, **constraints)
    games = {v["game"]: k for k, v in data["groups"].items()}
    for app in sorted(games):
        k = games[app]
        account = data["groups"][k]["players"][0]
        yield dict(query=text, app=app, key=k if app % 2 else account)


def verify(page, request, data):
    pairs = page["results"]
    check(page["edition"] == EDITION and page["dataset"] == REVISION, "Wrong release")
    check(page["method"] == "joint" and page["tag_procedure"] is None, "Misapplied method")
    check(
        len(pairs) == min(4, page["eligible_games"]) and len(pairs) <= page["eligible_pairs"],
        "Pair count",
    )
    if request.get("app"):
        check(len(pairs) == 1, "Missing game")
    apps = set()
    keys = []
    for row in pairs:
        a, b = row["announcement"], row["player"]
        k, p = a["key"], b["key"]
        keys.extend([k, p])
        app = data["groups"][k]["game"]
        check(app == a["app"] == b["app"] and app not in apps, "Wrong or repeated game")
        apps.add(app)
        check(
            p in data["groups"][k]["players"] and row["search_tag"] == "untagged",
            "Invalid candidate",
        )
        check(
            a["statement"] == data["texts"][k] and b["statement"] == data["texts"][p],
            "Statement mismatch",
        )
        if "genre" in request:
            check(data["groups"][k]["genre"] == request["genre"], "Crossed genre")
        if "channel" in request:
            check(row["player_channel"] == request["channel"], "Crossed channel")
        if "key" in request:
            check(request["key"] in (k, p) and request["app"] == app, "Dropped record pin")
        if "review_timing" in request:
            check(
                row["publication"] == request["review_timing"] and row["gap_seconds"] > 0,
                "Wrong timing",
            )
    check(
        page["inspect_evidence"] == (dict(edition=EDITION, keys=keys) if keys else None),
        "Citations",
    )
    return keys


async def run(label, *, rebuilt=False, requests=False):
    if not rebuilt:
        check_lock()
    data = read(link.INPUT)
    cases = list(checks(data))
    expected = None
    if requests:
        tasks = read(BASE / "queries.json")
        expected = read(BASE / "ranking.json")
        cases = list(tasks.values())
    result = []
    times = []
    with TemporaryDirectory(prefix="funatlas-pairs-") as tmp:
        start = perf_counter()
        async with client(tmp, rebuilt) as session:
            tools = {t.name: t.annotations for t in (await session.list_tools()).tools}
            check(
                TOOL in tools
                and tools[TOOL].read_only_hint
                and not tools[TOOL].open_world_hint
                and "investigate_player_reports" not in tools,
                "Tool configuration",
            )
            cold = round(1000 * (perf_counter() - start), 2)
            ids = list(tasks) if requests else []
            for i, r in enumerate(cases):
                t = perf_counter()
                page = await call(session, TOOL, request=r)
                s = perf_counter()
                keys = verify(page, r, data)
                if expected is not None:
                    check(
                        keys == [key for pair in expected[ids[i]]["J"] for key in pair],
                        "Rank differed",
                    )
                if keys:
                    actual = await call(session, "inspect_evidence", **page["inspect_evidence"])
                    check([a["key"] for a in actual["records"]] == keys, "Citation order")
                    for rec in actual["records"]:
                        k = rec["key"]
                        check(
                            rec["statement"] == data["texts"][k]
                            and rec["digest"] == data["facts"][k]["document"]
                            and rec["span"]["sha256"] == data["facts"][k]["span"],
                            "Identity",
                        )
                result.append(keys)
                times.append([round(1000 * (s - t), 3), round(1000 * (perf_counter() - s), 3)])
                if (i + 1) % 200 == 0:
                    print("Reconciled", i + 1, flush=True)
    key = "tasks" if requests else "scopes"
    save(BASE / (key + "-transport.json"), result)
    report = dict(
        cold=cold,
        ms=times,
        search=quantities([a for a, _ in times]),
        inspect=quantities([b for _, b in times]),
    )
    save(BASE / f"{key}-{label}-ms.json", report)
    print(
        "Verified",
        len(result),
        sum(map(len, result)),
        digest(result),
        cold,
        report["search"],
        report["inspect"],
    )


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("label", choices=("first", "repeat", "packaged", "installed"))
    ap.add_argument("--rebuilt", action="store_true")
    ap.add_argument("--requests", action="store_true")
    args = ap.parse_args()
    asyncio.run(run(args.label, rebuilt=args.rebuilt, requests=args.requests))
