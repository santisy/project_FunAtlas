"""Verify paired tool calls over real in-process MCP clients, one fresh session per arm."""

import argparse
import asyncio
from contextlib import ExitStack

from mcp import Client

from funatlas.flash import Flash
from funatlas.studio import advisor, design_mcp, gateway
from funatlas.studio.billing import SCALE
from funatlas.studio.design_evidence import channel_of
from funatlas.studio.discovery import cite
from research.evidence_loop.meter import Tape
from research.maker_workflows.development_cases import cases, criteria

from .bench import ROOT, read, write
from .meter import EngineMeter
from .panels import documents, masked, present
from .vectors import temporary

ARMS = ("published", "candidate")


def requests(item):
    first = dict(question=item["question"], genre=item["genre"], new_project=True)
    if item.get("kind") == "design":
        first["brief"] = item["brief"]
        return [
            first,
            dict(question=item["followup"], genre=item["genre"], observation=item["observation"]),
        ]
    return [dict(first, channel="players")]


def check(lib, data, params):
    if data["edition"] != lib.edition:
        raise ValueError("Wrong edition")
    scope = data["grounding"]["scope"]
    shown = data["retrieved"]
    ranks = data.get("assessment", {})
    checked = [
        *shown,
        *ranks.get("candidates", []),
        *data.get("inspect_comparisons", {}).get("keys", []),
    ]
    if ranks and (set(shown) - set(ranks["candidates"]) or shown != ranks["shortlist"]):
        raise ValueError("Unexpected evidence selection")
    for k in checked:
        app = lib.pack.apps[k]
        channel = channel_of(lib.pack, k)
        if (
            (scope["apps"] and app not in scope["apps"])
            or (scope["channels"] and channel not in scope["channels"])
            or lib.pack.genres[app] != params["genre"]
            or (params.get("channel") == "players" and channel not in {"review", "discussion"})
        ):
            raise ValueError("Source escaped filters")
    if len(set(shown)) != len(shown):
        raise ValueError("Duplicate key")
    keys = [r["key"] for r in data["references"]]
    if (
        keys != [r["key"] for r in data["sources"]]
        or keys != [r["key"] for r in data["grounding"]["origins"]]
        or not set(keys) <= set(shown)
    ):
        raise ValueError("Broken provenance")
    for ref in data["references"]:
        if ref["excerpt"] != cite(lib.pack, ref["key"]).statement:
            raise ValueError("Wrong excerpt")
    return list(dict.fromkeys(keys + data.get("inspect_comparisons", {}).get("keys", [])))


async def run_client(lib, tape, arm, params, policy):
    server = (
        design_mcp.server(lib, tape)
        if arm == "published"
        else gateway.server(lib, tape, policy=policy)
    )
    results = []
    receipts = []
    async with Client(server, read_timeout_seconds=300) as client:
        for fields in params:
            begin = len(tape.calls)
            response = await client.call_tool("consult_design", fields)
            calls = [r["reply"] for r in tape.calls[begin:]]
            receipts.extend(calls)
            record = dict(
                model_ms=sum(c["ms"] for c in calls),
                digests=[c["input_sha256"] for c in calls],
                error=None,
                result=None,
                inspected=[],
            )
            if response.is_error:
                if not calls or any(c["finish"] != "stop" for c in calls):
                    raise ValueError("Incomplete paid turn. Check the billing ledger")
                message = response.content[0].text
                if "verified response" not in message:
                    raise ValueError("Unexpected MCP failure: " + message[:130])
                record["error"] = "invalid_response"
            else:
                data = response.structured_content
                keys = check(lib, data, fields)
                if [r["input_sha256"] for r in data["receipts"]] != record["digests"]:
                    raise ValueError("Unaccounted request")
                if keys:
                    inspected = await client.call_tool(
                        "inspect_evidence", dict(edition=lib.edition, keys=keys)
                    )
                    if inspected.is_error:
                        raise ValueError("Inspection failure")
                    records = inspected.structured_content["records"]
                    if [r["key"] for r in records] != keys or any(
                        r["statement"] != cite(lib.pack, r["key"]).statement for r in records
                    ):
                        raise ValueError("Incorrect verification link")
                record.update(result=data, inspected=keys)
            results.append(record)
    tape.complete()
    return dict(
        turns=results,
        cost=tape.cost,
        calls=len(receipts),
        edition=lib.edition,
        input_tokens=sum(c["usage"]["prompt_tokens"] for c in receipts),
        output_tokens=sum(c["usage"]["completion_tokens"] for c in receipts),
    )


async def pairs(lib, items, *, name, policy, meter, workers=3):
    folder = ROOT / name
    folder.mkdir(exist_ok=True, parents=True)
    limit = asyncio.Semaphore(workers)

    async def one(i, q):
        async with limit:
            trials = {}
            fields = requests(items[q])
            for arm in ARMS if i % 2 == 0 else ARMS[::-1]:
                path = folder / (q + "-" + arm + ".json")
                tape = Tape(ROOT / "calls" / name / q / arm, f"{name}-{q}-{arm}", meter)
                obj = await run_client(lib, tape, arm, fields, policy)
                if path.exists() and read(path) != obj:
                    raise ValueError("Replay did not reproduce a complete response")
                write(path, obj)
                trials[arm] = obj
            print(
                q,
                sum(x["calls"] for x in trials.values()),
                round(sum(x["cost"] for x in trials.values()) / SCALE, 6),
                sum(bool(turn["error"]) for x in trials.values() for turn in x["turns"]),
                flush=True,
            )
            return q, trials

    results = dict(await asyncio.gather(*(one(i, k) for i, k in enumerate(items))))
    write(folder / "results.json", results)
    return results


def compare(items, name, policy, hosted, *, ceiling):
    with temporary() as lib, ExitStack() as stack:
        _ = lib.statements
        meter = EngineMeter(stack.enter_context(Flash()), ceiling=ceiling) if hosted else None
        return asyncio.run(pairs(lib, items, name=name, policy=policy, meter=meter))


def development():
    return {
        c.id: dict(question=c.question, genre=c.genre, criterion=criteria()[c.id])
        for c in cases()
        if c.group == "maker_questions"
    }


def panel(root, rows, items, group, index):
    docs = documents()
    data = {
        q: {k: present(case["turns"][index]["result"], docs) for k, case in rows[q].items()}
        for q in items
    }
    prompts = {}
    for q, item in items.items():
        fields = {k: v for k, v in item.items() if v and k not in {"genre", "kind"}}
        if group == "design":
            fields.pop("followup", None)
            fields.pop("observation", None)
        if group == "followup":
            for key, arm in rows[q].items():
                data[q][key] = dict(
                    first=present(arm["turns"][0]["result"], docs), second=data[q][key]
                )
        prompts[q] = fields
    masked(root, prompts, data, group)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--hosted", action="store_true")
    ap.add_argument("--panel", action="store_true")
    args = ap.parse_args()
    items = development()
    if args.panel:
        panel(ROOT / "original-qa", read(ROOT / "original" / "results.json"), items, "source", 0)
    else:
        compare(
            items,
            "original",
            advisor.Policy(accounts="staged", design="isolated"),
            args.hosted,
            ceiling=240 * SCALE // 100,
        )
