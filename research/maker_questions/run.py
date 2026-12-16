"""Freeze a study, compare two installed MCP editions once and save public responses."""

import argparse
import asyncio
import json
import os
import secrets
from contextlib import AsyncExitStack
from hashlib import sha256
from pathlib import Path

from funatlas.encoder_assets import MODEL_REV
from funatlas.flash import MODEL
from funatlas.studio.billing import CEILING, FINGERPRINT, SCALE
from funatlas.studio.channel_search import EvidenceQuery
from funatlas.studio.design_model import METER, committed_today
from funatlas.studio.engine import Request
from funatlas.studio.indexing import edition_id
from scripts.studio.agent_example import call, stdio
from scripts.studio.field.audit import require, tsv
from scripts.studio.field.depth_answers import ARMS, LIMIT, attempt, charge, connect
from scripts.studio.field.depth_search import editions
from scripts.studio.field.replay import read
from scripts.studio.host import digest
from scripts.studio.reference_check import write

HERE = Path(__file__).resolve().parent
REVISION = "272e7cc2fab526059f40e4527e7752f48c3db913"
BRIEFS = "7147ccd4c74e27de623091969e7e6307604562488afafb0ba325221a7d12bd8d"
GROUPS = ("puzzle", "management", "idle", "arcade", "tabletop")
MODES = ("anchored", "semantic")


def questions():
    path = HERE / "briefs.tsv"
    require(sha256(path.read_bytes()).hexdigest() == BRIEFS, "Question file changed")
    items = list(tsv(path))
    require(len(items) == 20, "Missing questions")
    for i, r in enumerate(items):
        require(r["id"] == f"m{i + 1:02}" and r["genre"] == GROUPS[i // 4], "Wrong group")
        Request(question=r["question"], genre=r["genre"], channel="players")
        EvidenceQuery(query=r["question"], genre=r["genre"], channel="players")
    return items


def pairs(items):
    for i, item in enumerate(items):
        normal = (i % 4 in (0, 3)) != bool(i // 4 % 2)
        for arm in ARMS if normal else ARMS[::-1]:
            yield dict(
                id=item["id"],
                arm=arm,
                request=dict(
                    question=item["question"],
                    genre=item["genre"],
                    channel="players",
                    new_project=True,
                ),
            )


def searches(items):
    for item in items:
        for mode in MODES:
            yield dict(
                id=item["id"],
                filters=dict(
                    query=item["question"],
                    genre=item["genre"],
                    channel="players",
                    match=mode,
                    limit=3,
                ),
            )


def registration(packs, seed):
    require(len(bytes.fromhex(seed)) == 32, "Invalid mask")
    items = questions()
    files = ("briefs.tsv", "protocol.md", "run.py", "score.py")
    return dict(
        version=REVISION,
        files={name: sha256((HERE / name).read_bytes()).hexdigest() for name in files},
        datasets=[p.revision for p in packs],
        editions=[edition_id(p, MODEL_REV) for p in packs],
        encoder=MODEL_REV,
        model=MODEL,
        fingerprint=FINGERPRINT,
        request_order=digest(list(pairs(items))),
        search_order=digest(list(searches(items))),
        mask=digest(seed),
    )


async def local(client, spec):
    reply = await call(client, "find_examples", filters=spec["filters"])
    keys = [r["key"] for r in reply["results"]]
    proof = await call(client, "inspect_evidence", **reply["inspect_evidence"]) if keys else None
    return dict(**spec, edition=reply["edition"], keys=keys, proof=digest(proof))


async def collect(path, lock, seed, schema, update):
    require(
        not {"FUNATLAS_UPDATE", "FUNATLAS_SCHEMA", "FUNATLAS_DAILY_CNY"}.intersection(os.environ),
        "Start with the standard base client and daily budget",
    )
    base = stdio(live=True)
    require(schema and schema != base.env["FUNATLAS_SCHEMA"], "Provide a separate child schema")
    require(update and update.is_file() and update.stem == lock["datasets"][1], "Wrong archive")
    require(committed_today(METER) + SCALE // 2 <= CEILING, "Insufficient daily headroom")

    def child(live):
        settings = stdio(live=live)
        settings.env.update(FUNATLAS_SCHEMA=schema, FUNATLAS_UPDATE=str(update.resolve()))
        return settings

    items = questions()
    target = path / "turns.jsonl"
    require(not target.exists(), "This run has already started")
    async with AsyncExitStack() as stack:
        readers = {}
        sessions = {}
        for arm, settings in zip(ARMS, (base, child(True)), strict=True):
            readers[arm], sessions[arm] = await connect(stack, settings)
        require(sessions["base"] == sessions["update"], "Session drift")
        search, _ = await connect(stack, child(False))
        for idx, client in enumerate([*readers.values(), search]):
            info = await call(client, "browse_games", filters={"limit": 1})
            require(info["edition"] == lock["editions"][min(idx, 1)], "Wrong installed index")
        with target.open("x") as out:

            def emit(row):
                print(json.dumps(row, separators=(",", ":")), file=out, flush=True)

            emit(dict(seed=seed, registration=digest(lock), sessions=sessions))
            for spec in searches(items):
                emit(await local(search, spec))
            spent = 0
            stopped = False
            for spec in pairs(items):
                if stopped or spent >= LIMIT:
                    row = dict(spec, failure="stopped")
                else:
                    row = await attempt(readers[spec["arm"]], spec)
                emit(row)
                if "response" in row:
                    expected = lock["editions"][ARMS.index(spec["arm"])]
                    require(row["response"]["edition"] == expected, "Index changed")
                spent += charge(row)
                stopped = row.get("failure") not in (None, "invalid")
                print(
                    spec["id"], spec["arm"], row.get("failure", "saved"), spent / SCALE, flush=True
                )


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    action = cli.add_mutually_exclusive_group(required=True)
    action.add_argument("--seal", type=Path, help="Lock inputs in a new directory")
    action.add_argument("--live", type=Path, help="Spend once in a sealed directory")
    cli.add_argument("--schema", help="Child schema separate from the original")
    cli.add_argument("--update", type=Path, help="Approved two-step update archive")
    args = cli.parse_args()
    packs = editions()
    if args.seal:
        seed = secrets.token_hex(32)
        lock = registration(packs, seed)
        args.seal.mkdir(mode=0o700, exist_ok=False, parents=True)
        (args.seal / "seed").write_text(seed)
        write(args.seal / "seal.json", lock)
        print(digest(lock))
        return
    seed = (args.live / "seed").read_text()
    lock = read(args.live / "seal.json")
    require(registration(packs, seed) == lock, "Registration changed")
    asyncio.run(collect(args.live, lock, seed, args.schema, args.update))


if __name__ == "__main__":
    main()
