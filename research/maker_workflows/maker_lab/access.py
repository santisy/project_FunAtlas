"""Run real, keyless FunAtlas calls. The transport receives only a public handoff.

The data presented on either side of the comparison include identical replays.
Build each tool input from these bare tables to check the information boundary.
No supplier can see the eight reserve cases, future edits or scoring code here.
"""

from __future__ import annotations

from pathlib import Path
from tempfile import TemporaryDirectory

from research.maker_workflows.architecture.common import EDITION, check, digest
from research.maker_workflows.engine.agent_cases import call
from research.maker_workflows.interaction.list_check import process


def translate(row, code):
    scenario = []
    for i, replay in enumerate(row["replays"][code]):
        start, clue_a, mask_a, clue_b, mask_b = replay
        setups, actions = row["setup_or_axes"], row["moves"]
        steps = [dict(seen=f"start{start}", moves=dict(zip(setups, [1, 2], strict=True)))]
        for j, clue in enumerate([clue_a, clue_b]):
            steps.append(
                dict(
                    seen=f"{setups[j]}{clue}",
                    moves={k: 3 + 3 * j + m for m, k in enumerate(actions)},
                )
            )
        steps.extend(
            dict(outcome="win" if mask & (1 << m) else "loss")
            for mask in [mask_a, mask_b]
            for m in range(3)
        )
        scenario.append(dict(name=f"case{i}", nodes=steps))
    return dict(scenarios=scenario)


def outcomes(row, code):
    return dict(
        axes=row["setup_or_axes"],
        horizon="End of one round under the named preset",
        samples=[
            dict(
                name=f"case{i}", seen="choose", options=dict(zip(row["moves"], points, strict=True))
            )
            for i, points in enumerate(row["replays"][code])
        ],
    )


async def identity(client):
    status = await call(client, "dataset_status")
    check(
        status["edition"] == EDITION and status["retrieval"] == "vectors_and_text", "Wrong release"
    )
    tools = {t.name: t.annotations for t in (await client.list_tools()).tools}
    check("investigate_player_reports" not in tools, "Unexpected provider")
    for name in ("inspect_tradeoffs", "compare_decision_paths", "locate_player_reports"):
        a = tools[name]
        check(a and a.read_only_hint and not a.open_world_hint, "Local read-only tools required")


async def numbers(client, row):
    table = {}
    trace = {}
    for build in sorted(row["builds"]):
        if row["mode"] == "cues":
            name = "compare_decision_paths"
            params = dict(
                edit=dict(
                    before=translate(row, "A"),
                    after=translate(row, build),
                    previous=0,
                    preserve=["menus", "outcomes"],
                )
            )
            result = await call(client, name, **params)
            check(
                result["after"]["search_complete"] and not result["violations"],
                "Protected behavior changed",
            )
            best = result["after"]
            for k in ("hindsight", "restricted", "full_history"):
                check(best[k]["lower"] == best[k]["upper"], "Open bounds")
            table[build] = dict(
                current_only=best["restricted"]["lower"],
                remember_start=best["full_history"]["lower"],
                knowing_case=best["hindsight"]["lower"],
            )
        else:
            name = "inspect_tradeoffs"
            params = dict(study=outcomes(row, build))
            result = await call(client, name, **params)
            check(len(result["menus"]) == 1, "Unexpected visible choice")
            table[build] = {
                opt["action"]: opt["guaranteed_mean"] for opt in result["menus"][0]["options"]
            }
        trace[build] = dict(tool=name, input=digest(params), result=digest(result))
    return table, trace


async def ask(questions):
    # Always use a new server conversation. Keep raw IDs on the verifier side.
    replies = {}
    with TemporaryDirectory(prefix="funatlas-archives-") as temp:
        async with process(Path(temp), "hybrid") as client:
            await identity(client)
            for code, issue in questions.items():
                params = dict(request=dict(titles="genre_only", **issue))
                result = await call(client, "locate_player_reports", **params)
                data = result["evidence"]
                check(
                    data["edition"] == EDITION
                    and data["genre"] == issue["genre"]
                    and not data["receipts"]
                    and not data["apps"],
                    "Wrong evidence scope",
                )
                check(len(data["observations"]) <= 8, "Unexpected evidence window")
                reports = {
                    chr(97 + i): dict(
                        key=x["key"], document=x["document"], statement=x["statement"]
                    )
                    for i, x in enumerate(data["observations"])
                }
                check(
                    len(reports) == len({x["document"] for x in reports.values()}),
                    "Duplicate evidence",
                )
                replies[code] = dict(reports=reports, request=params, receipt=digest(result))
    return replies
