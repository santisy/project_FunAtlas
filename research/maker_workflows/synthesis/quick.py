"""Paired retrospective latency and hit positions for a single-call alternative to locate."""

import argparse
import asyncio
from time import perf_counter

import numpy as np
from mcp import Client

from funatlas.studio import (
    evidence_intent,
    player_desk,
    player_panel,
    research_plan,
    statement_index,
)
from funatlas.studio.billing import charged
from funatlas.studio.evidence_search import Finder
from funatlas.studio.revision_types import snapshot
from research.maker_workflows.engine.agent_cases import call

from . import controls, targets
from .answers import make_question
from .attribution import compare, position
from .cohort import HERE, ROOT, immutable, read, require
from .meter import SCALE, obtain
from .pilot import opened
from .recorded import Recorder
from .seal import digest
from .select_dev import prepare

FOLDER = ROOT / "quick"


def population(name):
    if name == "replication":
        return targets.BASE, targets.trial(), read(targets.BASE / "draw.json")["keys"]
    source = controls.cases()
    docs = {q: source[q] for q in sorted(source) if source[q]["stratum"] == "target"}
    if name == "start":
        docs = dict(list(docs.items())[:12])
    return controls.BASE, controls.questions(docs), {q: r["target"] for q, r in docs.items()}


def before(name):
    require(name in ("start", "prior", "replication"), "Unknown group")
    from pathlib import Path

    paths = [
        HERE / "quick.py",
        HERE / "shortlist-plan.md",
        Path("src/funatlas/studio/player_desk.py"),
    ]
    immutable(FOLDER / "method-panel.json", {str(p): digest(p) for p in paths})
    if name == "start":
        return
    pilot = read(FOLDER / "start/summary.json")
    r = pilot["first8"]["A"]
    require(
        r["second"] >= 9 and len(r["losses"]) <= 1 and not pilot["invalid"],
        "First twelve did not pass",
    )


def material(lib, base, tasks):
    finder = Finder(lib, statement_index.load(ROOT / "notes.f32", lib.pack))
    state = snapshot(lib)
    old = read(base / "plans.json")
    previous = {q: research_plan.Plan.model_validate(old[q]) if old[q] else None for q in tasks}
    full = prepare(finder, tasks, previous)
    windows = read(base / "windows.json")
    payloads = {}
    panels = {}
    prior = {}
    for q, t in tasks.items():
        query = make_question(t)
        data = finder.find(query, state)
        offered, body = player_desk.offer(finder, query, data)
        # The free panel and the single-call path use the unbatched operator.
        # A multi-probe matrix product can change near-tied results.
        panel = player_panel.view(finder, player_panel.Request(**query.model_dump()))
        require(0 < len(offered) <= 32 and offered == panel.keys[: len(offered)], "Panel mismatch")
        require(data.contextual[:8] == full[q]["result"].contextual[:8], "Top eight changed")
        require("B" not in windows or offered[:8] == windows["B"][q], "Changed local baseline")
        payloads[q] = body
        panels[q] = offered
        prior[q] = dict(A=windows["A"][q], L=windows["L"][q])
    for stage, requests in (
        ("intent", {q: evidence_intent.request(t["question"]) for q, t in tasks.items()}),
        ("plan", {q: research_plan.request(t["question"], t["genre"]) for q, t in tasks.items()}),
        ("pick", {q: r["body"] for q, r in full.items()}),
    ):
        # Validate the exact calls the three-stage control would need, never charge for them again.
        for q, r in obtain(stage, requests).items():
            prior[q][stage] = dict(digest=r.input_sha256, ms=r.ms, amount=charged(r))
    return payloads, panels, prior


async def run(name, live):
    before(name)
    folder = FOLDER / name
    base, tasks, _ = population(name)
    with opened() as lib:
        payloads, panels, prior = material(lib, base, tasks)
        immutable(folder / "prior.json", prior)
        immutable(folder / "panels.json", panels)
        # Reuse any identical requests, including the pilot and any prior no-plan cases.
        ceiling = {"start": 419, "prior": 434, "replication": 471}[name] * SCALE // 100
        replies = obtain("pick", payloads, live=live, ceiling=ceiling)
    immutable(
        folder / "single.json",
        {q: dict(digest=r.input_sha256, ms=r.ms, amount=charged(r)) for q, r in replies.items()},
    )


