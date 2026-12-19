"""Scripted local MCP demonstration. The farm, proposal and game states are fictional."""

from __future__ import annotations

import argparse
import asyncio
from pathlib import Path
from tempfile import TemporaryDirectory

from mcp import Client

from ..common import HERE, check, digest, read, save
from .acceptance import TOOLS, parameters

PACK = HERE / "evidence" / "mcp-linked.json"
APP = 2666510
BRIEF = dict(
    project="terrace-garden",
    build="sowing-a",
    question="When workers plant for me, what can I still decide?",
    rules=[
        dict(
            name="no-overwrite",
            text="A worker cannot replace a standing crop.",
            event="sow",
            expect=dict(field="kept", op="eq", value=dict(given="standing")),
            required=["empty", "partial", "full"],
        ),
        dict(
            name="keep-choice",
            text="An unlocked farm still offers at least two crop plans.",
            event="sow",
            expect=dict(field="plans", op="ge", value=dict(value=2, unit="plans")),
            required=["empty", "partial", "full"],
        ),
    ],
)
WHY = (
    (
        "Both let a worker handle farm operations.",
        "Here the worker follows a crop plan. The rule does not specify a sowing trigger.",
    ),
    (
        "An empty field may matter when deciding when to sow.",
        "This is only one reported condition. Our build defines its own trigger.",
    ),
    (
        "The player describes a shift toward planning.",
        "Our two plans could still lead to identical harvests.",
    ),
    (
        "The player describes finishing by simply waiting.",
        "Completion in the reference game might have a different objective.",
    ),
)


def amount(v, unit):
    return dict(value=v, unit=unit)


def proposal(version, rule, accounts, repair):
    citations = [rule] + [a["player"]["source"] for a in accounts]
    analogies = [
        dict(source=src, parallel=positive, difference=diff)
        for src, (positive, diff) in zip(citations, WHY, strict=True)
    ]

    def state(kept, n):
        return dict(kept=amount(kept, "crops"), plans=amount(n, "plans"))

    rows = [
        dict(
            case=name,
            event="sow",
            given=dict(standing=amount(n, "crops")),
            baseline=state(n, 2),
            candidate=state(n if repair else 0, 2 if repair else 1),
        )
        for name, n in zip(("empty", "partial", "full"), (0, 1, 4), strict=True)
    ]
    return dict(
        connections=[a["connection"] for a in accounts],
        submission=dict(
            revision=version,
            idea=dict(
                name="sow-plan",
                change=(
                    "Sow only after the last crop clears. Keep two player-selected crop plans."
                    if repair
                    else "Replace the field immediately with the only preset."
                ),
                prediction="A choice of crop plans could keep planning relevant after automation.",
                reverse_if="Different plans produce the same harvest and cost on matched plots.",
                analogies=analogies,
            ),
            examples=dict(origin="hypothetical", observations=rows),
        ),
    )


def config(directory, *, prepared=False):
    p = parameters(directory, False, prepared=prepared)
    p.args.append("--linked")
    return p


async def exercise(home, *, prepared=False):
    calls = []

    async def call(client, name, /, error=False, **params):
        reply = await client.call_tool(name, params)
        check(bool(reply.is_error) == error, f"Unexpected result on {name}")
        record = {"error": True} if error else reply.structured_content
        check(type(record) is dict, "No typed response")
        calls.append(
            dict(client=1 if client is first else 2, tool=name, arguments=params, result=record)
        )
        return record

    async with Client(config(home, prepared=prepared), read_timeout_seconds=75) as first:
        tools = (await first.list_tools()).tools
        check(
            {t.name for t in tools} == TOOLS | {"find_rule_experiences", "check_linked_change"}
            and all(
                t.input_schema and t.output_schema and not t.annotations.open_world_hint
                for t in tools
            ),
            "Unverified tool profile",
        )
        version = (await call(first, "set_design_brief", request={"brief": BRIEF}))["revision"]
        request = dict(question="automatic sowing", app=APP)
        found = await call(first, "find_rule_experiences", request=request)
        (group,) = found["groups"]
        rule = group["rule"]["source"]
        sources = group["accounts"]
        check(len(sources) == 5, "Missing accompanying accounts")
        accounts = [
            next(a for a in sources if x in a["player"]["statement"])
            for x in ("field is empty", "macro planning", "enough to finish")
        ]
        attempt = proposal(version, rule, accounts, False)
        await call(first, "open_design_source", source=rule)
        await call(first, "check_linked_change", error=True, change=attempt)
        for a in accounts:
            await call(first, "open_design_source", source=a["player"]["source"])
        missing = proposal(version, rule, accounts, False)
        missing["submission"]["idea"]["analogies"].pop(0)
        await call(first, "check_linked_change", error=True, change=missing)
        invalid = dict(attempt, connections=["0" * 64])
        await call(first, "check_linked_change", error=True, change=invalid)
        bad = await call(first, "check_linked_change", change=attempt)
        check(
            bad["status"] == "counterexample"
            and bad["checks"]["rules"][0]["example"]["case"] == "partial"
            and bad["checks"]["rules"][1]["example"]["case"] == "empty",
            "Failed counterexample",
        )
        repair = proposal(version, rule, accounts, True)
        repair["submission"]["replaces"] = bad["receipt"]
        good = await call(first, "check_linked_change", change=repair)
        check(
            good["status"] == "within_sample"
            and good["maker_hypothesis"]
            and good["distinct_documents"] == 4,
            "Missing dependencies",
        )
        question = accounts[0]["player"]["source"]
        await call(
            first,
            "challenge_design_source",
            challenge=dict(
                revision=version,
                source=question,
                objection="The account may describe an earlier trigger. Confirm the current behavior independently.",
            ),
        )
        held = await call(first, "read_design_check", name="sow-plan")
        check(
            held["status"] == "withheld"
            and not held.get("maker_hypothesis")
            and held["checks"]
            and len(held["records"]) == 3
            and held["holds"][0]["key"] == question["key"],
            "Stale hypothesis",
        )
        subset = await call(first, "find_rule_experiences", request=request)
        check(
            subset["groups"][0]["accounts"] == [v for v in sources if v not in accounts[:1]],
            "Withdrawal failed",
        )
        await call(first, "check_linked_change", error=True, change=repair)
        async with Client(config(home, prepared=prepared), read_timeout_seconds=75) as second:
            initial = await call(second, "design_review_status")
            check(
                not initial["challenged"] and not initial["reports"] and not initial.get("brief"),
                "Session leak",
            )
            other = await call(second, "find_rule_experiences", request=request)
            check(other == found, "Second process inherited an objection")
        await call(
            first,
            "challenge_design_source",
            challenge=dict(
                revision=version,
                source=rule,
                objection="No matching build date for the rule has been established.",
            ),
        )
        hidden = await call(first, "find_rule_experiences", request={"app": APP})
        check(not hidden["groups"] and hidden["matching_rules"] == 0, "Orphaned player link")
        separate = await call(first, "open_design_source", source=accounts[1]["player"]["source"])
        check(separate["role"] == "player", "An otherwise available player account was lost")
    return calls


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--record", action="store_true")
    with TemporaryDirectory() as temp:
        calls = asyncio.run(exercise(Path(temp)))
    if cli.parse_args().record:
        save(PACK, calls)
    else:
        check(calls == read(PACK), "Changed recorded interaction")
    print(
        len(calls),
        "calls",
        sum(c["result"].get("error", False) for c in calls),
        "deliberate errors",
        digest(calls),
    )
