"""Run a loss review with an isolated client. Replay failure, contradiction and later revision."""

from __future__ import annotations

import argparse
import asyncio
from pathlib import Path
from tempfile import TemporaryDirectory

from mcp import Client

from ..common import check, digest, read, save
from ..lab.acceptance import TOOLS, parameters
from ..questions.study import BASE
from .inputs import PARTS, keys, setup, submit

TOOL = "diagnose_playtest_loss"
TARGET = BASE / "mcp-timing.json"


def profile(home):
    proc = parameters(home, False)
    proc.args.extend(["--linked", "--timing"])
    return Client(proc, read_timeout_seconds=90)


async def exercise(root):
    calls = []

    async def call(client, tool, *, error=False, **args):
        reply = await client.call_tool(tool, args)
        check(bool(reply.is_error) == error, "Unexpected result for " + tool)
        result = dict(error=True) if error else reply.structured_content
        check(type(result) is dict, "Untyped response")
        if tool == "analyze_decision_paths":
            positions = args["tree"]["positions"]
            args = dict(
                tree={
                    **args["tree"],
                    "positions": dict(count=len(positions), sha256=digest(positions)),
                }
            )
        calls.append(
            dict(client=1 if client is first else 2, tool=tool, arguments=args, result=result)
        )
        return result

    async with profile(root / "main") as first:
        declared = (await first.list_tools()).tools
        check(
            {t.name for t in declared}
            == TOOLS
            | {
                "find_rule_experiences",
                "check_linked_change",
                "clarify_playtest_decision",
                "compare_plan_outcomes",
                TOOL,
            }
            and all(
                t.input_schema and t.output_schema and not t.annotations.open_world_hint
                for t in declared
            ),
            "Invalid local profile",
        )
        request = dict(brief=setup("neighbors"))
        revision = (await call(first, "set_design_brief", request=request))["revision"]
        payload = submit("neighbors", revision)
        anchor = await call(first, "analyze_decision_paths", tree=payload)
        attempt = dict(
            revision=revision,
            tree=anchor["receipt"],
            control="player",
            path=keys("22111"),
            requirements=PARTS,
        )
        report = await call(first, TOOL, attempt=attempt)
        limits = report["requirements"]
        check(
            report["status"] == "last_chance"
            and report["move"] == 3
            and report["possible_moves"] == ["card4"]
            and not report["same_suffix_moves"]
            and report["winning_example"] == keys("22441")
            and report["alternative_wins"] == 1
            and limits["status"] == "verified_on_tree"
            and limits["checked_endings"] == 1024
            and limits["branch_endings"] == 16
            and [r["requirements"] for r in limits["conflicts"]] == [["miso", "nori"]]
            and report["progress"]["leaders"] == ["card1"],
            "Missing recovery or sharpness witness",
        )
        for horizon, label in ((2, "mixed_leaders"), (3, "leaders_live")):
            updated = await call(first, TOOL, attempt=dict(attempt, horizon=horizon))
            check(
                updated["progress"]["status"] == label and updated["move"] == 3,
                "Horizon did not match",
            )
        won = await call(first, TOOL, attempt=dict(attempt, path=report["winning_example"]))
        check(won["status"] == "success" and won["requirements"] is None, "Winning receipt")
        # The goal explanation is bad. Keep the independent record of the last chance.
        contradicted = await call(first, TOOL, attempt=dict(attempt, requirements=PARTS[:1]))
        limited = contradicted["requirements"]
        check(
            limited["status"] == "goal_mismatch"
            and not limited["conflicts"]
            and limited["next_check"]
            and contradicted["move"] == 3,
            "Allowed single order to stand in for both",
        )
        missing = await call(
            first,
            TOOL,
            attempt=dict(
                attempt,
                requirements=[
                    {"name": "expense", "test": {"field": "cost", "op": "eq", "value": False}}
                ],
            ),
        )
        check(
            missing["requirements"]["status"] == "incomplete" and missing["move"] == 3,
            "Missing objective",
        )
        chance = await call(first, TOOL, attempt=dict(attempt, control="chance_or_opponent"))
        check(
            chance["status"] == "unconfirmed_control" and chance["move"] is None, "Assumed control"
        )
        for kwargs in [
            dict(attempt=attempt, script="invalid"),
            dict(attempt=dict(attempt, path=keys("22"))),
            dict(attempt=dict(attempt, requirements=PARTS + PARTS)),
            dict(attempt=dict(attempt, horizon=True)),
        ]:
            await call(first, TOOL, error=True, **kwargs)
        async with profile(root / "other") as second:
            other = await call(second, "set_design_brief", request=request)
            check(revision == other["revision"], "Unmatched calls")
            await call(second, TOOL, error=True, attempt=attempt)
        check((await call(first, TOOL, attempt=attempt)) == report, "Session interference")
        partial = dict(
            payload,
            positions=[r for r in payload["positions"] if r["path"] != keys("22441")],
            origin="maker_report",
            artifact=None,
        )
        open_tree = await call(first, "analyze_decision_paths", tree=partial)
        held = await call(first, TOOL, attempt=dict(attempt, tree=open_tree["receipt"]))
        check(
            held["status"] == "incomplete"
            and held["next_check"] == keys("22441")
            and held["move"] is None,
            "Missing observation guessed",
        )
        other = await call(
            first, "set_design_brief", request=dict(brief=setup("spoon"), previous=revision)
        )
        await call(first, TOOL, attempt=attempt, error=True)
        await call(first, TOOL, attempt=dict(attempt, revision=other["revision"]), error=True)
        replacement = await call(
            first, "analyze_decision_paths", tree=submit("spoon", other["revision"])
        )
        again = await call(
            first,
            TOOL,
            attempt=dict(attempt, revision=other["revision"], tree=replacement["receipt"]),
        )
        check(again["move"] == 2 and again["closed_endings"] == 64, "Carried over prior version")
    return dict(tools=sorted(t.name for t in declared), calls=calls)


def run():
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        for name in ("main", "other"):
            (root / name).mkdir()
        return asyncio.run(exercise(root))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--record", action="store_true")
    opts = cli.parse_args()
    output = run()
    if opts.record:
        save(TARGET, output)
    check(output == read(TARGET), "Timing client differs")
    print(
        "Calls",
        len(output["calls"]),
        "expected rejections",
        sum(v["result"].get("error", False) for v in output["calls"]),
    )
