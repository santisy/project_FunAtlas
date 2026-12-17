"""Separated known-record assay. Use --live on the run stage only, after locking and offline validation."""

import argparse
import asyncio
from collections import Counter
from time import perf_counter

import numpy as np
from mcp import Client

from funatlas.studio import statement_index
from funatlas.studio.evidence_gateway import server
from funatlas.studio.evidence_search import Finder, constraints
from funatlas.studio.names import normalize
from funatlas.studio.revision_types import snapshot
from funatlas.studio.snapshot import load
from funatlas.studio.window_selection import anchored, compose
from research.maker_workflows.engine.agent_cases import call

from . import judging
from .answers import make_question
from .cohort import HERE, ROOT, fingerprint, immutable, read, require
from .meter import CAP, obtain
from .pilot import opened, reference
from .plans import plans
from .purpose import infer
from .recorded import Recorder
from .routes import generate
from .seal import digest, verify
from .select_dev import prepare, resolve
from .targets import BASE, GROUPS, draw, trial


def signature():
    return dict(
        parent=fingerprint(verify()),
        draw=digest(BASE / "draw.json"),
        files={name: digest(HERE / f"{name}.py") for name in ("target_run", "targets")},
        labels=fingerprint(trial(True)),
        prompts=fingerprint(trial()),
        names=digest(HERE.parents[2] / "src/funatlas/studio/names.py"),
        authors={w: digest(BASE / w / "questions.tsv") for w in GROUPS},
    )


def check(*, lock=False):
    captured = signature()
    if lock:
        pack = load().pack
        keys = draw(pack)
        titles = {q: pack.catalog[pack.apps[k]].title for q, k in keys.items()}
        issues = {}
        for q, r in trial().items():
            # Keep scope mistakes as failures. Do not revise questions after lock.
            title = normalize(titles[q])
            if title:
                require(
                    f" {title} " not in f" {normalize(r['question'])} ",
                    q + " includes the target title",
                )
            try:
                apps = constraints(pack, make_question(r)).apps
                if apps:
                    issues[q] = {"detected": apps}
            except ValueError:
                issues[q] = {"conflict": True}
        immutable(BASE / "scope.json", issues)
        print("Scope exceptions", issues)
        immutable(BASE / "lock.json", captured)
    require(captured == read(BASE / "lock.json"), "Target comparison changed")
    print("Seal", fingerprint(captured), flush=True)


def retrieve(lib, tasks, probes, *, live):
    finder = Finder(lib, statement_index.load(ROOT / "notes.f32", lib.pack))
    state = snapshot(lib)
    timing = {}
    table = {}
    arms = {k: {} for k in ("A", "S", "L")}
    for q, t in tasks.items():
        start = perf_counter()
        a = reference(lib, t)
        s = reference(lib, t, "semantic")
        t1 = perf_counter()
        work = prepare(finder, {q: t}, probes)[q]
        r = work["result"]
        old = anchored(lib, work["question"], r, state)
        require(a == old and s == r.lanes["context"][:8], "Reference drift")
        t2 = perf_counter()
        timing[q] = [round((t1 - start) * 1000, 3), round((t2 - t1) * 1000, 3)]
        arms["A"][q] = a
        arms["S"][q] = s
        table[q] = work
    replies = obtain("pick", {q: r["body"] for q, r in table.items()}, live=live, ceiling=CAP)
    traces = {}
    for q, r in table.items():
        start = perf_counter()
        got = resolve(finder, r, replies[q])
        arms["L"][q] = compose(lib.pack, r["result"], got["selected"], got["added"], arms["A"][q])
        timing[q].append(round(1000 * (perf_counter() - start), 3))
        traces[q] = {k: v for k, v in got.items() if k != "final"}
    print("Selections", Counter(t["status"] for t in traces.values()))
    return arms, traces, timing


def run(live):
    tasks = trial()
    mode = infer(tasks, live=live, ceiling=CAP)
    probes = plans(tasks, live=live, ceiling=CAP)
    immutable(BASE / "inference.json", mode)
    immutable(BASE / "plans.json", {q: p.model_dump() if p else None for q, p in probes.items()})
    with opened() as lib:
        invalid = {q for q, v in read(BASE / "scope.json").items() if v.get("conflict")}
        arms, traces, timing = retrieve(
            lib, {q: t for q, t in tasks.items() if q not in invalid}, probes, live=live
        )
        for q in invalid:
            for series in arms.values():
                series[q] = []
            traces[q] = dict(status="invalid_scope", offered=[], selected=[], added=[], gap=None)
        immutable(BASE / "windows.json", arms)
        immutable(BASE / "selector.json", traces)
        if not (BASE / "ms.json").exists():
            immutable(BASE / "ms.json", timing)
        output = generate(lib.pack, tasks, arms, mode, live, CAP, challenge=True)
        immutable(BASE / "answers.json", output)


