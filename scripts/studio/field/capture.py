"""Stratified, restartable Steam sampling. Store the minimal private input, never author data."""

import argparse
import json
import os
import time
from collections import Counter, deque
from collections.abc import Callable
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from typing import Any

import httpx
from pydantic import ValidationError

from funatlas.steam import ENDPOINT, Review, ReviewQuery, retry_delay
from funatlas.studio.catalog import Listing
from funatlas.studio.depth import current_pack
from funatlas.studio.pack import Pack

from ..capture import NEWS, story_text

CUTOFF = datetime(2026, 12, 15, tzinfo=UTC)
STREAMS = ("patch", "en-recent", "zh-recent", "en-down", "zh-down", "en-up", "zh-up")
FIRST_PAGES = STREAMS[:3]
LANGUAGES = {"en": "english", "zh": "schinese"}
ROLES = {"recent": 0, "up": 1, "down": 2}
MAX_BODY = 150_000


def digest(text: str) -> str:
    return sha256(text.encode()).hexdigest()


def write(path: Path, obj: object) -> None:
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, separators=(",", ":")) + "\n")
    tmp.replace(path)


def sample(pack: Pack, size: int) -> list[int]:
    """Preserve the baseline and interleave crossed popularity and card-tag strata."""
    if not len(pack.games) <= size <= len(pack.catalog):
        raise ValueError("Choose a bounded sample containing the baseline games.")
    groups: dict[tuple[int, bool], deque[int]] = {}

    def order(g: Listing) -> str:
        return digest(f"atlas04/{g.app}")

    for item in sorted(pack.catalog.values(), key=order):
        if item.app not in pack.games:
            groups.setdefault((item.band, item.cross_tag), deque()).append(item.app)
    # Prioritize games with rich player histories, retain the small and off-axis strata.
    weights = ((1, 1), (2, 4), (3, 12), (4, 16))
    result = list(pack.games)
    while len(result) < size:
        for band in reversed(range(4)):
            for crossed in (True, False):
                q = groups.get((band, crossed))
                for _ in range(weights[band][int(crossed)]):
                    if q and len(result) < size:
                        result.append(q.popleft())
    return result


def request(app: int, stream: str, until: int) -> tuple[str, dict[str, Any]]:
    if stream == "patch":
        return NEWS, {
            "appid": app,
            "count": 60,
            "maxlength": 0,
            "enddate": until,
            "feeds": "steam_community_announcements",
        }
    prefix, mode = stream.split("-")
    spec = ReviewQuery(app_id=app, language=LANGUAGES[prefix], page_size=100, start=1, end=until)
    fields = json.loads(spec.params()["input_json"])
    fields["review_type"] = ROLES[mode]
    if mode != "recent":
        fields.update(filter=0, day_range=0, use_review_quality=True)
    return ENDPOINT, {"input_json": json.dumps(fields, separators=(",", ":"))}


def selected(app: int, stream: str, item: dict[str, Any], until: int) -> dict | str:
    if stream == "patch":
        if item["appid"] != app or item["feedname"] != "steam_community_announcements":
            return "wrong-feed"
        data = dict(
            channel="announcement",
            gid=str(item["gid"]),
            language="unknown",
            created=item["date"],
            updated=None,
        )
        if not 0 < item["date"] <= until or not data["gid"].isdigit():
            return "invalid-news"
        text = story_text(item)
    else:
        prefix, mode = stream.split("-")
        r = Review.model_validate(item)
        if r.language != LANGUAGES[prefix] or (mode != "recent" and r.voted_up != (mode == "up")):
            return "wrong-stratum"
        if not 0 < r.timestamp_created <= r.timestamp_updated <= until:
            return "out-of-window"
        text = r.review
        data = dict(
            channel="review",
            language=r.language,
            created=r.timestamp_created,
            updated=r.timestamp_updated,
            recommended=r.voted_up,
            early=r.written_during_early_access,
            # Only used for within-title de-duplication. Never write the account or review ID.
            dedup=digest(f"{app}/{r.recommendationid}"),
        )
    if not text.strip() or len(text.encode()) > MAX_BODY or "\0" in text:
        return "empty-or-oversize"
    return {**data, "sha256": digest(text), "text": text}


def normalize(app: int, stream: str, result: dict, until: int, fetched: datetime) -> dict:
    if stream == "patch":
        news = result["appnews"]
        if news["appid"] != app:
            raise ValueError("Steam changed the requested application.")
        items = news.get("newsitems", [])
        if "newsitems" not in news and news.get("count") != 0:
            raise ValueError("Missing news response.")
    else:
        response = result["response"]
        if "reviews" not in response and not {"query_summary", "total_matching"} & response.keys():
            raise ValueError("Missing review response.")
        items = response.get("reviews", [])
    if not isinstance(items, list) or len(items) > (60 if stream == "patch" else 100):
        raise ValueError("Unexpected sample size.")
    kept, rejected = [], Counter()
    for raw in items:
        try:
            row = selected(app, stream, raw, until)
        except (ValidationError, TypeError, KeyError, AttributeError):
            row = "invalid-record"
        if isinstance(row, str):
            rejected[row] += 1
        else:
            kept.append(row)
    if items and rejected["invalid-record"] == len(items):
        raise ValueError("Upstream record format has changed.")
    return dict(
        app=app,
        stream=stream,
        until=until,
        received=len(items),
        fetched=fetched.isoformat(),
        rejected=dict(rejected),
        records=kept,
    )


