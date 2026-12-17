"""Compare exactly what reaches an isolated client, without exposing any outcome or answer."""

import argparse
import asyncio
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

from mcp import Client, StdioServerParameters

from research.maker_workflows.architecture.common import (
    INDEX,
    check,
    digest,
    fingerprint,
    read,
    save,
)
from research.maker_workflows.architecture.resources import quantities
from research.maker_workflows.interaction import list_check as client
from research.maker_workflows.scope_routing import compare

HERE = Path("research/maker_workflows/query_runtime")
BASE = Path(".cache/work/query_runtime")
INPUTS = client.RUN / "input.json"
PROOF = client.AREA / "transport/repeat/hybrid/checks.json"
METHODS = ("context", "statements", "reference")


def binding():
    paths = [
        INPUTS,
        PROOF,
        HERE / "protocol.md",
        HERE / "measure.py",
        HERE / "serve.py",
        Path(client.__file__),
    ]
    src = Path("src/funatlas/studio")
    paths.extend(
        src / (k + ".py")
        for k in ["compact_search", "reading_list", "investigation_mcp", "project_mcp"]
    )
    return dict(
        backend=compare.verify(),
        parent=client.verify(),
        files={str(p): fingerprint(p) for p in paths},
    )


def verify():
    stored = read(BASE / "binding.json")
    check(stored == binding(), "Changed inputs")
    return digest(stored)


def session(temp, method):
    return Client(
        StdioServerParameters(
            command=sys.executable,
            args=["-BI", str((HERE / "serve.py").resolve()), method, str(INDEX.resolve())],
            cwd=temp,
            env={
                "HOME": temp,
                "OPENBLAS_NUM_THREADS": "1",
                "FUNATLAS_EDITION": "v05",
                "FUNATLAS_DB": "postgresql:///funatlas",
                "FUNATLAS_SCHEMA": "funatlas",
                "FUNATLAS_CACHE": str(Path(".cache").resolve()),
                "HF_HUB_OFFLINE": "1",
                "TRANSFORMERS_OFFLINE": "1",
                "DEEPSEEK_API_KEY": "",
            },
        ),
        read_timeout_seconds=120,
    )


async def run(rep, method, *, pilot=False):
    seed = verify() if not pilot else "preview"
    facts = read(INPUTS)
    previous = read(PROOF)
    check(len(facts) == 444 and set(facts) == set(previous), "Changed coverage")
    order = sorted(facts, key=lambda k: digest([seed, k]), reverse=bool(rep))
    if pilot:
        order = order[:4]
    checks = {}
    times = {}
    with TemporaryDirectory(prefix="funatlas-runtime-") as temp:
        start = perf_counter()
        async with session(temp, method) as process:
            tools = {t.name: t.annotations for t in (await process.list_tools()).tools}
            cold = round((perf_counter() - start) * 1000, 3)
            check(
                "investigate_player_reports" not in tools
                and all(
                    tools[k].read_only_hint and not tools[k].open_world_hint for k in client.TOOLS
                ),
                "Unexpected tools",
            )
            for i, q in enumerate(order, 1):
                times[q], checks[q] = {}, {}
                for n in (96, 24) if rep else (24, 96):
                    panel, r, elapsed = await client.row(process, facts[q], "hybrid", n)
                    identity = dict(
                        identity=panel["identity"],
                        documents=digest(sorted(panel["reports"].values())),
                        provenance=digest(r),
                    )
                    prior = previous[q][str(n)]
                    checks[q][str(n)] = {k: prior[k] == v for k, v in identity.items()}
                    times[q][str(n)] = elapsed
                if i % 80 == 0:
                    print("Checked", rep, method, i, flush=True)
        check(not any(Path(temp).glob("*.sqlite*")), "Unexpected storage")
    ok = all(all(x.values()) for row in checks.values() for x in row.values())
    stats = {
        n: {
            t: quantities([p[n][j] for p in times.values()])
            for j, t in enumerate(("browse", "select", "inspect", "total"))
        }
        for n in ("24", "96")
    }
    value = dict(seed=seed, cold=cold, stats=stats, checks=checks, ok=ok, times=times)
    print(
        "Round",
        rep,
        method,
        "all exact",
        ok,
        "cold",
        cold,
        [v["total"] for v in stats.values()],
        flush=True,
    )
    if not pilot:
        save(BASE / f"{rep}-{method}.json", value)


def summarize():
    seed = verify()
    runs = [{k: read(BASE / f"{rep}-{k}.json") for k in METHODS} for rep in (0, 1)]
    check(
        all(v["seed"] == seed and len(v["times"]) == 444 for r in runs for v in r.values()),
        "Lost measurements",
    )
    decisions = {}
    for method in METHODS[:-1]:
        ok = all(v["ok"] for r in runs for v in (r["reference"], r[method]))
        ratios = [
            {
                n: {
                    k: round(
                        r[method]["stats"][n]["total"][k] / r["reference"]["stats"][n]["total"][k],
                        6,
                    )
                    for k in ("median", "p95")
                }
                for n in ("24", "96")
            }
            for r in runs
        ]
        faster = all(t <= 0.80 for s in ratios for p in s.values() for t in p.values())
        decisions[method] = dict(matches=ok, elapsed_ratios=ratios, recommend=ok and faster)
    save(BASE / "decision.json", decisions)
    print(decisions, digest(decisions))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("action", choices=("seal", "pilot", "check", "run", "summarize"))
    action = p.parse_args().action
    if action == "seal":
        save(BASE / "binding.json", binding())
        print("Registered", verify())
    elif action == "check":
        print(verify())
    elif action == "pilot":
        asyncio.run(run(0, "context", pilot=True))
    elif action == "summarize":
        summarize()
    else:
        for rep in (0, 1):
            for method in METHODS if rep == 0 else METHODS[::-1]:
                if not (BASE / f"{rep}-{method}.json").exists():
                    asyncio.run(run(rep, method))
        summarize()
