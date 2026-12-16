"""Replay selected review sources offline before publishing a recovery batch."""

import json
import re
from collections import defaultdict

from funatlas.studio.reader import no_duplicates
from funatlas.studio.sources import Span
from scripts.studio.field import pagination_frame as pagination
from scripts.studio.field.capture import CUTOFF, LANGUAGES, MAX_BODY, STREAMS
from scripts.studio.field.coverage_draw import _sample
from scripts.studio.field.release import SENSITIVE
from scripts.studio.field.selection import clean_key, source_for, windows

from . import older_queue
from .reading import Item
from .receipts import canonical, digest


class _Mismatch(ValueError):
    """A fixed diagnostic that never contains an archive value."""


def _require(condition, message):
    if not condition:
        raise _Mismatch(message)


def _historical(row, record, stream, fetched, game):
    """Reconstruct the entire source from the first archived occurrence of this review."""
    source = source_for(game, record, fetched)
    body = record["text"].encode()
    span = Span.model_validate(row["span"])
    passage = row["passage"]
    prefix, mode = stream.split("-")
    sample = _sample(record)
    # The original stratified draw preserved the recent-page marker. New draws collapse it.
    if "prior_batch" in row and mode == "recent":
        sample = sample.replace("-", "-recent-")
    _require(
        source.channel == "review"
        and source.language == LANGUAGES[prefix]
        and (mode == "recent" or source.recommended == (mode == "up"))
        and type(source.early_access) is bool
        and type(record["created"]) is type(record["updated"]) is int
        and source.created == source.updated <= CUTOFF.timestamp()
        and source.fetched >= CUTOFF
        and source.nbytes <= MAX_BODY
        and b"\x00" not in body
        and canonical(row["source"]) == canonical(source.model_dump(mode="json"))
        and row["sample"] == sample,
        "Archived source metadata changed",
    )
    _require(
        span.check(body)
        and body[span.start : span.end] == passage.encode()
        and (len(body[: span.start].decode()), passage)
        in windows(record["text"], patch=False, chinese=source.language == "schinese"),
        "Invalid archived passage",
    )
    key = f"g{row['app']}-r{source.sha256[:14]}-{span.sha256[:10]}"
    if game != f"g{row['app']}" and "prior_batch" not in row:
        _require(row["origin_key"] == key, "Wrong original game alias")
    else:
        _require("origin_key" not in row, "Unexpected game alias")


def _archive(app, game, plan, pending):
    """Visit each review page once, applying the original within-game de-duplication."""
    folder = pagination.archive_path(app)
    identities, bodies = set(), set()
    for stream in STREAMS:
        if stream not in plan:
            continue
        expected = plan[stream]
        path = folder / f"{stream}.json"
        older_queue._check_target(path, private=True)
        page = json.loads(path.read_bytes(), object_pairs_hook=no_duplicates)
        _require(
            type(page["app"]) is type(page["until"]) is type(page["received"]) is int
            and page["app"] == app
            and page["stream"] == stream
            and page["until"] == int(CUTOFF.timestamp())
            and page["fetched"] == expected["fetched"]
            and page["rejected"] == expected["rejected"]
            and all(type(n) is int and n > 0 for n in page["rejected"].values())
            and page["received"] == expected["received"]
            and page["received"] == len(page["records"]) + sum(page["rejected"].values()),
            "Wrong historical page",
        )
        before = len(bodies)
        for record in page["records"]:
            identity, sha = record["dedup"], record["sha256"]
            if identity in identities or sha in bodies:
                continue
            identities.add(identity)
            bodies.add(sha)
            if sha in pending:
                _require(re.fullmatch("[0-9a-f]{64}", identity), "Invalid review identity")
                _historical(pending.pop(sha), record, stream, page["fetched"], game)
        _require(len(bodies) - before == expected["distinct"], "Historical review count changed")
    _require(not pending, "Missing historical source")


def _verify(rows):
    # Only the frozen public catalog is shared with older_queue. Each call rereads private pages.
    pack, _ = older_queue._replay_inputs()
    games = pagination._games()
    keys = set(pack.sources)
    seen = {s.sha256 for s in (*pack.sources.values(), *pack.catalog.values())}
    seen.update(n.span.sha256 for n in (*pack.notes.values(), *pack.proposals.values()))
    seen.update(p.source for p in pack.proposals.values())
    batches = defaultdict(dict)
    for row in rows:
        app = row["app"]
        _require(type(app) is int and app in games, "Unknown game")
        game = pack.games[app].key if app in pack.games else f"g{app}"
        source = row["source"]
        sha, span = source["sha256"], row["span"]["sha256"]
        _require(
            pack.catalog[app].status == "released"
            and row["title"] == pack.catalog[app].title
            and row["genre"] == pack.genres[app] == games[app]["genre"]
            and type(row["starting"]) is int
            and row["starting"] == games[app]["retained_docs"]
            and source["game"] == game
            and source["key"] == f"{game}-r{sha[:14]}"
            and row["key"] == f"{source['key']}-{span[:10]}"
            and row.get("exclude", False) is False,
            "Wrong game or review binding",
        )
        # A recycled claim is neither evidence for nor part of the original passage.
        Item(row["key"], row["passage"]).public_safe()
        _require(not SENSITIVE.search(row["passage"]), "Sensitive passage")
        pieces = (sha, span, digest(clean_key(row["passage"]).encode()))
        _require(
            source["key"] not in keys and seen.isdisjoint(pieces),
            "Repeated source or passage",
        )
        keys.add(source["key"])
        seen.update(pieces)
        if "locator" in row:
            older_queue.replay(row)
        else:
            batches[app, game][sha] = row
    if batches:
        plans = pagination._plans(games)
        for (app, game), pending in batches.items():
            _archive(app, game, plans[app], pending)


def verify_sources(rows: list[dict]) -> None:
    """Verify resolved queue rows without reading decisions or retaining any private text.

    The caller authenticates the input queues. All malformed, missing or changed sources
    fail closed, including parse errors that could otherwise print private review material.
    """
    try:
        if not isinstance(rows, list):
            raise TypeError
        if rows:
            _verify(rows)
    except _Mismatch:
        raise
    except (
        AttributeError,
        LookupError,
        OSError,
        OverflowError,
        RecursionError,
        TypeError,
        ValueError,
    ):
        raise ValueError("Review source verification failed") from None
