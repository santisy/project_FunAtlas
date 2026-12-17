"""Collect the same 8-report budget per research method and recheck three conditions over stdio."""

import argparse
import asyncio
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

from mcp import Client, StdioServerParameters

from funatlas.studio import evidence_map, player_panel, statement_index
from funatlas.studio.evidence_search import Finder, Question, independent
from funatlas.studio.statement_search import weave
from funatlas.studio.window_selection import anchored
from research.maker_workflows.engine.agent_cases import call
from research.maker_workflows.engine.confirm_hosted import EDITION

from . import panel_probe
from .cohort import HERE, ROOT, fingerprint, immutable, read, require
from .mapping_draw import BASE, cases, draw, issue, plans
from .paired_plan import plans as old_probes
from .paired_plan import requests
from .pilot import opened, reference
from .release_data import visible
from .seal import digest
from .transfer_mcp import checked, fields

INDEX = ROOT / "notes.f32"
SRC = Path("src/funatlas/studio")
METHODS = "ABQSFMTL"
BLIND = "AQM"


def connect(home):
    return Client(
        StdioServerParameters(
            command=sys.executable,
            args=["-I", "-B", "-m", "funatlas.studio.workbench", "--index", str(INDEX.resolve())],
            cwd=home,
            env=dict(
                HOME=str(home),
                FUNATLAS_DB="postgresql:///funatlas",
                FUNATLAS_SCHEMA="funatlas",
                FUNATLAS_EDITION="v05",
                FUNATLAS_CACHE=str(Path(".cache").resolve()),
                HF_HUB_OFFLINE="1",
                TRANSFORMERS_OFFLINE="1",
                OPENBLAS_NUM_THREADS="1",
                DEEPSEEK_API_KEY="",
            ),
        ),
        read_timeout_seconds=120,
    )


def method():
    names = (
        "evidence_map",
        "workbench",
        "evidence_search",
        "statement_search",
        "statement_index",
        "player_panel",
        "window_selection",
        "channel_search",
        "retrieval",
        "snapshot_titles",
        "release",
    )
    research = (
        "mapping_search",
        "mapping_draw",
        "fusion_probe",
        "pilot",
        "panel_probe",
        "transfer_mcp",
        "judging",
        "maker",
        "targets",
    )
    files = [
        *(SRC / (s + ".py") for s in names),
        *(HERE / (s + ".py") for s in research),
        HERE / "mapping-plan.md",
        BASE / "dev.json",
        BASE / "draw.json",
        INDEX,
    ]
    immutable(BASE / "method.json", {str(f): digest(f) for f in files})


def lock():
    method()
    draw()
    issue()
    probes = plans()
    files = [
        BASE / "questions.json",
        BASE / "method.json",
        *(BASE / "planner" / f"group{i}" / "needs.tsv" for i in range(1, 5)),
        *(HERE / (s + ".py") for s in ("mapping_clients", "mapping_scores")),
    ]
    manifest = dict(inputs={str(f): digest(f) for f in files}, needs=fingerprint(probes))
    immutable(BASE / "lock.json", manifest)
    print("Locked search", fingerprint(manifest), flush=True)
    return probes


def serve(finder, t, spec):
    query = dict(query=t["question"], genre=t["genre"])
    needs = spec["needs"]
    groups = {}
    durations = {}
    for a in METHODS:
        start = perf_counter()
        item = dict(keys=[], identity=None, failed=False)
        if not query["query"]:
            item["failed"] = True
        else:
            try:
                if a == "A":
                    item["keys"] = reference(finder.lib, t)
                elif a in "BQ":
                    req = player_panel.Request(**query, limit=8, probes=needs if a == "Q" else [])
                    panel = player_panel.view(finder, req)
                    item.update(keys=panel.keys, identity=panel.identity)
                elif a in "FML":
                    probes = {"F": [], "M": needs, "L": spec["parts"]}[a]
                    request = evidence_map.Request(**query, mode="design", needs=probes)
                    slate = evidence_map.search(finder, request)
                    item.update(keys=slate.keys, identity=slate.panel.identity)
                else:
                    # Recover the original scope once. The derived text cannot set a new title.
                    parent = player_panel.view(finder, player_panel.Request(**query, limit=8))
                    lanes = []
                    for phrase in needs:
                        if a == "T":
                            order = anchored(
                                finder.lib,
                                Question(query=phrase, genre=t["genre"]),
                                parent.search,
                                parent.state,
                            )
                        else:
                            scope = parent.search.scope
                            eligible = finder.eligible(scope, parent.state)
                            context = finder.passage(scope, parent.state, phrase)
                            dense = finder.nearest(eligible, [phrase])[0]
                            lexical = finder.lib.statements.search([phrase], scope, parent.state)
                            order = weave(context, dense, lexical)
                        lanes.append(independent(finder.lib.pack, order))
                    item["keys"] = independent(finder.lib.pack, weave(*lanes))[:8]
            except ValueError as error:
                # Keep failures. Freeze their category so a technical issue cannot become a success.
                item.update(keys=[], identity=None, failed=True, reason=fingerprint(str(error)))
        durations[a] = round(1000 * (perf_counter() - start), 3)
        groups[a] = item
    return groups, durations


