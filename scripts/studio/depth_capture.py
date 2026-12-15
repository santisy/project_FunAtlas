"""Re-verify selected Steam source versions and stage a small predeclared expansion."""

import argparse
import json
import os
import time
from pathlib import Path

import httpx

from funatlas.studio.pack import load
from funatlas.studio.sources import Game

from .capture import page

EXTRA = {
    3205380: "omelet",
    3048840: "hungry",
    3734290: "sushi",
    4555040: "sushiamo",
    1404850: "landlord",
    1970580: "backpack",
    2427700: "battles",
    2797340: "ranch",
}
SAMPLE = {
    "spire",
    "train",
    "wildfrost",
    "balatro",
    "dice",
    "grid",
    "cobalt",
    "starvaders",
    "vault",
    "roguebook",
    "fights",
    "shogun",
    "chrono",
    "hellcard",
    "tavern",
    "ring",
}


def capture(out: Path):
    os.umask(0o077)
    out.mkdir(mode=0o700, parents=True, exist_ok=True)
    pack = load()
    games = [
        Game(
            app_id=app,
            key=key,
            name=pack.catalog[app].title,
            alias=pack.catalog[app].title,
            news_before="2026-12-14",
        )
        for app, key in EXTRA.items()
    ]
    games.extend(g for g in pack.games.values() if g.key in SAMPLE)
    with httpx.Client(
        headers={"User-Agent": "FunAtlas/0.3 (game design research)"}, timeout=12, trust_env=False
    ) as http:
        for game in games:
            streams = (
                ["announcement", "english", "listing", "schinese"]
                if game.app_id in EXTRA
                else ["announcement"]
            )
            for stream in streams:
                file = out / f"{game.key}-{stream}.json"
                if file.exists():
                    continue
                time.sleep(0.75)
                try:
                    batch, bodies = page(http, game, pack.plan, stream)
                    if game.app_id not in EXTRA:
                        expected = {
                            s.sha256: s
                            for s in pack.sources.values()
                            if s.game == game.key and s.channel == "announcement"
                        }
                        bodies = {
                            expected[row.sha256].key: bodies[row.key]
                            for row in batch.sources
                            if row.sha256 in expected and row.gid == expected[row.sha256].gid
                        }
                    payload = {
                        "game": game.model_dump(mode="json"),
                        "batch": batch.model_dump(mode="json"),
                        "bodies": bodies,
                    }
                    file.write_text(json.dumps(payload, ensure_ascii=False))
                    print(game.key, stream, len(bodies), flush=True)
                except (httpx.HTTPError, ValueError, KeyError, TypeError) as error:
                    print(game.key, stream, type(error).__name__, str(error)[:95], flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", required=True)
    parser.add_argument("--out", type=Path, required=True)
    capture(parser.parse_args().out)
