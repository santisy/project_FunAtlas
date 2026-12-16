"""Reconstruct a blind catalog sample without exposing store bodies or retrieval targets."""

import argparse
import itertools
import json
import os
import re
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path

import httpx

from funatlas.studio.cohorts import assemble
from funatlas.studio.depth import current_pack
from funatlas.studio.pack import Pack

from ..casual_catalog_api import Client, encode, verify
from ..discover import text_of
from ..isolation import ROOT
from .capture import digest

CATALOG = ROOT / "eval/v04/casual"
PLAN = ROOT / "docs/v04/catalog-plan.md"
PLAN_SHA = "95d633139d21e4eca5380b4f80eeecddfb11799f412d3e131e9c64e6eeb32133"
CONTACT = re.compile(r"[\w.+-]*@[\w.-]+|(?:\+?\d[ ().-]*){10,}|discord\.gg/\S+", re.I)


def inventory() -> Pack:
    if sha256(PLAN.read_bytes()).hexdigest() != PLAN_SHA:
        raise ValueError("Changed description audit plan")
    return assemble(current_pack(), CATALOG / "candidates.jsonl", CATALOG / "catalog.jsonl")


def mask(body: str) -> str:
    return CONTACT.sub(lambda m: " " * len(m[0]), body)


def sample(pack: Pack) -> list[int]:
    cells = defaultdict(list)
    for app, genre in pack.genres.items():
        cells[genre, app in pack.sampled].append(app)

    def rank(app, stage):
        return digest(f"funatlas-loop-check-1/{stage}/{app}"), app

    selected = []
    for (genre, _), apps in cells.items():
        quota = 60 if genre == "deckbuilder" else 10
        selected.extend(sorted(apps, key=lambda k: rank(k, "sample"))[:quota])
    return sorted(selected, key=lambda k: rank(k, "order"))


def read_sources(pack: Pack, pages: list[Path]) -> tuple[dict[int, str], dict[int, str]]:
    verified = {}
    missing = dict.fromkeys(pack.catalog, "missing")
    for folder in pages:
        for path in sorted(folder.glob("*.json")):
            page = json.loads(path.read_bytes())
            if page.pop("checksum") != sha256(encode(page)).hexdigest() or page["key"] != path.stem:
                raise ValueError("Changed catalog snapshot")
            for row in page.get("rows", []):
                app = row.get("id")
                if app not in missing or row.get("appid") != app:
                    continue
                item = pack.catalog[app]
                text = text_of(row)
                if digest(text) != item.sha256 or len(text.encode()) != item.nbytes:
                    # A later search summary cannot override a matching full description.
                    if missing[app] == "missing":
                        missing[app] = "changed"
                elif not mask(text).strip():
                    missing[app] = "empty"
                elif len(text) > 9000:
                    missing[app] = "oversize"
                else:
                    verified[app] = text
                    missing.pop(app)
    return verified, missing


def request_missing(pack: Pack, cache: Path, existing: list[Path], budget: int):
    """One pass over uncovered games. A new listing cannot substitute for a changed digest."""
    found, _ = read_sources(pack, existing)
    with httpx.Client(trust_env=False, timeout=35) as http:
        steam = Client(cache, http, budget)
        for apps in itertools.batched(sorted(pack.catalog.keys() - found.keys()), 35):
            verify(steam, list(apps))


def blind(pack: Pack, texts: dict[int, str]) -> bytes:
    return b"".join(
        encode(dict(app=k, group=pack.genres[k], text=mask(texts.get(k, "")))) + b"\n"
        for k in sample(pack)
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--pages", type=Path, action="append", default=[], help="Private catalog cache")
    p.add_argument("--fetch", type=Path, help="Explicit Steam opt-in. Use a new private cache.")
    p.add_argument("--requests", type=int, default=0)
    p.add_argument("--sample", type=Path, required=True)
    args = p.parse_args()
    os.umask(0o077)
    pack = inventory()
    if args.fetch:
        if not 1 <= args.requests <= 210 or args.fetch in args.pages:
            p.error("Use a separate --fetch path with 1 to 210 requests.")
        request_missing(pack, args.fetch, args.pages, args.requests)
        args.pages.append(args.fetch)
    texts, missing = read_sources(pack, args.pages)
    result = blind(pack, texts)
    with args.sample.open("xb") as stream:
        stream.write(result)
    print(len(texts), Counter(missing.values()), sha256(result).hexdigest())


if __name__ == "__main__":
    main()
