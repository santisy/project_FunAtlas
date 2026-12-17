"""Replay planner receipts through the v0.5 evidence-only route without a writer."""

import asyncio
from collections import Counter

from mcp import Client

from funatlas.studio import gateway
from research.evidence_loop.meter import Tape

from . import agent_cases, sessions
from .agent_cases import call
from .bench import ROOT, read
from .grades import require
from .panels import fingerprint
from .replication import save
from .vectors import temporary

OUT = ROOT / "planning"
GROUPS = ("original", "confirm", "replicate", "bridge")


def material(name):
    if name == "original":
        return sessions.development()
    if name == "confirm":
        return {q: r for q, r in agent_cases.cases().items() if r["study"] == name}
    return {q: r for q, r in read(ROOT / name / "tasks.json").items() if r["kind"] != "design"}


async def replay(lib, name, q, question, arm, prior):
    history = prior["turns"][0]
    payer = "plan" if "shared_calls" in prior else arm
    tape = Tape(ROOT / "calls" / name / q / payer, f"{name}-{q}-{payer}")
    request = sessions.requests(question)[0]
    del request["new_project"]
    service = gateway.server(lib, tape)
    async with Client(service, read_timeout_seconds=60) as client:
        result = await call(client, "prepare_evidence", request=request)
        keys = [r["key"] for r in result["records"]]
        require(len(keys) == len(set(keys)) <= 8, "Unexpected records")
        require(
            result["edition"] == lib.edition and result["grounding"]["intent"] == "source",
            "Wrong scope",
        )
        require(
            not result["grounding"]["origins"] and not result["history_turns"], "Promoted leads"
        )
        require(
            not set(result)
            & {"answer", "revision", "experiment", "memory", "mechanism", "references"},
            "New assertions",
        )
        if keys:
            proof = await call(client, "inspect_evidence", **result["inspect_evidence"])
            require(proof["records"] == result["records"], "Displayed source mismatch")
            for row in proof["records"]:
                require(
                    row["source"] in {"review", "discussion"} and row["genre"] == request["genre"],
                    "Escaped user filters",
                )
        else:
            require(result["inspect_evidence"] is None, "Empty lookup")
    counts = len(tape.calls)
    require(
        counts and all(r["stage"] == "understand" for r in result["receipts"]), "Called a writer"
    )
    require(
        [r["input_sha256"] for r in result["receipts"]] == history["digests"][:counts],
        "Changed planner input",
    )
    require(
        history["result"]["grounding"]["intent"] == result["planner_intent"],
        "Changed planner decision",
    )
    return dict(
        keys=keys,
        searches=result["searches"],
        inferred=result["planner_intent"],
        digest=fingerprint(result),
        calls=counts,
        units=tape.cost,
        old_cost=prior["cost"],
        old_calls=prior["calls"],
    )


async def collect(lib):
    data = {}
    for name in GROUPS:
        questions = material(name)
        old = read(ROOT / name / "results.json")
        for q, t in questions.items():
            for arm in ("published", "candidate"):
                row = await replay(lib, name, q, t, arm, old[q][arm])
                data[f"{name}/{q}/{arm}"] = row
        print(name, len(questions) * 2, flush=True)
    return data


def report(data):
    require(len(data) == 268, "Missing historical cases")
    scope = {}
    for arm in ("published", "candidate"):
        rows = [r for k, r in data.items() if k.endswith("/" + arm)]
        scope[arm] = dict(
            total=len(rows),
            routed_as=dict(Counter(r["inferred"] for r in rows)),
            empty=sum(not r["keys"] for r in rows),
            records=sum(len(r["keys"]) for r in rows),
            **{k: sum(r[k] for r in rows) for k in ("units", "calls", "old_calls", "old_cost")},
        )
    target = {}
    for name in ("replicate", "bridge"):
        refs = read(ROOT / name / "retrieval.json")["cases"]
        target[name] = sum(
            m["target"] in data[f"{name}/{q}/published"]["keys"] for q, m in refs.items()
        )
    return dict(
        routes=scope,
        intended_at_8=target,
        overrides=[k for k, row in data.items() if row["inferred"] != "source"],
    )


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True, parents=True)
    with temporary() as lib:
        trials = asyncio.run(collect(lib))
        save(OUT / "results.json", trials)
        summary = report(trials)
        save(OUT / "summary.json", summary)
        print(summary)
