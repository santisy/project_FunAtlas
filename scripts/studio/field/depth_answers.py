"""Seal and collect a single paired consultation pass over previously authored questions."""

import argparse
import asyncio
import json
import os
import secrets
from contextlib import AsyncExitStack
from hashlib import sha256
from pathlib import Path

from mcp import Client

from funatlas.encoder_assets import MODEL_REV
from funatlas.flash import MODEL
from funatlas.studio.billing import CEILING, FINGERPRINT, SCALE, peak_units
from funatlas.studio.design_model import METER, committed_today
from funatlas.studio.indexing import edition_id
from funatlas.studio.notices import MESSAGES

from ..agent_example import call, stdio
from ..host import digest
from ..isolation import ROOT
from ..reference_check import write
from .audit import require
from .depth_questions import questions
from .depth_search import editions
from .replay import read

DEST = ROOT / "eval/v04/depth-answers"
ARMS = ("base", "update")
LIMIT = 45 * SCALE // 100
FAILURES = {"invalid", "budget", "provider", "transport", "inspection", "stopped"}
LOCKED = (
    "docs/v04/depth-answers-plan.md",
    "eval/v04/depth-round/questions.tsv",
    "scripts/studio/field/depth_questions.py",
    "scripts/studio/field/depth_answers.py",
    "scripts/studio/field/depth_answers_score.py",
)


def requests(items):
    for i, item in enumerate(items):
        for arm in ARMS if i % 2 == 0 else ARMS[::-1]:
            yield dict(
                id=item["id"],
                arm=arm,
                request=dict(question=item["question"], channel="review", new_project=True),
            )


def seal(pair, items, seed):
    require(len(bytes.fromhex(seed)) == 32, "Invalid seed")
    require(
        len(items) == 25
        and all(i["key"] in pair[1].notes and i["key"] not in pair[0].notes for i in items),
        "Unexpected supplemental questions",
    )
    return dict(
        files={f: sha256((ROOT / f).read_bytes()).hexdigest() for f in LOCKED},
        datasets=[p.revision for p in pair],
        editions=[edition_id(p, MODEL_REV) for p in pair],
        model=MODEL,
        fingerprint=FINGERPRINT,
        encoder=MODEL_REV,
        inputs=digest(list(requests(items))),
        targets=digest(items),
        mask=digest(seed),
    )


def check_session(info):
    require(
        set(info) == {"server", "version", "transport", "tools"}
        and info["server"] == "FunAtlas"
        and info["version"] == "0.4.0"
        and info["transport"] == "stdio"
        and {"consult_design", "inspect_evidence"} <= set(info["tools"])
        and not {"submit_feedback", "feedback_status", "playtest_report"}.intersection(
            info["tools"]
        ),
        "Unexpected service or private tools",
    )


async def connect(stack, params):
    client = await stack.enter_async_context(Client(params, read_timeout_seconds=180))
    info = dict(
        server=client.server_info.name,
        version=client.server_info.version,
        transport="stdio",
        tools=sorted(t.name for t in (await client.list_tools()).tools),
    )
    check_session(info)
    return client, info


async def attempt(client, spec):
    row = dict(spec)
    try:
        body = await call(client, "consult_design", **spec["request"])
        row["response"] = body
        keys = [ref["key"] for ref in body["references"]]
        if keys:
            proof = await call(client, "inspect_evidence", edition=body["edition"], keys=keys)
            row["inspection"] = digest(proof)
    except RuntimeError as exc:
        if "response" in row:
            row["failure"] = "inspection"
        elif MESSAGES["Flash returned an invalid answer. No turn was saved."] in str(exc):
            row["failure"] = "invalid"
        elif MESSAGES["Daily Flash budget reached. No new request was sent."] in str(exc):
            row["failure"] = "budget"
        else:
            row["failure"] = "provider"
    except Exception:
        # Never serialize exception text, environment, provider bodies or credentials.
        row["failure"] = "transport"
    return row


def charge(row):
    return sum(
        peak_units(r["prompt_tokens"], r["cache_hits"], r["completion_tokens"])
        for r in row.get("response", {}).get("receipts", [])
    )


async def collect(path, items, seed, registration, schema, update):
    require(
        all(
            k not in os.environ
            for k in ("FUNATLAS_DAILY_CNY", "FUNATLAS_UPDATE", "FUNATLAS_SCHEMA")
        ),
        "Use the default base client and daily limit",
    )
    settings = [stdio(live=True), stdio(live=True)]
    require(
        schema
        and schema != settings[0].env["FUNATLAS_SCHEMA"]
        and update
        and update.is_file()
        and update.stem == registration["datasets"][1],
        "Specify the separate installed child schema and matching approved revision",
    )
    settings[1].env.update(FUNATLAS_SCHEMA=schema, FUNATLAS_UPDATE=str(update.absolute()))
    require(committed_today(METER) + SCALE // 2 <= CEILING, "Insufficient default daily headroom")
    async with AsyncExitStack() as stack:
        clients, sessions = {}, {}
        for arm, params in zip(ARMS, settings, strict=True):
            clients[arm], sessions[arm] = await connect(stack, params)
        require(sessions["base"] == sessions["update"], "Different public tools")
        total = 0
        stop = False
        with path.open("x") as log:
            header = dict(seed=seed, registration=digest(registration), sessions=sessions)
            print(json.dumps(header), file=log, flush=True)
            for spec in requests(items):
                arm = spec["arm"]
                if stop or total >= LIMIT:
                    row = dict(spec, failure="stopped")
                else:
                    row = await attempt(clients[arm], spec)
                print(json.dumps(row, separators=(",", ":")), file=log, flush=True)
                total += charge(row)
                stop = row.get("failure") not in (None, "invalid")
                if "response" in row:
                    expected = registration["editions"][ARMS.index(arm)]
                    require(row["response"]["edition"] == expected, "Unexpected active index")
                print(spec["id"], arm, row.get("failure", "recorded"), total / SCALE, flush=True)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--seal", type=Path, help="Create a fresh private run directory")
    mode.add_argument("--live", type=Path, help="Collect once in a sealed run directory")
    cli.add_argument("--schema", help="Separate schema holding the installed combined edition")
    cli.add_argument("--update", type=Path, help="Operator-approved second update")
    args = cli.parse_args()
    pair, items = editions(), questions()
    if args.seal:
        args.seal.mkdir(mode=0o700, exist_ok=False)
        seed = secrets.token_hex(32)
        (args.seal / "seed").write_text(seed)
        write(args.seal / "seal.json", seal(pair, items, seed))
        return
    seed = (args.live / "seed").read_text()
    lock = read(args.live / "seal.json")
    require(seal(pair, items, seed) == lock, "Changed registration")
    asyncio.run(collect(args.live / "turns.jsonl", items, seed, lock, args.schema, args.update))


if __name__ == "__main__":
    main()