async def replay():
    tasks = trial()
    expected = read(BASE / "windows.json")
    answers = read(BASE / "answers.json")
    elapsed = []
    traces = {}
    with opened() as lib:
        relay = Recorder()
        async with Client(server(lib, ROOT / "notes.f32", relay)) as client:
            for q, t in tasks.items():
                request = dict(query=t["question"], genre=t["genre"])
                if not expected["L"][q]:
                    before = len(relay.items)
                    reply = await client.call_tool(
                        "consult_player_evidence", dict(question=dict(request, strategy="locate"))
                    )
                    require(reply.is_error and len(relay.items) == before, "Wrong scope handling")
                    continue
                t0 = perf_counter()
                old = len(relay.items)
                page = await call(
                    client, "consult_player_evidence", question=dict(request, strategy="locate")
                )
                local = (perf_counter() - t0) * 1000
                got = page["observations"]
                keys = [row["key"] for row in got]
                require(keys == expected["L"][q], "Wrong locate order")
                r = answers["L"][q]
                draft = r["draft"]
                wanted = (
                    dict(
                        citations=r["keys"],
                        **{k: draft[k] for k in ("mode", "missing", "hypothesis", "test")},
                    )
                    if draft
                    else None
                )
                require(wanted == page["discussion"], "Changed locate answer")
                checked = await call(client, "inspect_evidence", **page["inspect_evidence"])
                require(
                    [(v["key"], v["digest"], v["statement"]) for v in checked["records"]]
                    == [(v["key"], v["document"], v["statement"]) for v in got],
                    "Inspection mismatch",
                )
                receipts = page["receipts"]
                require(
                    relay.items[old:]
                    == [("brief-" + row["stage"], row["input_sha256"]) for row in receipts]
                    and len(receipts) <= 5,
                    "Wrong receipt chain",
                )
                billed = sum(row["ms"] for row in receipts)
                elapsed.append([local, billed, local + billed])
                traces[q] = dict(
                    identity=page["identity"],
                    issues=page["limitations"],
                    stages=[v["stage"] for v in receipts],
                    provider_ms=round(billed, 3),
                    notes=len(keys),
                )
                for a, mode in (("A", "anchored"), ("S", "semantic")):
                    data = await call(
                        client,
                        "find_examples",
                        filters=dict(**request, limit=8, channel="players", match=mode),
                    )
                    require(
                        [v["key"] for v in data["results"]] == expected[a][q], "Wrong reference arm"
                    )
    immutable(BASE / "mcp.json", traces)
    if not (BASE / "mcp-ms.json").exists():
        immutable(BASE / "mcp-ms.json", elapsed)
    print("Replayed", len(traces), np.quantile(elapsed, [0.5, 0.95], axis=0).tolist())


def combined(scores, targets):
    windows = read(BASE / "windows.json")
    answers = read(BASE / "answers.json")
    fields = ("input", "citation", "complete", "useful", "flag")
    full = {
        m: {
            q: dict(**scores[m][q], input=k in windows[m][q], citation=k in answers[m][q]["keys"])
            for q, k in targets.items()
        }
        for m in scores
    }

    def subset(rows):
        return {a: {f: sum(arm[q][f] for q in rows) for f in fields} for a, arm in full.items()}

    trial_data = trial()
    result = dict(
        overall=subset(targets),
        paired={
            m + "L": {f: judging.pairs(full[m], full["L"], targets, f) for f in fields}
            for m in ("A", "S")
        },
        by_genre={
            g: subset([q for q, t in trial_data.items() if t["genre"] == g])
            for g in sorted({v["genre"] for v in trial_data.values()})
        },
        by_author={w: subset([q for q in targets if q[0] == w[0]]) for w in GROUPS},
    )
    immutable(BASE / "outcomes.json", full)
    immutable(BASE / "summary.json", result)
    print(result["overall"])
    print(result["paired"]["AL"]["citation"])


def grade(collect=False):
    out = BASE / "review"
    visible = judging.outputs(load().pack, read(BASE / "answers.json"))
    require(
        len(read(BASE / "mcp.json"))
        + sum(t.get("conflict", False) for t in read(BASE / "scope.json").values())
        == 96,
        "Missing verification",
    )
    if collect:
        scores = judging.align(out, trial(True), visible, 3)
        combined(scores, read(BASE / "draw.json")["keys"])
    else:
        judging.issue(out, trial(True), visible, 3)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("stage", choices=("seal", "run", "replay", "read", "score"))
    ap.add_argument("--live", action="store_true")
    args = ap.parse_args()
    if args.live and args.stage != "run":
        ap.error("Use --live only on the run stage")
    check(lock=args.stage == "seal")
    if args.stage == "run":
        run(args.live)
    if args.stage == "replay":
        asyncio.run(replay())
    if args.stage in ("read", "score"):
        grade(args.stage == "score")
