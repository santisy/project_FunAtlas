"""Discover broad tag cohorts and verify separate game-design samples via the Steam Web API."""

import argparse
import json
import re
from collections import Counter
from collections.abc import Iterator
from contextlib import nullcontext
from pathlib import Path

import httpx

from funatlas.studio.catalog import listings

from .casual_catalog_api import Client, RequestLimit, english_tags, search, verify
from .casual_catalog_release import assemble, export, facets, read_screen
from .casual_catalog_rules import ANCHORS, CASUAL, NON_TABLE, valid

GENRES = ("puzzle", "management", "idle", "arcade", "tabletop")
SIZE = 500
MAX_REQUESTS = 600
# Only direct requests to known public metadata methods. Every tuple is a conjunction.
ROUTES = {
    "puzzle": [((1664, 597), 7), ((1665,), 3), ((1730,), 2), ((6129, 597), 2), ((24003, 597), 1)],
    "management": [
        ((12472, 597), 8),
        ((91114,), 6),
        ((3920,), 5),
        ((16689, 597), 6),
        ((12472, 97376), 2),
        ((12472, 1654), 2),
        ((16689,), 6),
    ],
    "idle": [((615955,), 10), ((560542,), 11), ((379975,), 4)],
    "arcade": [
        ((1773, 597), 11),
        ((5154, 597), 3),
        ((1752, 597), 3),
        ((6621,), 1),
        ((8666, 597), 2),
    ],
    "tabletop": [
        ((1770, 597), 5),
        ((13070,), 4),
        ((7556, 597), 3),
        ((1666, 597), 5),
        ((33572,), 2),
        ((4184,), 2),
        ((17389, 597), 5),
        ((1770,), 8),
        ((17389,), 8),
        ((1666, 1654), 2),
        ((1666, 5350), 2),
        ((7556,), 3),
    ],
}


def discover(client: Client) -> dict[int, dict]:
    tags = {r["tagid"]: r["name"] for r in english_tags(client)["tags"]}
    pool = {}
    for number in range(max(len(routes) for routes in ROUTES.values())):
        for genre, routes in ROUTES.items():
            if number >= len(routes):
                continue
            group, pages = routes[number]
            names = [tags[t] for t in group]
            for n in range(pages):
                response = search(client, group, n * SIZE, SIZE)
                for item in response["rows"]:
                    pool.setdefault(item["id"], item)
                if (n + 1) * SIZE >= response["total"] or len(response["rows"]) < SIZE:
                    break
            if client.http:
                print(genre, names, response["total"], n + 1, len(pool), flush=True)
    return pool


# Deliberate coverage of well-known loops and a few unusual designs from the first query.
# They receive no exemption from verification, genre checks or the release cutoff.
PRIORITY = (
    1135690,
    1509960,
    736260,
    557600,
    1629520,
    1435790,
    702670,
    329110,
    790740,
    1260520,
    2702170,
    2600140,
    1701190,
    287980,
    1868140,
    3070070,
    239820,
    535930,
    1599600,
    1258080,
    3812600,
    448510,
    3552140,
    2291760,
    38120,
    37240,
    1127500,
    1210320,
    1454400,
    363970,
    1476970,
    1468260,
    1397920,
    3862670,
    1267910,
    3107330,
    2763740,
    1353300,
    2905170,
    2666510,
    1147690,
    346900,
    1794680,
    977950,
    323850,
    1173370,
    732430,
    1477590,
    433950,
    442120,
    513510,
    1058830,
    893030,
    5037200,
    3480,
    264200,
    1128810,
    544730,
    282800,
    1054490,
    247000,
    1455630,
    794800,
    598810,
    518060,
    2477010,
    376680,
    528250,
    1455840,
    1910150,
)

