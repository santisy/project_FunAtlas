"""Check that the opt-in tools return the same data as blinded study packets.

The app sees the request and its query-only plan. Comparisons to the frozen candidates
and source notes happen only on the test side. No target or grade is loaded.
"""

import argparse
import asyncio
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

from mcp import Client, StdioServerParameters

from research.maker_workflows.architecture.common import GENRES, INDEX, check, digest, read, save
from research.maker_workflows.architecture.resources import quantities
from research.maker_workflows.engine.agent_cases import call
from research.maker_workflows.synthesis.transport import inspection

from .reading_trial import RUN, verify
from .room import AREA
from .token_index import DOCS, LAB

TOOLS = (
    "browse_player_reports",
    "select_player_reports",
    "scan_player_reports",
    "compare_decision_paths",
    "inspect_evidence",
)


def process(home, method):
    args = ["-B", "-I", "-m", "funatlas.studio.investigation_mcp", "--index", str(INDEX.resolve())]
    if method == "token":
        args.extend(["--tokens", str((LAB / "serving.f32").resolve())])
    return Client(
        StdioServerParameters(
            command=sys.executable,
            args=args,
            cwd=home,
            env={
                "HOME": str(home),
                "FUNATLAS_EDITION": "v05",
                "FUNATLAS_DB": "postgresql:///funatlas",
                "FUNATLAS_SCHEMA": "funatlas",
                "FUNATLAS_CACHE": str(Path(".cache").resolve()),
                "HF_HUB_OFFLINE": "1",
                "TRANSFORMERS_OFFLINE": "1",
                "DEEPSEEK_API_KEY": "",
                "OPENBLAS_NUM_THREADS": "1",
            },
        ),
        read_timeout_seconds=120,
    )


def request(t, method, size):
    a, b = t["parts"], t["search"]
    n = max(len(a), len(b))
    return dict(
        query=t["query"],
        genre=t["genre"],
        titles="genre_only",
        method=method,
        size=size,
        focus=dict(
            mode="account" if n == 1 else "contrast",
            needs=[dict(clause=a[i % len(a)], alternate=b[i % len(b)]) for i in range(n)],
        ),
    )


async def row(client, t, method, n):
    arg = request(t, method, n)
    start = perf_counter()
    panel = await call(client, "browse_player_reports", request=arg)
    shown = perf_counter()
    check(len(panel["reports"]) == n and not panel["apps"], "Expected an intact genre sample")
    # Select a reproducible eight distinct visible labels including positions beyond eight.
    choices = sorted(panel["reports"], key=lambda c: digest(["selection", panel["identity"], c]))[
        :8
    ]
    selected = dict(request=arg, identity=panel["identity"], picks=choices)
    response = await call(client, "select_player_reports", selection=selected)
    checked = perf_counter()
    ids = await inspection(client, response, t)
    end = perf_counter()
    check(
        len(ids) == 8
        and [r["statement"] for r in response["observations"]]
        == [panel["reports"][k] for k in choices],
        "Selected reports changed",
    )
    ranks = [r["ranks"][method] for r in response["observations"]]
    times = [
        round(1000 * v, 3) for v in (shown - start, checked - shown, end - checked, end - start)
    ]
    return panel, dict(selected=ids, ranks=ranks), times


async def run(method, label):
    verify()
    inputs = read(RUN / "input.json")
    target = read(RUN / ("multivector.json" if method == "token" else "conventional.json"))
    docs = read(DOCS)
    home = AREA / "transport" / label / method
    check(set(inputs) == set(target) and len(inputs) == 444, "Unmatched blind comparison")
    result = {}
    times = {}
    with TemporaryDirectory(prefix="funatlas-collection-") as temp:
        async with process(Path(temp), method) as client:
            tools = {t.name: t.annotations for t in (await client.list_tools()).tools}
            check("investigate_player_reports" not in tools, "Unexpected provider")
            check(
                all(
                    tools[name].read_only_hint and not tools[name].open_world_hint for name in TOOLS
                ),
                "Unexpected tools",
            )
            for g in GENRES:
                for k, t in inputs.items():
                    if t["genre"] != g:
                        continue
                    result[k] = {}
                    times[k] = {}
                    for size in (24, 96):
                        panel, res, elapsed = await row(client, t, method, size)
                        expected = target[k][:size]
                        content = sorted(panel["reports"].values())
                        mismatch = content != sorted(docs[key]["statement"] for key in expected)
                        rank_error = res["selected"] != [expected[i - 1] for i in res["ranks"]]
                        result[k][size] = dict(
                            identity=panel["identity"],
                            count=len(content),
                            documents=digest(content),
                            provenance=digest(res),
                            content_changed=mismatch,
                            ranks_changed=rank_error,
                        )
                        times[k][size] = elapsed
                print("Checked", len(result), flush=True)
        check(not list(Path(temp).glob("*.sqlite*")), "Unexpected local state")
    save(home / "checks.json", result)
    if not (home / "latency.json").exists():
        save(home / "latency.json", times)
    for n in (24, 96):
        print(
            method,
            n,
            "content mismatch",
            sum(x[n]["content_changed"] for x in result.values()),
            "rank mismatch",
            sum(x[n]["ranks_changed"] for x in result.values()),
        )
        print(
            {
                step: quantities([v[n][j] for v in times.values()])
                for j, step in enumerate(("browse", "select", "inspect", "all"))
            }
        )
    print("Summary", len(result), digest(result))
    verify()


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("mode", choices=("hybrid", "token"))
    p.add_argument("label", choices=("initial", "repeat", "verified"))
    cfg = p.parse_args()
    asyncio.run(run(cfg.mode, cfg.label))
