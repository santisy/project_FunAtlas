"""Small opt-in source scan. Standard output contains NO source text by default."""

import argparse
import json
import sys
import time
from collections import Counter
from datetime import UTC, datetime
from hashlib import sha256
from html.parser import HTMLParser
from pathlib import Path

import httpx

from funatlas.config import PACKAGE
from funatlas.steam import ReviewQuery, Steam
from funatlas.studio.sources import Batch, Game, Plan, Source

ROOT = PACKAGE / "data/studio"
NEWS = "https://api.steampowered.com/ISteamNews/GetNewsForApp/v2/"
DETAILS = "https://store.steampowered.com/api/appdetails"


class Listing(HTMLParser):
    def __init__(self):
        super().__init__()
        self.words = []

    def handle_data(self, data):
        self.words.extend(data.split())


def listing(http, game):
    response = http.get(
        DETAILS, params=dict(appids=game.app_id, l="english", cc="us", filters="basic")
    )
    item = response.raise_for_status().json()[str(game.app_id)]["data"]
    if item["type"] != "game" or item["steam_appid"] != game.app_id:
        raise ValueError("Store identity mismatch")
    parser = Listing()
    parser.feed(item["about_the_game"])
    parser.close()
    return " ".join(parser.words)


def news(http, game, count, before=None):
    params = dict(
        appid=game.app_id,
        count=count,
        maxlength=0,
        feeds="steam_community_announcements",
        enddate=before or game.news_cutoff,
    )
    feed = http.get(NEWS, params=params).raise_for_status().json()["appnews"]
    if feed["appid"] != game.app_id:
        raise ValueError("Wrong news feed")
    return feed["newsitems"]


def story_text(row):
    return row["title"] + "\n" + row.get("contents", "")


def page(http, game: Game, plan: Plan, stream):
    rejected = Counter()
    entries = []
    if stream == "listing":
        seen = 1
        entries.append((listing(http, game), dict(channel="listing", language="english")))
    elif stream == "announcement":
        stories = news(http, game, plan.announcements_per_game)
        seen = len(stories)
        for item in stories:
            if item["appid"] != game.app_id or item["feedname"] != "steam_community_announcements":
                rejected["wrong-feed"] += 1
            elif item["date"] > game.news_cutoff:
                rejected["newer"] += 1
            else:
                entries.append(
                    (
                        story_text(item),
                        dict(
                            channel=stream,
                            language="unknown",
                            gid=str(item["gid"]),
                            created=item["date"],
                        ),
                    )
                )
    else:
        cutoff = int(plan.cutoff.timestamp())
        query = ReviewQuery(
            app_id=game.app_id,
            language=stream,
            page_size=plan.reviews_per_language,
            start=1,
            end=cutoff,
        )
        reviews = Steam(http).page(query).data.reviews
        seen = len(reviews)
        for r in reviews:
            if r.language != stream:
                rejected["wrong-language"] += 1
            elif r.timestamp_created > cutoff or r.timestamp_updated > cutoff:
                rejected["newer"] += 1
            elif not (0 < r.timestamp_created <= r.timestamp_updated):
                rejected["invalid-time"] += 1
            else:
                entries.append(
                    (
                        r.review,
                        dict(
                            channel="review",
                            language=stream,
                            created=r.timestamp_created,
                            updated=r.timestamp_updated,
                        ),
                    )
                )
    tag = {"listing": "store", "announcement": "patch", "schinese": "zh", "english": "en"}[stream]
    sources = []
    bodies = {}
    fetched = datetime.now(UTC)
    for index, (text, meta) in enumerate(entries, 1):
        raw = text.encode()
        if not text.strip():
            rejected["empty"] += 1
        elif len(raw) > 150_000:
            rejected["oversize"] += 1
        else:
            key = f"{game.key}-{tag}{index:02}"
            sources.append(
                Source(
                    key=key,
                    game=game.key,
                    sha256=sha256(raw).hexdigest(),
                    nbytes=len(raw),
                    fetched=fetched,
                    **meta,
                )
            )
            bodies[key] = text
    batch = Batch(
        game=game.key, stream=stream, received=seen, rejected=dict(rejected), sources=sources
    )
    return batch, bodies


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--plan", type=Path, default=ROOT / "plan.json")
    p.add_argument("--game", required=True, help="One game key in the acquisition plan")
    p.add_argument("--live", action="store_true", required=True, help="Contact Valve")
    p.add_argument(
        "--inspect",
        action="store_true",
        help="Also stream bodies to a trusted local curator. Never redirect into the dataset.",
    )
    args = p.parse_args()
    plan = Plan.model_validate_json(args.plan.read_bytes())
    game = next((g for g in plan.games if g.key == args.game), None)
    if game is None:
        p.error("Unknown game key")
    with httpx.Client(
        headers={"User-Agent": "FunAtlas/0.2 (game design research)"}, timeout=20, trust_env=False
    ) as http:
        for i, stream in enumerate(["listing", "announcement", *plan.languages]):
            if i:
                time.sleep(1.1)
            batch, bodies = page(http, game, plan, stream)
            obj = batch.model_dump(mode="json", exclude_none=True)
            if args.inspect:
                obj = {"batch": obj, "inspect": bodies}
            print(
                json.dumps(obj, ensure_ascii=False, separators=(",", ":")),
                file=sys.stdout,
                flush=True,
            )


if __name__ == "__main__":
    main()