def collect():
    probes = lock()
    tasks = cases()
    with opened() as lib:
        finder = Finder(lib, statement_index.load(INDEX, lib.pack))
        rows, times = {}, {}
        for i, (q, t) in enumerate(sorted(tasks.items()), 1):
            rows[q], times[q] = serve(finder, t, probes.get(q, dict(needs=[], parts=[])))
            if i % 6 == 0:
                print("Local", i, flush=True)
    immutable(BASE / "source.json", rows)
    if not (BASE / "runtime.json").exists():
        immutable(BASE / "runtime.json", times)
    print("Errors", {a: sum(r[a]["failed"] for r in rows.values()) for a in METHODS}, flush=True)


async def validate():
    from funatlas.studio.snapshot import load

    probes = lock()
    pack = load().pack
    inputs = read(BASE / "source.json")
    tasks = cases()
    log = {}
    with TemporaryDirectory() as first, TemporaryDirectory() as second:
        async with connect(Path(first)) as client, panel_probe.connect(Path(second)) as other:
            status = await call(client, "dataset_status")
            require(
                status["edition"] == EDITION and status["player_records"] == 16570,
                "Adapter mismatch",
            )
            tools = (await client.list_tools()).tools
            require(
                all(
                    r.annotations.read_only_hint and not r.annotations.open_world_hint
                    for r in tools
                ),
                "Unexpected live tool",
            )
            for i, (q, t) in enumerate(sorted(tasks.items()), 1):
                log[q] = {}
                if not t["question"]:
                    require(all(x["failed"] for x in inputs[q].values()), "Unassigned result")
                    continue
                data = dict(query=t["question"], genre=t["genre"])
                need = probes[q]["needs"]
                for arm in BLIND:
                    service = other if arm == "Q" else client
                    name, data_in, prop = {
                        "A": (
                            "find_examples",
                            dict(filters=dict(**data, channel="players", limit=8)),
                            "results",
                        ),
                        "Q": (
                            "open_player_panel",
                            dict(request=dict(**data, probes=need, limit=8)),
                            "entries",
                        ),
                        "M": (
                            "map_player_evidence",
                            dict(request=dict(**data, needs=need, mode="design")),
                            "candidates",
                        ),
                    }[arm]
                    start = perf_counter()
                    resp = await service.call_tool(name, data_in)
                    log[q][arm] = round(1000 * (perf_counter() - start), 3)
                    stored = inputs[q][arm]
                    require(resp.is_error == stored["failed"], "Different failure " + q + arm)
                    if resp.is_error:
                        continue
                    result = resp.structured_content
                    ids = stored["keys"]
                    require(
                        fields(result[prop]) == visible(pack, ids) and len(ids) <= 8,
                        "Displayed records changed",
                    )
                    if arm == "A":
                        require([r["key"] for r in result[prop]] == ids, "Baseline changed")
                    else:
                        require(stored["identity"] == result["identity"], "Panel identity mismatch")
                    require(
                        fields(await checked(service, ids, t["genre"])) == fields(result[prop]),
                        "Source verification failed",
                    )
                if i % 12 == 0:
                    print("Verified", i, flush=True)
    immutable(
        BASE / "validated.json",
        dict(
            rows=fingerprint(inputs),
            verified=sum(map(len, log.values())),
            edition=EDITION,
            tools=sorted(t.name for t in tools),
        ),
    )
    if not (BASE / "stdio-ms.json").exists():
        immutable(BASE / "stdio-ms.json", log)


def secondary():
    method()
    evidence = read(ROOT / "published/evidence.json")
    control = evidence["tasks"]["control"]
    prior = requests()
    earlier = old_probes()
    with opened() as lib:
        finder = Finder(lib, statement_index.load(INDEX, lib.pack))
        rows = {}
        for q, t in control.items():
            req = evidence_map.Request(query=t["question"], genre=t["genre"])
            slate = evidence_map.search(finder, req)
            rows[q] = slate.keys
            check = player_panel.view(
                finder, player_panel.Request(**req.model_dump(include={"genre", "query"}), limit=8)
            )
            require(
                check.keys == evidence["ranking"]["control"][q]["B"][:8], "Earlier window mismatch"
            )
        immutable(BASE / "single.json", rows)
        print("Single", len(rows), flush=True)
        legacy = {}
        for q, t in prior.items():
            mode = "contrast" if t["kind"] == "compare" else "account"
            req = dict(query=t["question"], genre=t["genre"], limit=32, mode=mode)
            variants = {
                "F": dict(req, mode="account"),
                "M": dict(req, needs=earlier[q]["probes"] if mode == "contrast" else []),
            }
            legacy[q] = {}
            for name, query in variants.items():
                slate = evidence_map.search(finder, evidence_map.Request(**query))
                legacy[q][name] = slate.keys
        immutable(BASE / "natural.json", legacy)
        print("Natural", len(legacy), flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("stage", choices=["lock", "search", "check", "earlier"])
    stage = p.parse_args().stage
    if stage == "lock":
        lock()
    elif stage == "search":
        collect()
    elif stage == "earlier":
        secondary()
    else:
        asyncio.run(validate())
