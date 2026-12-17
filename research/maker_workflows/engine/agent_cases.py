"""Read-only MCP comparison from a private home, with one relay format for both arms."""

import argparse
import asyncio
import csv
import sys
import tempfile
from pathlib import Path
from time import perf_counter

from mcp import Client, StdioServerParameters

from research.evidence_loop.meter import exclusive

from . import confirm_hosted as first
from . import confirmation
from .bench import HERE, ROOT, read
from .panels import fingerprint
from .prompt_seal import digest
from .replication import save

OUT = ROOT / "agent"
LOCK = HERE / "agent-lock.json"
ARMS = {"anchored": "find_examples", "hybrid": "research_player_experience"}
PLAN = "b7123c5b101bc2c5e1b6ce1c9aea77397a7a628f7a83a7b1f548cf1f9afbb675"


def cases():
    data = {}
    for region, expected in first.AUTHORS.items():
        path = first.author_file(region)
        if digest(path.read_bytes()) != expected:
            raise ValueError("First case inputs changed")
        with path.open(encoding="utf8") as f:
            for i, row in enumerate(csv.DictReader(f, delimiter="\t"), 1):
                if row["kind"] != "design":
                    data[f"{region[0]}{i:02}"] = dict(row, study="confirm", stratum="free")
    for lab in ("replicate", "bridge"):
        for q, row in read(ROOT / lab / "tasks.json").items():
            if lab == "bridge" or row["kind"] == "source":
                data[q] = dict(
                    row,
                    study=lab,
                    stratum={"source": "free", "target": "target", "change": "edit"}[row["kind"]],
                )
    if len(data) != 66 or len({v["question"] for v in data.values()}) != 66:
        raise ValueError("Unexpected inputs")
    return data


def signature():
    confirmation.verify()
    if digest((HERE / "agent-plan.md").read_bytes()) != PLAN:
        raise ValueError("Plan changed")
    return dict(
        plan=PLAN,
        edition=first.EDITION,
        questions=fingerprint(cases()),
        drivers={
            m: digest((HERE / (m + ".py")).read_bytes())
            for m in ["agent_cases", "panels", "agent_panel"]
        },
        code={
            k: digest((first.BASE / (k + ".py")).read_bytes())
            for k in (
                "player_research",
                "mcp",
                "channel_search",
                "retrieval",
                "examples",
                "lookup",
                "release",
                "statement_search",
                "discovery",
            )
        },
    )


def verify():
    if signature() != read(LOCK):
        raise ValueError("Changed search or study harness")


def stdio(home):
    params = StdioServerParameters(
        command=sys.executable,
        args=["-I", "-B", "-m", "funatlas.studio.gateway"],
        cwd=home,
        env={
            "HOME": str(home),
            "FUNATLAS_EDITION": "v05",
            "FUNATLAS_SCHEMA": "funatlas",
            "FUNATLAS_DB": "postgresql:///funatlas",
            "FUNATLAS_CACHE": str(Path(".cache").resolve()),
            "HF_HUB_OFFLINE": "1",
            "TRANSFORMERS_OFFLINE": "1",
            "DEEPSEEK_API_KEY": "",
            "OPENBLAS_NUM_THREADS": "1",
        },
    )
    return Client(params, read_timeout_seconds=120)


async def call(client, name, **params):
    result = await client.call_tool(name, params)
    if result.is_error or not isinstance(result.structured_content, dict):
        raise ValueError("Invalid tool reply for " + name)
    return result.structured_content


async def collect(client, inputs):
    status = await call(client, "dataset_status")
    if status["edition"] != first.EDITION or status["retrieval"] != "vectors_and_text":
        raise ValueError("Need the exact vector snapshot")
    tools = {v.name: v for v in (await client.list_tools()).tools}
    for name in (*ARMS.values(), "inspect_evidence"):
        a = tools[name].annotations
        if not a or not a.read_only_hint or a.open_world_hint:
            raise ValueError("Local tools only")
    output = {}
    timings = {}
    for i, (q, item) in enumerate(inputs.items()):
        params = dict(query=item["question"], channel="players", genre=item["genre"], limit=8)
        arms = {}
        timings[q] = {}
        for k in list(ARMS)[:: 1 if i % 2 == 0 else -1]:
            start = perf_counter()
            reply = await call(client, ARMS[k], filters=params)
            search_ms = (perf_counter() - start) * 1000
            keys = [row["key"] for row in reply["results"]]
            if len(keys) != len(set(keys)) or len(keys) > 8 or reply["edition"] != first.EDITION:
                raise ValueError("Incorrect search reply")
            inspect = reply["inspect_evidence"]
            if (not keys and inspect is not None) or (
                keys and inspect != dict(edition=first.EDITION, keys=keys)
            ):
                raise ValueError("Mismatched inspection")
            info = await call(client, "inspect_evidence", **inspect) if keys else {}
            rows = info.get("records", [])
            if [r["key"] for r in rows] != keys:
                raise ValueError("Missed inspection")
            cards = []
            for position, r in enumerate(rows):
                if (
                    r["source"] not in {"review", "discussion"}
                    or r["genre"] != item["genre"]
                    or r["statement"] != reply["results"][position]["statement"]
                ):
                    raise ValueError("Changed statement or filters")
                card = {f: r[f] for f in ("game", "statement", "limit", "source")}
                card["early_access"] = r.get("early_access")
                cards.append(card)
            arms[k] = dict(
                keys=keys,
                cards=cards,
                edition=first.EDITION,
                ranks=[r.get("rank") for r in reply["results"]],
                pool=reply.get("pool_size"),
                digest=fingerprint(reply),
            )
            timings[q][k] = dict(search_ms=search_ms, total_ms=(perf_counter() - start) * 1000)
        output[q] = arms
        print(q, len(arms["anchored"]["keys"]), len(arms["hybrid"]["keys"]), flush=True)
    return output, timings


async def run():
    with tempfile.TemporaryDirectory(prefix="funatlas-relay-") as directory:
        async with stdio(Path(directory)) as client:
            output, latency = await collect(client, cases())
            OUT.mkdir(exist_ok=True, parents=True)
            save(OUT / "results.json", output)
            if not (OUT / "latency.json").exists():
                exclusive(OUT / "latency.json", latency)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["lock", "verify", "run"])
    args = parser.parse_args()
    if args.command == "lock":
        exclusive(LOCK, signature())
    else:
        verify()
        if args.command == "run":
            asyncio.run(run())
