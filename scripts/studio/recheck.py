"""Resolve selected evidence by revision and UTF-8 span. Do not log raw text, URLs or authors."""

import argparse
import json
import time
from collections import defaultdict
from datetime import UTC, datetime
from typing import Literal

import httpx

from funatlas.steam import Steam
from funatlas.studio.catalog import BUNDLE
from funatlas.studio.sources import Batch, Game, Plan, Source, Span

from .capture import listing, news, story_text
from .discover import items, text_of


def resolve(http: httpx.Client, game: Game, source: Source) -> list[bytes]:
    if source.channel == "announcement":
        records = news(http, game, 5, before=(source.created or 0) + 1)
        return [
            story_text(r).encode()
            for r in records
            if str(r["gid"]) == source.gid
            and r["appid"] == game.app_id
            and r["feedname"] == "steam_community_announcements"
            and r["date"] == source.created
        ]
    if source.channel == "review":
        page = Steam(http).page(source.review_query(game.app_id))
        return [
            r.review.encode()
            for r in page.data.reviews
            if r.timestamp_created == source.created and r.language == source.language
        ]
    return [listing(http, game).encode()]


def check(
    bodies: list[bytes], source: Source, spans: list[Span]
) -> Literal["missing", "changed", "span-mismatch", "verified"]:
    if not bodies:
        return "missing"
    originals = [b for b in bodies if source.resolves(b)]
    if not originals:
        return "changed"
    return "verified" if all(s.check(originals[0]) for s in spans) else "span-mismatch"


def verify(keys):
    plan = Plan.model_validate_json((BUNDLE / "plan.json").read_bytes())
    games = {g.key: g for g in plan.games}
    index = {
        source.key: source
        for raw in (BUNDLE / "batches.jsonl").read_bytes().splitlines()
        for source in Batch.model_validate_json(raw).sources
    }
    notes = {
        r["key"]: r for r in map(json.loads, (BUNDLE / "notes.jsonl").read_bytes().splitlines())
    }
    if (BUNDLE / "proposals.jsonl").exists():
        for raw in (BUNDLE / "proposals.jsonl").read_bytes().splitlines():
            record = json.loads(raw)
            if record["id"] in keys:
                notes[record["id"]] = record
    selected = defaultdict(list)
    for key in keys:
        selected[notes[key]["source"]].append(key)
    with httpx.Client(
        timeout=20, trust_env=False, headers={"User-Agent": "FunAtlas/0.2 (version check)"}
    ) as client:
        for i, (src, group) in enumerate(selected.items()):
            if i:
                time.sleep(1.5)
            spans = [Span.model_validate(notes[k]["span"]) for k in group]
            if src in index:
                s = index[src]
                if any(notes[k]["digest"] != s.sha256 for k in group):
                    raise ValueError("Foreign digest")
                status = check(resolve(client, games[s.game], s), s, spans)
            else:
                from hashlib import sha256

                apps = {notes[k]["app"] for k in group}
                if len(apps) != 1:
                    raise ValueError("Ambiguous app")
                raw = text_of(items(client, list(apps))[0]).encode()
                status = "changed"
                if sha256(raw).hexdigest() == src:
                    status = "verified" if all(z.check(raw) for z in spans) else "span-mismatch"
            yield dict(at=datetime.now(UTC).isoformat(), keys=group, status=status)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--live", action="store_true", required=True)
    p.add_argument("keys", nargs="+")
    a = p.parse_args()
    if not 1 <= len(a.keys) <= 20:
        p.error("Check one small set at a time")
    for result in verify(a.keys):
        print(json.dumps(result, separators=(",", ":")), flush=True)
