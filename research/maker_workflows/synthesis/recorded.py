"""Replay the metered path through functional MCP and compare every displayed record and receipt."""

import argparse
import asyncio
from time import perf_counter

import numpy as np
from mcp import Client

from funatlas.flash import request_digest
from funatlas.studio.evidence_gateway import server
from research.evidence_loop.meter import Tape
from research.maker_workflows.engine.agent_cases import call

from .cohort import ROOT, immutable, read, require
from .pilot import opened


class Recorder:
    def __init__(self):
        self.items = []

    def __call__(self, stage, body):
        name = {
            "brief-mode": "intent",
            "brief-plan": "plan",
            "brief-pick": "sides",
            "brief-locate": "pick",
            "brief-draft": "response",
            "brief-correct": "response",
        }[stage]
        key = request_digest(body)
        path = ROOT / "tapes" / name / key
        require((path / "00.json").is_file(), "No matching receipt for " + stage + " " + key[:10])
        tape = Tape(path, name)
        reply = tape("turn", body)
        tape.complete()
        self.items.append((stage, key))
        return reply


async def run(base, tasks):
    outputs = read(base / "answers.json")["E"]
    lists = read(base / "windows.json")["E"]
    baseline = read(base / "windows.json")["A"]
    located = read(base / "windows.json")["L"]
    produced = read(base / "answers.json")["L"]
    profiles = read(base / "selector.json")
    modes = read(base / "inference.json")
    relay = Recorder()
    summary = {}
    timings = []
    with opened() as lib:
        async with Client(server(lib, ROOT / "notes.f32", relay)) as client:
            for q, t in tasks.items():
                old = len(relay.items)
                start = perf_counter()
                page = await call(
                    client,
                    "consult_player_evidence",
                    question=dict(query=t["question"], genre=t["genre"]),
                )
                local = (perf_counter() - start) * 1e3
                keys = [r["key"] for r in page["observations"]]
                require(keys == lists[q], "Displayed window changed " + q)
                require(page["supplement"] == profiles[q]["added"], "Extra evidence changed")
                draft = outputs[q]["draft"]
                expected = (
                    dict(
                        mode=modes[q],
                        citations=outputs[q]["keys"],
                        **{k: draft[k] for k in ("missing", "test", "hypothesis")},
                    )
                    if draft
                    else None
                )
                require(page["discussion"] == expected, "Different answer " + q)
                require(
                    {r["key"] for r in page["observations"] if r["selected"]}
                    == set(outputs[q]["keys"]),
                    "Different citations",
                )
                checked = await call(client, "inspect_evidence", **page["inspect_evidence"])
                require(
                    [r["key"] for r in checked["records"]] == keys
                    and all(
                        r["statement"] == p["statement"]
                        and r["digest"] == p["document"]
                        and r["limit"] == p["limit"]
                        for r, p in zip(checked["records"], page["observations"], strict=True)
                    ),
                    "Changed inspection",
                )
                require(
                    relay.items[old:]
                    == [("brief-" + r["stage"], r["input_sha256"]) for r in page["receipts"]],
                    "Missing receipt",
                )
                require(len(relay.items) - old <= 5, "Unbounded model calls")
                elapsed = round(sum(r["ms"] for r in page["receipts"]), 3)
                summary[q] = dict(
                    identity=page["identity"],
                    issues=page["limitations"],
                    notes=len(keys),
                    provider_ms=elapsed,
                    stages=[r["stage"] for r in page["receipts"]],
                    supplement=len(page["supplement"]),
                )
                timings.append([local, elapsed, local + elapsed])
                bare = await call(
                    client,
                    "prepare_player_brief",
                    question=dict(query=t["question"], genre=t["genre"]),
                )
                require(
                    page["identity"] == bare["identity"]
                    and bare["discussion"] is None
                    and len(bare["receipts"]) <= 3
                    and bare["inspect_evidence"] == page["inspect_evidence"]
                    and not any(r["selected"] for r in bare["observations"]),
                    "Evidence-only boundary",
                )
                located_page = await call(
                    client,
                    "consult_player_evidence",
                    question=dict(query=t["question"], genre=t["genre"], strategy="locate"),
                )
                require(
                    [r["key"] for r in located_page["observations"]] == located[q],
                    "Locate mismatch",
                )
                value = produced[q]["draft"]
                target = (
                    dict(
                        mode=modes[q],
                        citations=produced[q]["keys"],
                        **{k: value[k] for k in ("missing", "test", "hypothesis")},
                    )
                    if value
                    else None
                )
                require(located_page["discussion"] == target, "Locate reply changed")
                lookup = await call(client, "inspect_evidence", **located_page["inspect_evidence"])
                require(
                    [(r["key"], r["statement"]) for r in lookup["records"]]
                    == [(r["key"], r["statement"]) for r in located_page["observations"]],
                    "Locate verification",
                )
                simple = await call(
                    client,
                    "find_examples",
                    filters=dict(query=t["question"], genre=t["genre"], channel="players", limit=8),
                )
                require([r["key"] for r in simple["results"]] == baseline[q], "Wrong baseline")
                if simple["results"]:
                    verified = await call(client, "inspect_evidence", **simple["inspect_evidence"])
                    require(
                        [(r["key"], r["statement"]) for r in verified["records"]]
                        == [(r["key"], r["statement"]) for r in simple["results"]],
                        "Unresolved reference",
                    )

    print(
        "MCP",
        len(tasks),
        len(relay.items),
        "statements",
        sum(x["notes"] for x in summary.values()),
        "notices",
        sum(bool(x["issues"]) for x in summary.values()),
        "warm local, provider sum, estimated sequential median/p95",
        np.quantile(timings[1:], [0.5, 0.95], axis=0).tolist(),
    )
    immutable(base / "mcp.json", summary)
    if not (base / "mcp-ms.json").exists():
        immutable(base / "mcp-ms.json", timings)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("set", choices=("controls", "fresh"))
    if ap.parse_args().set == "controls":
        from .controls import BASE, cases, questions

        asyncio.run(run(BASE, questions(cases())))
    else:
        from .cohort import fresh

        asyncio.run(run(ROOT / "fresh", fresh()))
