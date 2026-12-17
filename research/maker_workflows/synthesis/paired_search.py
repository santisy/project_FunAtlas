"""Keyless public panels and a distinct internal, read-only bilingual search. Keep their data separate."""

import asyncio
from dataclasses import asdict
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

from funatlas.studio.snapshot import load
from research.maker_workflows.engine.agent_cases import call
from research.maker_workflows.engine.confirm_hosted import EDITION

from .archive import INDEX, ix
from .archive_context import show
from .cohort import ROOT, immutable, read, require
from .contrast_search import certify, context, eligible, merge, nearby, queries, stream
from .desk_probe import connect
from .paired_plan import BASE, plans, requests, seal
from .transfer_mcp import fields
from .transport import inspection


def unique(hits):
    return {h.key: h for h in hits}


def variant(original, english, chinese=()):
    return merge([[*original[:8], *chinese[:10], *english, *original[8:]]], 32)


def search_records(t, plan):
    start = perf_counter()
    original = merge(
        [[h for h in ix.search(INDEX, t["genre"], [t["question"]], limit=160) if eligible(h)]], 32
    )
    t0 = perf_counter()
    routes = {}
    with ix._open(INDEX, t["genre"]) as db:
        for language in ("english", "schinese"):
            probes = queries(plan[language], language)
            routes[language] = merge([stream(db, language, x) for x in probes.values()], 32)
        h = variant(original, routes["english"], routes["schinese"])
        en = variant(original, routes["english"])
        t1 = perf_counter()
        chosen = unique(original + h)
        around = nearby(db, list(chosen.values())) if chosen else {}
    t2 = perf_counter()
    records = dict(
        original=[x.key for x in original],
        revised=[x.key for x in h],
        en=[x.key for x in en],
        chosen={k: asdict(row) for k, row in chosen.items()},
        parts={k: list(map(asdict, rows)) for k, rows in around.items()},
    )
    return records, [round(v * 1000, 2) for v in (t0 - start, t1 - t0, t2 - t1)]


def private_panels():
    trial = requests()
    hits = read(BASE / "search.json")
    checked = []
    results = {}
    pack = load().pack
    require(set(hits) == set(trial), "Incomplete archive")
    for q, row in hits.items():
        result = {}
        require(
            set(row["chosen"]) == set(row["parts"]) == set(row["original"] + row["revised"]),
            "Missing center",
        )
        for code, name in (("R", "original"), ("H", "revised")):
            keys = row[name]
            documents = set()
            entries = []
            for k in keys:
                h = ix.Hit(**row["chosen"][k])
                require(
                    k == h.key
                    and h.sha256 not in documents
                    and pack.genres[h.app] == trial[q]["genre"],
                    "Scope, identity or duplication",
                )
                documents.add(h.sha256)
                parts = [ix.Hit(**part) for part in row["parts"][k]]
                require(context(h, parts) == parts, "Invalid context")
                checked.extend((trial[q]["genre"], v) for v in parts)
                entries.append(dict(game=pack.catalog[h.app].title, statement=show(parts)))
            require(len(entries) <= 32, "Excess reports")
            result[code] = dict(keys=keys, records=entries)
        results[q] = result
    certify(checked)
    immutable(BASE / "source-private.json", results)
    print("Verified archive parts", len(checked), len({p.key for _, p in checked}), flush=True)
    return results


def capture():
    seal()
    lex = plans()
    data, times = {}, {}
    for q, t in requests().items():
        data[q], times[q] = search_records(t, lex[q])
        print(q, len(data[q]["original"]), len(data[q]["revised"]), times[q], flush=True)
    immutable(BASE / "search.json", data)
    if not (BASE / "search-ms.json").exists():
        immutable(BASE / "search-ms.json", times)
    private_panels()


async def public_panels():
    seal()
    lex = plans()
    records = {}
    ms = {}
    with TemporaryDirectory() as home:
        async with connect(Path(home), ROOT / "notes.f32") as client:
            status = await call(client, "dataset_status")
            require(
                status["edition"] == EDITION and status["retrieval"] == "vectors_and_text",
                "Edition",
            )
            for q, t in requests().items():
                records[q] = {}
                ms[q] = {}
                for label in "PQ" if len(records) % 2 else "QP":
                    req = dict(query=t["question"], genre=t["genre"])
                    if label == "Q":
                        req["probes"] = lex[q]["probes"]
                    started = perf_counter()
                    reply = await client.call_tool("open_player_panel", {"request": req})
                    ms[q][label] = round(1000 * (perf_counter() - started), 3)
                    if reply.is_error:
                        records[q][label] = dict(
                            request=req, identity=None, records=[], failed=True
                        )
                        continue
                    data = reply.structured_content
                    entries = data["entries"]
                    require(
                        data["edition"] == EDITION
                        and len(entries) <= 32
                        and [r["row"] for r in entries] == list(range(1, len(entries) + 1)),
                        "Row order",
                    )
                    records[q][label] = dict(
                        request=req,
                        identity=data["identity"],
                        records=fields(entries),
                        failed=False,
                    )
    immutable(BASE / "source-public.json", records)
    if not (BASE / "open-ms.json").exists():
        immutable(BASE / "open-ms.json", ms)
    for arm in "PQ":
        print(
            "Public",
            arm,
            sum(len(v[arm]["records"]) for v in records.values()),
            "failed",
            sum(v[arm]["failed"] for v in records.values()),
            flush=True,
        )
    return records


async def check_cites(selected):
    data = read(BASE / "source-public.json")
    trials = requests()
    checks = {a: {} for a in "PQ"}
    with TemporaryDirectory() as home:
        async with connect(Path(home), ROOT / "notes.f32") as client:
            for code in "PQ":
                for q, t in trials.items():
                    indices = selected[code][q]
                    r = data[q][code]
                    if r["failed"]:
                        require(not indices, "Citations on failure")
                        checks[code][q] = []
                        continue
                    mode = "account" if t["kind"] == "personal" else "contrast"
                    selection = dict(identity=r["identity"], mode=mode, rows=indices)
                    page = await call(
                        client, "cite_player_reports", request=r["request"], choice=selection
                    )
                    verified = await inspection(client, page, t)
                    require(
                        fields(page["observations"]) == [r["records"][i - 1] for i in indices],
                        "Changed citation",
                    )
                    checks[code][q] = verified
    immutable(BASE / "verified.json", checks)
    print(
        "Verified public citations", sum(len(keys) for v in checks.values() for keys in v.values())
    )


if __name__ == "__main__":
    asyncio.run(public_panels())
    capture()
