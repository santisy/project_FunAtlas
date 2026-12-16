"""Continue full recent-review pages in a separate private Steam capture."""

import argparse
import fcntl
import json
import os
import tempfile
import time
from collections import Counter
from contextlib import contextmanager
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path

import httpx

from funatlas.steam import ENDPOINT, ReviewQuery, retry_delay
from funatlas.studio.reader import no_duplicates

from .capture import CUTOFF, LANGUAGES, digest, normalize

ROOT = Path(".cache/v05-data/older")
LIMIT = int(CUTOFF.timestamp())
REVERSE = {lang: k + "-recent" for k, lang in LANGUAGES.items()}
FORMAT = "funatlas-steam-depth-1"
MAX_PAGES = 3
MAX_CALLS = 10_000


def folder(path):
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    s = path.stat()
    if path.resolve() != path.absolute() or s.st_uid != os.geteuid() or s.st_mode & 0o077:
        raise ValueError("Use a private, operator-owned capture path")
    return path


def encode(row):
    return (
        json.dumps(row, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)
        + "\n"
    ).encode()


def exclusive(path, raw):
    with tempfile.NamedTemporaryFile(dir=path.parent) as tmp:
        tmp.write(raw)
        tmp.flush()
        os.fsync(tmp.fileno())
        os.link(tmp.name, path)


def load(path):
    stat = path.stat()
    if path.is_symlink() or stat.st_uid != os.geteuid() or stat.st_mode & 0o077:
        raise ValueError("Untrusted private page")
    raw = path.read_bytes()
    data = json.loads(raw, object_pairs_hook=no_duplicates)
    if encode(data) != raw:
        raise ValueError("Unexpected source encoding")
    return data


def params(stream, cursor):
    if not 0 < stream.min_created <= LIMIT or stream.language not in REVERSE:
        raise ValueError("Invalid pagination origin")
    query = ReviewQuery(
        app_id=stream.app, language=stream.language, page_size=100, start=1, end=stream.min_created
    )
    return query.params(cursor)


def page_path(base, stream, n):
    return base / f"{stream.ordinal:05d}-{n}.json"


def normalized(stream, n, cursor, raw, fetched):
    """The date bound concerns creation only. Edits must still predate the frozen cutoff."""
    response = json.loads(raw, object_pairs_hook=no_duplicates)
    page = normalize(stream.app, REVERSE[stream.language], response, LIMIT, fetched)
    body = response["response"]
    following = body.get("cursor")
    if following is not None and (not isinstance(following, str) or len(following) > 8192):
        raise ValueError("Invalid continuation")
    times = [r["timestamp_created"] for r in body.get("reviews", [])]
    if any(type(t) is not int or t > stream.min_created or t <= 0 for t in times):
        raise ValueError("Steam returned a review outside the requested interval")
    if times != sorted(times, reverse=True):
        raise ValueError("Steam did not preserve recent ordering")
    meta = dict(
        format=FORMAT,
        parent=stream.page_sha256,
        page=n,
        through=stream.min_created,
        request=sha256(encode(params(stream, cursor))).hexdigest(),
        first=max(times, default=None),
        last=min(times, default=None),
        next=following or None,
    )
    # No author objects, profile identifiers, platform IDs, raw JSON or hardware.
    return {**page, "origin": meta}


def check(stream, n, cursor, previous, page):
    meta = page["origin"]
    received = page["received"]
    if (
        meta["format"] != FORMAT
        or meta["page"] != n
        or meta["parent"] != stream.page_sha256
        or meta["through"] != stream.min_created
        or meta["request"] != sha256(encode(params(stream, cursor))).hexdigest()
        or page["app"] != stream.app
        or page["stream"] != REVERSE[stream.language]
        or page["until"] != LIMIT
        or datetime.fromisoformat(page["fetched"]) < CUTOFF
        or not 0 <= received <= 100
        or received != len(page["records"]) + sum(page["rejected"].values())
    ):
        raise ValueError("Invalid Steam page binding")
    if received and not 0 < meta["last"] <= meta["first"] <= previous:
        raise ValueError("Non-monotonic continuation")
    if not received and (meta["last"] is not None or meta["first"] is not None):
        raise ValueError("Invalid empty page")
    keys = {
        "channel",
        "language",
        "created",
        "updated",
        "recommended",
        "early",
        "dedup",
        "sha256",
        "text",
    }
    for r in page["records"]:
        if (
            set(r) != keys
            or r["channel"] != "review"
            or r["language"] != stream.language
            or not meta["last"] <= r["created"] <= meta["first"]
            or not r["created"] <= r["updated"] <= LIMIT
            or digest(r["text"]) != r["sha256"]
            or len(r["dedup"]) != 64
            or type(r["recommended"]) is not bool
        ):
            raise ValueError("Invalid archived record")


