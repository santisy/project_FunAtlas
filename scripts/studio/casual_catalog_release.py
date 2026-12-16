"""Build disjoint candidate and screened catalogs without publishing Steam text."""

import csv
import json
import re
from collections import Counter
from collections.abc import Iterable
from datetime import datetime
from pathlib import Path

from funatlas.studio.catalog import Listing

from .casual_catalog_api import encode, write
from .casual_catalog_rules import (
    ANCHORS,
    CASUAL,
    english,
    family,
    listing,
    match_genre,
    safe_title,
    valid,
)
from .discover import text_of

CAP = 1244


def read_screen(path: Path) -> dict[int, str]:
    """Each inclusion is a human-readable judgment, tied to a verified AppID."""
    selected = {}
    with path.open("r", encoding="utf-8", newline="") as f:
        rows = csv.DictReader(f, delimiter="\t")
        if rows.fieldnames != ["app", "genre", "loop", "reason"]:
            raise ValueError("Expected app, genre, loop and reason columns")
        for row in rows:
            app = int(row["app"])
            if app <= 0 or app in selected or row["genre"] not in ANCHORS:
                raise ValueError(f"Invalid or duplicate screened game {app}")
            if not re.fullmatch("[a-z]+", row["loop"]) or len(row["reason"].strip()) < 16:
                raise ValueError(f"Missing play loop for {app}")
            selected[app] = row["genre"]
    if not selected:
        raise ValueError("Empty screening ledger")
    return selected


def level(genre: str, row: Listing) -> tuple[int, int, int]:
    """Prefer more prominent tags then review volume within each tier."""
    rank = min(i for i, t in enumerate(row.tags) if t in ANCHORS[genre])
    return rank // 4, -(row.reviews or 0), row.app


def assemble(
    pages: Iterable[dict], prior: dict[int, Listing], screened: dict[int, str], cap: int = CAP
) -> tuple[list[dict], list[dict], Counter]:
    """Reject stale judgments rather than silently dropping or reassigning them."""
    if not 1 <= cap <= CAP or any(n > cap for n in Counter(screened.values()).values()):
        raise ValueError("Invalid genre cap")
    eligible = {}
    seen = set()
    previous = set(prior)
    skip = Counter()
    for page in pages:
        fetched = datetime.fromisoformat(page["fetched"])
        if fetched.tzinfo is None or fetched.utcoffset().total_seconds() != 0:
            raise ValueError("Expected UTC metadata timestamp")
        for item in page["rows"]:
            app = item["id"]
            if app in seen:
                raise ValueError(f"Duplicate metadata row {app}")
            seen.add(app)
            reason = valid(item, previous)
            if reason:
                skip[reason] += 1
                continue
            if not safe_title(item["name"]):
                skip["display_title"] += 1
                continue
            body = text_of(item)
            if not english(body):
                skip["english"] += 1
                continue
            genre = match_genre(item, body)
            if not genre:
                skip["eligibility"] += 1
                continue
            row = listing(item)
            if (row.release or 0) > fetched.timestamp():
                raise ValueError(f"Future release {app}")
            eligible[app] = (genre, page["fetched"], row)
    for app, genre in screened.items():
        if app not in eligible or eligible[app][0] != genre:
            raise ValueError(f"Rescreen {app} before publication")
    ordered = sorted(
        (a for a in eligible if a not in screened),
        key=lambda a: level(eligible[a][0], eligible[a][2]),
    )
    families = {family(row.title) for row in prior.values() if row.title}
    deep = []
    broad = []
    counts = Counter()
    for app in [*screened, *ordered]:
        genre, fetched, row = eligible[app]
        key = family(row.title)
        if key in families:
            if app in screened:
                raise ValueError(f"Screened series collision {app}")
            skip["family"] += 1
            continue
        if counts[genre] >= cap:
            skip["cap"] += 1
            continue
        families.add(key)
        counts[genre] += 1
        entry = dict(genre=genre, fetched=fetched, row=row.model_dump(mode="json"))
        broad.append(entry)
        if app in screened:
            deep.append(entry)
    return broad, deep, skip


def facets(tag_response: dict) -> dict[str, str]:
    tags = {row["tagid"]: row["name"] for row in tag_response["tags"]}
    keys = CASUAL.union(*ANCHORS.values())
    return {str(t): tags[t] for t in sorted(keys)}


def export(root: Path, broad: list[dict], deep: list[dict], tags: dict[str, str]) -> None:
    if not broad:
        raise ValueError("No eligible games")
    root.mkdir(parents=True, exist_ok=True)
    for name, rows in (("candidates", broad), ("catalog", deep)):
        if rows:
            write(root / f"{name}.jsonl", b"".join(encode(row) + b"\n" for row in rows))
    write(root / "facets.json", (json.dumps(tags, indent=2, ensure_ascii=False) + "\n").encode())
