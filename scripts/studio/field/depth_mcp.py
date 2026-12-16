"""Compare default and semantic search over the real MCP transport on the combined index."""

import argparse
import asyncio
from pathlib import Path

from mcp import Client

from funatlas.encoder_assets import MODEL_REV
from funatlas.studio.design_evidence import channel_of
from funatlas.studio.discovery import describe
from funatlas.studio.indexing import edition_id

from ..agent_example import call, example_server
from ..host import digest
from ..reference_check import write
from .audit import require
from .depth_questions import DEST, questions
from .replay import read

RECORD = DEST / "mcp.json"
ARCHIVED = "5384afbf8c4c5c89f938a5526f50fe1b89b8a8fb141aad88ece00030371f7fc8"
MODES = ("anchored", "semantic")


def cases():
    items = questions()
    for mode in MODES:
        for item in items:
            filters = dict(query=item["question"], match=mode, channel="review", limit=8)
            yield item, filters


def position(keys, target):
    return keys.index(target) + 1 if target in keys else 0


async def exercise():
    settings = example_server(selected_update=True)
    rows = []
    async with Client(settings, read_timeout_seconds=100) as client:
        for item, filters in cases():
            response = await call(client, "find_examples", filters=filters)
            keys = [r["key"] for r in response["results"]]
            proof = None
            if keys:
                proof = await call(client, "inspect_evidence", **response["inspect_evidence"])
            rows.append(
                dict(
                    id=item["id"],
                    filters=filters,
                    edition=response["edition"],
                    keys=keys,
                    position=position(keys, item["key"]),
                    results=digest(response),
                    inspection=digest(proof) if proof else None,
                )
            )
    return rows


def verify(pack, rows=None):
    """Reconstruct every inspection. Only a live repeat measures the database order anew."""
    if rows is None:
        rows = read(RECORD)
        require(digest(rows) == ARCHIVED, "Changed MCP search log")
    edition = edition_id(pack, MODEL_REV)
    positions = {mode: [] for mode in MODES}
    for (item, filters), row in zip(cases(), rows, strict=True):
        keys = row["keys"]
        require(
            row["edition"] == edition
            and row["id"] == item["id"]
            and row["filters"] == filters
            and len(keys) == len(set(keys)) <= filters["limit"]
            and row["position"] == position(keys, item["key"]),
            "Unexpected MCP query or ordering",
        )
        require(
            all(
                key in pack.apps
                and channel_of(pack, key) == "review"
                and (item["style"] == "anonymous" or pack.apps[key] == item["app"])
                for key in keys
            ),
            "Unexpected MCP source or game",
        )
        proof = describe(pack, edition, keys).model_dump(mode="json") if keys else None
        require(row["inspection"] == (digest(proof) if proof else None), "Changed MCP inspection")
        positions[filters["match"]].append(row["position"])
    return {
        mode: {cut: sum(0 < p <= cut for p in values) for cut in (1, 3, 5, 8)}
        for mode, values in positions.items()
    }


def main():
    from .depth_search import editions

    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--repeat", type=Path, help="Use installed combined index and a fresh output")
    args = cli.parse_args()
    _, pack = editions()
    print("Archived", verify(pack))
    if args.repeat:
        rows = asyncio.run(exercise())
        print("Current", verify(pack, rows))
        print("Same result and inspection digests", digest(rows) == ARCHIVED)
        write(args.repeat, rows)


if __name__ == "__main__":
    main()