def get(client: httpx.Client, app: int, stream: str, until: int, pause: float) -> dict:
    url, params = request(app, stream, until)
    for attempt in range(4):
        time.sleep(pause)
        try:
            response = client.get(url, params=params)
        except httpx.TransportError:
            if attempt >= 3:
                raise
            time.sleep(2**attempt)
            continue
        if response.status_code in (429, 500, 502, 503, 504) and attempt < 3:
            wait = retry_delay(response.headers.get("Retry-After"), attempt)
            time.sleep(max(wait, 15 * (attempt + 1) if response.status_code == 429 else 2))
            continue
        response.raise_for_status()
        return normalize(app, stream, response.json(), until, datetime.now(UTC))
    raise RuntimeError("Retry limit")


def streams_for(folder: Path) -> tuple[str, ...]:
    """The extended sample avoids querying both vote filters on already short pages."""
    if (folder / "recent.json").is_file():
        return FIRST_PAGES
    if not (folder / "adaptive.json").is_file():
        return STREAMS
    selected = list(FIRST_PAGES)
    for language in LANGUAGES:
        page = folder / f"{language}-recent.json"
        if page.is_file() and json.loads(page.read_bytes())["received"] == 100:
            selected.extend((language + "-down", language + "-up"))
    return tuple(s for s in STREAMS if s in selected)


def complete(folder: Path) -> bool:
    return folder.name.isdigit() and all(
        (folder / (s + ".json")).is_file() for s in streams_for(folder)
    )


def collect(
    out: Path,
    apps: list[int],
    *,
    until: int,
    pause: float,
    adaptive: bool = False,
    recent: bool = False,
    on_complete: Callable[[int], None] | None = None,
) -> None:
    if recent and adaptive:
        raise ValueError("Choose a single acquisition strategy")
    if not 0.8 <= pause <= 120 or not 0 < until <= time.time():
        raise ValueError("Capture interval or cutoff is out of range.")
    out.mkdir(mode=0o700, parents=True, exist_ok=True)
    with httpx.Client(
        headers={"User-Agent": "FunAtlas/0.4 (game design research)"},
        timeout=22,
        trust_env=False,
        follow_redirects=False,
    ) as client:
        for app in apps:
            folder = out / str(app)
            folder.mkdir(mode=0o700, exist_ok=True)
            marker = folder / ("recent.json" if recent else "adaptive.json")
            if (recent or adaptive) and not any(folder.iterdir()):
                write(marker, {"app": app, "until": until})
            if (recent or adaptive) and not marker.is_file():
                raise ValueError("Cannot switch the sampling strategy for an existing capture.")
            if marker.is_file() and json.loads(marker.read_bytes()) != {"app": app, "until": until}:
                raise ValueError("Capture marker changed.")
            for stream in STREAMS:
                if stream not in streams_for(folder):
                    continue
                target = folder / (stream + ".json")
                if target.exists():
                    old = json.loads(target.read_bytes())
                    if (old["app"], old["stream"], old["until"]) != (app, stream, until):
                        raise ValueError("Capture does not match the requested edition.")
                    continue
                try:
                    batch = get(client, app, stream, until, pause)
                except (httpx.HTTPError, ValueError, KeyError, TypeError) as exc:
                    status = (
                        exc.response.status_code if isinstance(exc, httpx.HTTPStatusError) else 0
                    )
                    print(app, stream, type(exc).__name__, status, flush=True)
                    if status in (401, 403, 429):
                        raise RuntimeError(
                            "Stop this source and respect its access limit."
                        ) from None
                    continue
                write(target, batch)
                print(app, stream, batch["received"], len(batch["records"]), flush=True)
            if on_complete and complete(folder):
                on_complete(app)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", required=True, action="store_true")
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--size", type=int, default=280)
    parser.add_argument("--also", nargs="*", type=int, default=[])
    parser.add_argument(
        "--tail",
        action="store_true",
        help="Sample only the remaining catalog. Add vote filters where the recent page filled up.",
    )
    parser.add_argument("--until", type=int, default=int(CUTOFF.timestamp()))
    parser.add_argument("--pause", type=float, default=1.0)
    args = parser.parse_args()
    os.umask(0o077)
    pack = current_pack()
    if not set(args.also) <= pack.catalog.keys():
        parser.error("Use catalog application IDs.")
    apps = list(dict.fromkeys(sample(pack, args.size) + args.also))
    if args.tail:
        excluded = set(apps)
        apps = [app for app in sample(pack, len(pack.catalog)) if app not in excluded]
    collect(args.out, apps, until=args.until, pause=args.pause, adaptive=args.tail)


if __name__ == "__main__":
    main()
