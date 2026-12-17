"""Exercise the installed local service and replay the old paid route from exact receipts."""

import asyncio
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

import numpy as np
from mcp import Client

from funatlas.studio import player_desk
from funatlas.studio.choice_tree import ChoiceStudy
from funatlas.studio.genres import LABELS
from research.maker_workflows.engine.agent_cases import call
from scripts.studio.trial4.domain import INPUT, SEEDS

from . import desk_probe, quick
from .answers import make_question
from .cohort import ROOT, fingerprint, fresh, immutable, read, require
from .pilot import opened
from .recorded import Recorder
from .seal import digest
from .sky_replay import public_tree
from .transport import inspection

INDEX = ROOT / "notes.f32"
OUT = ROOT / "acceptance"


async def verify_edit(client, row, edit, expected):
    req = row["request"]
    target = row["D"]
    panel = await call(client, "challenge_design", request=req)
    require(
        panel["identity"] == target["identity"]
        and await inspection(client, panel["evidence"], req) == target["keys"]
        and panel["behavior"] == target["behavior"]
        and panel["risk"] == target["risk"],
        "Changed review",
    )
    keys = [target["keys"][i - 1] for i in edit["cite"]]
    revision = dict(
        identity=panel["identity"],
        action=edit["action"],
        rationale=edit["rationale"],
        final={k: edit[k] for k in ("proposal", "test")},
        evidence=keys,
        connection=edit["link"],
    )
    result = await call(client, "resolve_design_review", request=req, revision=revision)
    require(
        result["identity"] == expected["receipt"]
        and result["result"] == revision
        and result["before"] == req["draft"]
        and await inspection(client, result["references"], req) == keys == expected["keys"],
        "Changed references",
    )
    changed = dict(req, draft=dict(req["draft"], proposal="Keep the original rule for now."))
    require(changed != req, "Expected different proposal")
    bad = await client.call_tool(
        "resolve_design_review", {"request": changed, "revision": revision}
    )
    require(bad.is_error, "Stale receipt accepted")
    return len(keys)


async def charts(client):
    saved = read(ROOT / "choices/sky-policy.json")["builds"]
    seen = set()
    for name, entry in saved.items():
        report = entry["report"]
        if report["build"] in seen:
            continue
        seen.add(report["build"])
        chart = read(INPUT / name / "chart.json")
        body = ChoiceStudy(scenarios=[public_tree(chart, s) for s in SEEDS], build=report["build"])
        reply = await call(client, "inspect_choice_space", study=body.model_dump(exclude_none=True))
        require(reply == report, "Proof changed in transit")
    bad = await client.call_tool(
        "inspect_choice_space",
        {"study": {"scenarios": [{"name": "x", "nodes": [{"seen": "go", "moves": {"act": 1}}]}]}},
    )
    require(bad.is_error, "Invalid tree accepted")
    return len(seen)


async def stdio():
    old = read(ROOT / "desk/verified.json")
    additions = {"inspect_choice_space", "challenge_design", "resolve_design_review"}
    dataset = ROOT / "challenge"
    source, edits, verified = (
        read(dataset / (f + ".json")) for f in ("source", "changes", "verified")
    )
    timing, review_ms = [], []
    with TemporaryDirectory(prefix="funatlas-keyless-") as home:
        start = perf_counter()
        async with desk_probe.connect(Path(home), INDEX) as client:
            tools = {t.name: t.annotations for t in (await client.list_tools()).tools}
            require(set(tools) == set(old["tools"]) | additions, "Tool registration drift")
            for k in additions:
                require(
                    tools[k].read_only_hint and not tools[k].open_world_hint,
                    "Unexpected permission",
                )
            status = await call(client, "dataset_status")
            require(
                status["edition"] == old["edition"] and status["retrieval"] == "vectors_and_text",
                "Changed dataset",
            )
            cold = perf_counter() - start
            for genre in LABELS:
                results, times = await desk_probe.probe(client, genre)
                require(results == old["captures"][genre], "Changed continuation")
                timing.append(times)
            task = fresh()["e24"]
            page = await call(
                client,
                "gather_player_evidence",
                question=dict(query=task["question"], genre=task["genre"]),
            )
            require(
                len(await inspection(client, page, task)) == 8,
                "Ordinary preposition restricted scope",
            )
            print("Keyless stdio", len(timing), "genres, title check passed", flush=True)
            citations = {}
            for q, row in source.items():
                start = perf_counter()
                citations[q] = await verify_edit(client, row, edits["D"][q], verified[q]["D"])
                review_ms.append((perf_counter() - start) * 1e3)
            count = await charts(client)
    record = dict(
        tools=sorted(tools),
        genres=len(timing),
        title=fingerprint(page["inspect_evidence"]),
        stale_selections=3 * len(timing),
        rejected_drafts=len(citations),
        resolved=len(citations),
        citations=sum(citations.values()),
        uncited=sum(i == 0 for i in citations.values()),
        charts=count,
        malformed_charts=1,
    )
    immutable(OUT / "stdio.json", record)
    metrics = dict(
        cold=round(cold, 3),
        order=["open", "cite", "gather", "next"],
        times=np.quantile(timing, [0.5, 0.95], axis=0).round(3).tolist(),
        review_with_rejection_ms=np.quantile(review_ms, [0.5, 0.95]).round(3).tolist(),
    )
    if not (OUT / "times.json").exists():
        immutable(OUT / "times.json", metrics)
    print(record, metrics, flush=True)


async def replay():
    relay = Recorder()
    locked = ROOT / "published/evidence.json"
    require(
        digest(locked) == "71f60646e1715d1dea1e262841908f53be197541c0e3631c57e1aa2e282bbe04",
        "Unverified input",
    )
    questions = read(locked)["tasks"]
    with opened() as lib:
        async with Client(player_desk.server(lib, INDEX, relay)) as client:
            for group in ("prior", "replication"):
                path = quick.FOLDER / group
                population = "earlier" if group == "prior" else "control"
                tasks = {
                    q: {k: row[k] for k in ("question", "genre", "kind")}
                    for q, row in questions[population].items()
                }
                inputs = read(path / "single.json")
                outputs = read(path / "mcp.json")
                require(tasks.keys() == inputs.keys() == outputs.keys(), "Question drift")
                for q, t in tasks.items():
                    previous = len(relay.items)
                    page = await call(
                        client,
                        "locate_player_reports",
                        question=make_question(t).model_dump(exclude_none=True),
                    )
                    keys = await quick.inspection_with_one_receipt(client, page, t, inputs[q])
                    selected = [row["key"] for row in page["observations"] if row["selected"]]
                    expected = outputs[q]
                    require(
                        keys == expected["keys"]
                        and selected == expected["selected"]
                        and page["identity"] == expected["identity"]
                        and len(relay.items) == previous + 1
                        and relay.items[-1] == ("brief-locate", inputs[q]["digest"]),
                        "Selection replay changed",
                    )
                print(group, len(tasks), "matched recorded replies", flush=True)
    require(
        (len(questions["earlier"]), len(questions["control"]), len(relay.items)) == (48, 96, 144),
        "Unexpected call count",
    )
    immutable(
        OUT / "replay.json",
        dict(replayed=len(relay.items), live=0, receipts=fingerprint(sorted(relay.items))),
    )


async def main():
    await stdio()
    await replay()


if __name__ == "__main__":
    asyncio.run(main())