def pages(base, stream, depth, read=None):
    cursor = "*"
    previous = stream.min_created
    seen = set()
    for n in range(1, depth + 1):
        path = page_path(base, stream, n)
        if path.exists():
            page = load(path)
        elif read:
            raw = read(params(stream, cursor))
            page = normalized(stream, n, cursor, raw, datetime.now(UTC))
            check(stream, n, cursor, previous, page)
            exclusive(path, encode(page))
        else:
            raise ValueError("Capture incomplete")
        check(stream, n, cursor, previous, page)
        yield page
        seen.add(cursor)
        previous = page["origin"]["last"]
        cursor = page["origin"]["next"]
        if page["received"] < 100 or not cursor:
            break
        if cursor in seen:
            raise ValueError("Repeated cursor on full review page")


@contextmanager
def requests(base, pause):
    if not 0.85 <= pause <= 120:
        raise ValueError("Use one paced reader")
    path = base / "attempts.log"
    if path.is_symlink():
        raise ValueError("Unsafe attempt counter")
    with (
        path.open("a+b") as log,
        httpx.Client(
            headers={"User-Agent": "FunAtlas/0.5 (game design research)"},
            trust_env=False,
            follow_redirects=False,
            timeout=22,
        ) as client,
    ):
        fcntl.flock(log, fcntl.LOCK_EX | fcntl.LOCK_NB)
        log.seek(0)
        calls = sum(1 for _ in log)

        def read(query):
            nonlocal calls
            for attempt in range(4):
                if calls >= MAX_CALLS:
                    raise RuntimeError("Steam capture request limit reached")
                time.sleep(pause)
                log.write(
                    encode({"request": sha256(encode(query)).hexdigest(), "at": time.time_ns()})
                )
                log.flush()
                os.fsync(log.fileno())
                calls += 1
                try:
                    result = client.get(ENDPOINT, params=query)
                except httpx.TransportError:
                    if attempt == 3:
                        raise RuntimeError("Steam transport unavailable") from None
                    time.sleep(2**attempt)
                    continue
                if result.status_code == 200:
                    return result.content
                if result.status_code in {429, 500, 502, 503, 504} and attempt < 3:
                    delay = retry_delay(result.headers.get("retry-after"), attempt)
                    time.sleep(max(delay, 30 * (attempt + 1) if result.status_code == 429 else 2))
                    continue
                raise RuntimeError(f"Steam returned HTTP {result.status_code}")
            raise RuntimeError("Steam retry limit")

        yield read


def collect(base, streams, depth, read=None):
    tally = Counter()
    if not 1 <= depth <= MAX_PAGES:
        raise ValueError("Unexpected pagination depth")
    for stream in streams:
        start = tally["pages"]
        for page in pages(base, stream, depth, read):
            tally.update(pages=1, received=page["received"], valid=len(page["records"]))
        tally.update(streams=1, exhausted_before_limit=int(tally["pages"] - start < depth))
        if tally["streams"] % 50 == 0:
            print(dict(tally), flush=True)
    return tally


def main():
    from .pagination_frame import frame

    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--live", action="store_true")
    cli.add_argument("--through", type=int)
    cli.add_argument("--depth", type=int, choices=range(1, MAX_PAGES + 1), default=MAX_PAGES)
    cli.add_argument("--pause", type=float, default=1.0)
    a = cli.parse_args()
    os.umask(0o077)
    streams = frame()
    if a.through is not None and not 1 <= a.through <= len(streams):
        cli.error("Select a prefix of the capture frame")
    selected = streams[: a.through]
    if a.live:
        with requests(folder(ROOT), a.pause) as get:
            print(dict(collect(ROOT, selected, a.depth, get)))
    else:
        print(dict(collect(ROOT, selected, a.depth)))


if __name__ == "__main__":
    main()
