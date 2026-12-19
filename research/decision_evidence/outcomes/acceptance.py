"""Connect isolated SDK clients to the optional profile. No model, listener or home settings."""

from __future__ import annotations

import argparse
import asyncio
from pathlib import Path
from tempfile import TemporaryDirectory

from mcp import Client

from ..common import check, read, save
from ..lab.acceptance import TOOLS, parameters
from ..questions.study import BASE
from .garden import HARVEST, LENSES, PLANS, TOOL, brief, garden, question

PACK = BASE / "mcp-outcomes.json"


def profile(home):
    server = parameters(home, False)
    server.args.extend(["--linked", "--outcomes"])
    return Client(server, read_timeout_seconds=75)


async def exercise(home):
    calls = []
    sessions = {}

    async def call(client, name, *, error=False, **kwargs):
        reply = await client.call_tool(name, kwargs)
        check(bool(reply.is_error) == error, f"Unexpected reply to {name}")
        result = {"error": True} if error else reply.structured_content
        check(type(result) is dict, "Response not typed")
        calls.append(
            dict(client=1 if client is first else 2, tool=name, arguments=kwargs, result=result)
        )
        return result

    async with profile(home) as first:
        tools = (await first.list_tools()).tools
        check(
            {t.name for t in tools}
            == TOOLS
            | {"find_rule_experiences", "check_linked_change", "clarify_playtest_decision", TOOL}
            and all(
                t.input_schema and t.output_schema and not t.annotations.open_world_hint
                for t in tools
            ),
            "Incorrect local tool profile",
        )
        previous = None
        old = None
        for mode in PLANS:
            ask = dict(brief=brief(mode))
            if previous:
                ask["previous"] = previous
            version = (await call(first, "set_design_brief", request=ask))["revision"]
            if old:
                await call(first, TOOL, error=True, comparison=old)
                await call(first, TOOL, error=True, comparison=dict(old, revision=version))
            anchor = await call(first, "analyze_decision_paths", tree=garden(version, mode))
            sessions[mode] = dict(menu=len(calls) - 1, probes={})
            check(len(anchor["focus"]["options"]) == 2, "Wrong number of plans")
            for lens in LENSES:
                current = question(version, anchor["receipt"], lens)
                outcome = await call(first, TOOL, comparison=current)
                sessions[mode]["probes"][lens] = len(calls) - 1
                check(
                    outcome["origin"] == "hypothetical" and not outcome["artifact"],
                    "Invented build",
                )
                if mode == "unknown":
                    check(
                        outcome["next_check"] == ["squash"]
                        and not outcome["options"]
                        and outcome["status"] == "incomplete",
                        "Guessed result",
                    )
                else:
                    equal = mode == "equal" or (lens == "yield" and mode == "slower")
                    split = mode == "extra" and lens == "both"
                    label = "same_outcomes" if equal else "split" if split else "partial_cover"
                    all_best = (
                        ["radish", "squash"]
                        if equal
                        else []
                        if split
                        else ["squash"]
                        if lens == "yield"
                        else ["radish"]
                    )
                    check(
                        outcome["status"] == label and outcome["cover_all"] == all_best,
                        "Wrong outcome",
                    )
            previous = version
            old = question(version, anchor["receipt"], "both")
            if mode == "equal":
                async with profile(home.parent / "other") as second:
                    another = await call(second, "set_design_brief", request=ask)
                    check(another["revision"] == version, "Two clients received different inputs")
                    await call(second, TOOL, error=True, comparison=old)
                expected = calls[sessions[mode]["probes"]["both"]]["result"]
                check((await call(first, TOOL, comparison=old)) == expected, "Client interference")
            if mode != "extra":
                continue
            unknown = await call(first, TOOL, comparison=dict(old, control="unknown"))
            check(
                unknown["status"] == "unconfirmed_control" and not unknown["options"],
                "Unconfirmed control",
            )
            wrong = await call(
                first, TOOL, comparison=dict(old, objectives=[dict(HARVEST, unit="tons")])
            )
            check(
                wrong["status"] == "incomplete" and wrong["missing"] == "unit mismatch for harvest",
                "Converted units",
            )
            for params in [
                dict(comparison=old, file="invalid"),
                dict(comparison=dict(old, url="invalid")),
                dict(comparison=dict(old, focus=["forged"])),
                dict(comparison=dict(old, objectives=[HARVEST, HARVEST])),
            ]:
                await call(first, TOOL, error=True, **params)
            clarified = await call(
                first,
                "clarify_playtest_decision",
                question=dict(revision=version, tree=anchor["receipt"], menu=["squash", "radish"]),
            )
            check(clarified["common_moves"] == ["radish", "squash"], "Clarification changed")
    return dict(tools=sorted(t.name for t in tools), cases=sessions, calls=calls)


def run():
    with TemporaryDirectory() as root:
        directory = Path(root)
        for name in ("main", "other"):
            (directory / name).mkdir()
        return asyncio.run(exercise(directory / "main"))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--record", action="store_true")
    args = cli.parse_args()
    trial = run()
    if args.record:
        save(PACK, trial)
    check(read(PACK) == trial, "Changed outcomes MCP acceptance")
    print(
        "Calls",
        len(trial["calls"]),
        "deliberate rejections",
        sum(row["result"].get("error", False) for row in trial["calls"]),
    )
    for k, c in trial["cases"].items():
        print(k, {lens: trial["calls"][i]["result"]["status"] for lens, i in c["probes"].items()})