# These permissive short-description cues schedule API verification only. The
# released catalog applies separate, stricter rules on the verified metadata.
BUDGET = {"puzzle": 2200, "management": 2700, "idle": 2600, "arcade": 2700, "tabletop": 3300}
SCHEDULE = {
    "puzzle": r"puzzl|sokoban|jigsaw|match[- ]?(3|three)|crossword|sudoku|nonogram|brain.?teaser|logic|word game",
    "management": r"time.?management|shops?|stores?|retail|restaurant|diner|customer|kitchen|caf[eé]|bakery|hotel|tavern|factor(y|ies)|company|tycoon|farm|resort|barista|business|employees|staff|orders|hospital|passenger",
    "idle": r"idle|incremental|clicker|offline|passive income",
    "arcade": r"arcade|reflex|timing|dodg|reaction|high.?score|score attack|pinball|endless|rhythm|beat|fast.paced|jump|shoot.?em|platform|surviv|runner",
    "tabletop": r"board.?game|table.?top|chess|mah.?jo|solitaire|card|dice|tile|board|turn.based|domino|checkers|backgammon|pass.?and.?play|trick.taking",
}


def plan(pool: dict[int, dict], prior: set[int]) -> list[int]:
    queues = {k: [] for k in GENRES}
    for app, item in pool.items():
        if app in PRIORITY or valid(item, prior):
            continue
        order = item.get("tagids", [])
        tags = set(order)
        light = bool(tags & CASUAL)
        for genre, anchors in ANCHORS.items():
            intersection = tags & anchors
            if not intersection:
                continue
            if genre == "management" and not light and not tags & {91114, 3920, 16689}:
                continue
            if genre == "tabletop" and tags & NON_TABLE:
                continue
            if genre == "arcade" and not light and 6621 not in tags:
                continue
            if genre == "puzzle" and not light and not tags & {1665, 1730, 24003}:
                continue
            if genre == "idle" and not tags & {615955, 560542}:
                continue
            reviews = item["reviews"]["summary_filtered"]["review_count"]
            rank = min(order.index(t) for t in intersection)
            cue = bool(re.search(SCHEDULE[genre], item["basic_info"]["short_description"], re.I))
            queues[genre].append(
                (not cue and rank >= 6, not cue and reviews < 250, -reviews, rank, app)
            )
    for genre in queues:
        queues[genre] = sorted(queues[genre])[: BUDGET[genre]]
    apps = [app for app in PRIORITY if app in pool and app not in prior]
    for n in range(max(BUDGET.values())):
        for queue in queues.values():
            if n < len(queue):
                apps.append(queue[n][-1])
    return list(dict.fromkeys(apps))


def batches(client: Client, apps: list[int]) -> Iterator[dict]:
    for i in range(0, len(apps), 35):
        yield verify(client, apps[i : i + 35])


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, default=Path(".cache/v04/casual-catalog/pages"))
    parser.add_argument("--output", type=Path, default=Path(".cache/v04/casual-catalog/replay"))
    parser.add_argument("--screened", type=Path, help="Reviewed TSV. Omit to build discovery only.")
    parser.add_argument("--request-budget", type=int, default=0, help="0 runs strictly offline")
    options = parser.parse_args()
    budget = options.request_budget
    if not 0 <= budget <= MAX_REQUESTS:
        parser.error(f"Request budget must be 0–{MAX_REQUESTS}")
    if not options.screened and (options.output / "catalog.jsonl").exists():
        parser.error("Avoid mixing a new discovery with an old screened catalog")
    screened = read_screen(options.screened) if options.screened else {}
    prior = listings()
    transport = httpx.Client(timeout=35, trust_env=False) if budget else nullcontext()
    with transport as http:
        client = Client(options.cache, http, budget)
        try:
            pool = discover(client)
            apps = plan(pool, set(prior))
            tags = facets(english_tags(client))
            broad, deep, skip = assemble(batches(client, apps), prior, screened)
        except RequestLimit as error:
            parser.error(str(error))
    export(options.output, broad, deep, tags)
    print(
        json.dumps(
            dict(
                live_requests=budget - client.left,
                distinct_query_ids=len(pool),
                verified_ids=len(apps),
                excluded=skip,
                candidates=Counter(r["genre"] for r in broad),
                screened=Counter(r["genre"] for r in deep),
            ),
            indent=2,
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()
