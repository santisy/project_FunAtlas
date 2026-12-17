"""Check and optionally package a local research selection. No operator state is modified."""

import argparse
import asyncio
import json
from collections import Counter
from pathlib import Path

from mcp import Client
from pydantic import ValidationError

from funatlas.studio import gateway, mechanism_library, snapshot
from funatlas.studio import mechanism_pages as pages
from funatlas.studio.reader import no_duplicates
from research.evidence_loop.meter import exclusive

from .bench import ROOT, read, write
from .pages_trial import DIR
from .vectors import temporary


def failures(pack, item, index):
    window = pages._Window(title=item["title"], offered=item["window"])
    data = pages._prompt(pack, window.title, pages._accounts(pack, window))
    counts = Counter()
    for path in sorted((ROOT / "calls" / "pages" / f"p{index:02}").glob("*.json")):
        try:
            raw = json.loads(read(path)["reply"]["content"], object_pairs_hook=no_duplicates)
            pages._Draft.model_validate(raw, context=data)
        except ValidationError as error:
            counts.update(set(e["msg"] for e in error.errors(include_input=False)))
        except ValueError:
            counts["Malformed JSON"] += 1
        else:
            raise ValueError("Unexpected valid reply in a rejected page")
    return dict(counts)


def check(pack):
    selected, details = [], []
    for i, record in enumerate(read(DIR / "manifest.json")):
        if record["failure"]:
            details.append(dict(title=record["title"], problems=failures(pack, record, i)))
        else:
            page = pages.Page.model_validate(record["record"])
            pages.validate_page(pack, page)
            if page.title != record["title"] or not set(page.offered) <= set(record["window"]):
                raise ValueError("Compilation input mismatch")
            if page.entries:
                selected.append(page)
    shelf = mechanism_library.bind(pack, selected)
    stats = dict(
        revision=shelf.revision,
        dataset=shelf.dataset,
        pages=len(selected),
        paired=sum(len(p.contrasts) for p in selected),
        rows=sum(len(p.entries) for p in selected),
        keys=len({r.key for p in selected for r in p.entries}),
        docs=len({r.digest for p in selected for r in p.entries}),
        games=len({r.app for p in selected for r in p.entries}),
        errors=details,
    )
    write(DIR / "lint.json", stats)
    print(stats)
    return shelf


async def verify(lib, path, shelf):
    checked = 0
    async with Client(gateway.server(lib, None, pages=path)) as client:
        status = (await client.call_tool("dataset_status", {})).structured_content
        if not status["mechanism_pages"]:
            raise ValueError("No page index")
        listing = (await client.call_tool("browse_mechanisms", {})).structured_content
        if {row["revision"] for row in listing["topics"]} != {p.revision for p in shelf.pages}:
            raise ValueError("Wrong pages")
        for page in shelf.pages:
            result = (
                await client.call_tool("browse_mechanisms", dict(revision=page.revision))
            ).structured_content
            if result["page"]["revision"] != page.revision:
                raise ValueError("Changed revision")
            records = (
                await client.call_tool("inspect_evidence", result["inspect_evidence"])
            ).structured_content["records"]
            if [(r["key"], r["statement"], r["limit"]) for r in records] != [
                (e.key, e.statement, e.limit) for e in page.entries
            ]:
                raise ValueError("Lost record or source limits")
            checked += len(records)
    return dict(
        pages=len(shelf.pages), records=checked, edition=lib.edition, library=shelf.revision
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--private-check", action="store_true")
    parser.add_argument(
        "--revisions", type=Path, help="Operator list of selected page revisions, one per line"
    )
    parser.add_argument("--out", type=Path)
    options = parser.parse_args()
    pack = snapshot.load().pack
    shelf = check(pack)
    if options.private_check:
        path = DIR / "research-shelf.json"
        write(path, shelf.model_dump(mode="json"))
        with temporary(vector=False) as lib:
            summary = asyncio.run(verify(lib, path, shelf))
        print(summary)
        write(DIR / "inspection.json", summary)
    if options.revisions or options.out:
        if not (options.revisions and options.out):
            parser.error("Supply both an operator selection and a new output file")
        requested = options.revisions.read_text().splitlines()
        lookup = {p.revision: p for p in shelf.pages}
        if set(requested) - lookup.keys():
            parser.error("Unknown revision")
        result = mechanism_library.bind(pack, [lookup[r] for r in requested])
        exclusive(options.out, result.model_dump(mode="json"))
