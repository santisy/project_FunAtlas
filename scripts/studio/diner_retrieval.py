"""Compare ranking methods on 20 authored, source-specific v0.3 development questions."""

import argparse
import asyncio
import csv
from pathlib import Path

from mcp import Client

from funatlas.config import Settings
from funatlas.studio.design_mcp import server
from funatlas.studio.design_search import Search, sources
from funatlas.studio.retrieval import rank
from funatlas.studio.service import open_library

from .arena_run import save
from .arena_site import sha
from .diner_run import INPUT
from .host import verify

QUESTIONS = INPUT / "depth/transfer.tsv"


def measure(lib):
    rows = []
    with QUESTIONS.open() as f:
        for row in csv.DictReader(f, delimiter="\t"):
            target, query = row["key"], row["question"]
            verify(target in lib.pack.notes, "Missing evidence")
            with lib.read() as conn:
                rankings = {
                    m: getattr(rank(conn, lib, query, mode=m, study=False), m)[:10]
                    for m in ["lexical", "vector"]
                }
            for enabled, name in [(False, "fusion"), (True, "fusion_with_affinity")]:
                rankings[name] = [
                    s.key for s in sources(lib, Search(query=query, limit=10), use_affinity=enabled)
                ]
            rows.append(dict(**row, rankings=rankings))
    summary = {}
    for mode in rows[0]["rankings"]:
        found = [
            r["rankings"][mode].index(r["key"]) + 1 if r["key"] in r["rankings"][mode] else 11
            for r in rows
        ]
        summary[mode] = {
            "n": len(found),
            "hit1": found.count(1),
            "hit5": sum(i <= 5 for i in found),
            "hit10": sum(i <= 10 for i in found),
            "mrr10": round(sum(1 / v for v in found if v <= 10) / len(found), 4),
        }
    return dict(
        questions_sha256=sha(QUESTIONS.read_bytes()),
        edition=lib.edition,
        summary=summary,
        rows=rows,
    )


async def retry(lib):
    """Retest the actual page-size failure against the current MCP schema."""
    filters = {"query": "retain", "match": "anchored", "limit": 10}
    async with Client(server(lib, None)) as client:
        reply = await client.call_tool("find_examples", {"filters": filters})
        verify(
            not reply.is_error and reply.structured_content["results"], "Pagination replay failed"
        )
        return dict(filters=filters, **reply.structured_content)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    with open_library(Settings(), current=True) as library:
        report = measure(library)
        report["recovered_search"] = asyncio.run(retry(library))
        save(args.out, report)
        print(report["summary"])