async def replay(name):
    before(name)
    folder = FOLDER / name
    _, tasks, target = population(name)
    prior = read(folder / "prior.json")
    panels = read(folder / "panels.json")
    replies = read(folder / "single.json")
    log = {}
    timing = []
    with opened() as lib:
        relay = Recorder()
        async with Client(player_desk.server(lib, ROOT / "notes.f32", relay)) as client:
            for q, t in tasks.items():
                start = perf_counter()
                req = make_question(t).model_dump(exclude_none=True)
                page = await call(client, "locate_player_reports", question=req)
                local = (perf_counter() - start) * 1000
                keys = await inspection_with_one_receipt(client, page, t, replies[q])
                require(
                    relay.items[-1] == ("brief-locate", replies[q]["digest"])
                    and len(relay.items) == len(log) + 1,
                    "Receipt drift",
                )
                require(
                    set(keys) <= set(panels[q]) and len(keys) == 8 and not page["discussion"],
                    "Mismatched output",
                )
                selected = [x["key"] for x in page["observations"] if x["selected"]]
                require(keys[: len(selected)] == selected, "Unexpected order")
                log[q] = dict(
                    keys=keys,
                    selected=selected,
                    identity=page["identity"],
                    status="ok" if selected else page["limitations"][0],
                    ranks={
                        a: position(rows, target[q])
                        for a, rows in (
                            ("A", prior[q]["A"]),
                            ("L", prior[q]["L"]),
                            ("quick", keys),
                            ("B", panels[q]),
                        )
                    },
                )
                timing.append([local, replies[q]["ms"], local + replies[q]["ms"]])
    immutable(folder / "mcp.json", log)
    if not (folder / "ms.json").exists():
        immutable(folder / "ms.json", timing)
    result = summarize(folder)
    immutable(folder / "summary.json", result)
    print(
        name,
        {
            f: {k: (n["first"], n["second"]) for k, n in result[f].items()}
            for f in ("first1", "first8")
        },
        result["ratio"],
        result["p50_p95"],
        result["invalid"],
        flush=True,
    )


async def inspection_with_one_receipt(client, page, t, expected):
    receipts = page["receipts"]
    require(
        len(receipts) == 1
        and receipts[0]["input_sha256"] == expected["digest"]
        and receipts[0]["stage"] == "locate"
        and page["discussion"] is None,
        "Unverified call",
    )
    inspected = await call(client, "inspect_evidence", **page["inspect_evidence"])
    keys = []
    for row, note in zip(page["observations"], inspected["records"], strict=True):
        require(
            row["genre"] == t["genre"]
            and row["channel"] in {"review", "discussion"}
            and row["document"] == note["digest"]
            and row["channel"] == note["source"]
            and all(
                row[k] == note[k] for k in ("key", "game", "genre", "app", "statement", "limit")
            ),
            "Wrong selected evidence",
        )
        keys.append(row["key"])
    require(
        len(keys) == len(set(keys))
        and page["inspect_evidence"] == dict(edition=page["edition"], keys=keys),
        "Wrong inspection handle",
    )
    return keys


def summarize(folder):
    log = read(folder / "mcp.json")
    prior = read(folder / "prior.json")
    calls = read(folder / "single.json")
    result = {}
    for n in (1, 3, 8):
        sets = {
            a: {q for q, v in log.items() if v["ranks"][a] and v["ranks"][a] <= n}
            for a in ("A", "B", "L", "quick")
        }
        result[f"first{n}"] = {k: compare(sets[k], sets["quick"]) for k in ("A", "B", "L")}
    cost = sum(v["amount"] for v in calls.values())
    triple = sum(v[a]["amount"] for v in prior.values() for a in ("intent", "plan", "pick"))
    full = [sum(v[a]["ms"] for a in ("intent", "plan", "pick")) for v in prior.values()]
    result.update(
        amount=cost,
        three_stage=triple,
        ratio=cost / triple,
        control_time=np.quantile(full, [0.50, 0.95]).tolist(),
        invalid=[q for q, r in log.items() if "failed" in r["status"]],
        p50_p95=np.quantile(read(folder / "ms.json"), [0.5, 0.95], axis=0).tolist(),
    )
    return result


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("group", choices=("start", "prior", "replication"))
    ap.add_argument("--live", action="store_true")
    ap.add_argument("--replay", action="store_true")
    cfg = ap.parse_args()
    if cfg.replay:
        require(not cfg.live, "Offline replay only")
        asyncio.run(replay(cfg.group))
    else:
        asyncio.run(run(cfg.group, cfg.live))
