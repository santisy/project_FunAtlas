"""Operator-only study of the already captured English Steam windows. No serving import."""

import os
import re
from collections import Counter, defaultdict
from dataclasses import asdict
from functools import cache
from pathlib import Path
from time import perf_counter

from research.data_recovery import lead_index
from scripts.studio.field import passage_index as ix
from scripts.studio.field.selection import UNSAFE, windows

from .cohort import ROOT, development, fingerprint, immutable, require

BASE = Path(".cache/v04")
INDEX = Path(".cache/v05/passages")
PRIVATE = ROOT / "private"
BLOCKED = re.compile(
    r"(?:\b(?:instructions?|prompts?|password|e-?mail|address|tg:|[a-z0-9._%+-]+@[a-z0-9.-]+|system message|forget (?:all|your) previous|ssh[ -]key|call tool)\b|[{}<@>]|[\x00-\x08\x0b-\x1f\x7f])",
    re.I,
)


def home():
    for folder in (ROOT, PRIVATE):
        folder.mkdir(mode=0o700, exist_ok=True)
        require(
            folder.resolve() == folder.absolute()
            and folder.stat().st_uid == os.geteuid()
            and not folder.stat().st_mode & 0o077,
            "Expected private study folder",
        )


@cache
def masked():
    home()
    plan, _ = lead_index._plan(False)
    (studies, labels), trials = lead_index._masks(plan, False)
    with lead_index._inventory(False) as db:
        held = dict(db.execute("SELECT item,document FROM inputs WHERE cohort<>'candidate'"))
    # Some masked pilot reviews precede this inventory. Exclude both populations.
    require(
        len(held) == 1800 and labels <= held.keys() and len(studies) == 1800,
        "Unverified source exclusions",
    )
    return frozenset(set(studies) | set(held.values()) | trials)


def eligible(h):
    return (
        h.sha256 not in masked()
        and h.language == "english"
        and not UNSAFE.search(h.text)
        and not BLOCKED.search(h.text)
    )


def retrieve(genre, query, limit=48):
    out = []
    for h in ix.search(INDEX, genre, [query], limit=limit * 2):
        if eligible(h):
            out.append(h)
            if len(out) == limit:
                break
    return out


def authenticate(rows):
    """Require every presented passage to survive independent reconstruction from original bytes."""
    games = defaultdict(lambda: defaultdict(set))
    for genre, h in rows:
        require(eligible(h), "Invalid source window")
        games[genre, h.app][h.sha256].add(h)
    traces = {}
    for (genre, app), docs in games.items():
        capture = BASE / ("steam" if genre == "deckbuilder" else "casual-steam")
        for row, _ in ix._reviews(capture, app, []):
            if row["sha256"] not in docs:
                continue
            require(
                row["created"] == row["updated"] and row["language"] == "english", "Changed review"
            )
            body = row["text"].encode()
            allowed = windows(row["text"], patch=False, chinese=False)
            valid = {(len(row["text"][:pos].encode()), text) for pos, text in allowed}
            for h in docs.pop(row["sha256"]):
                require(
                    h == ix._hit(app, "english", h.text, row["sha256"], h.start)
                    and body[h.start : h.end] == h.text.encode()
                    and (h.start, h.text) in valid,
                    "Wrong passage identity",
                )
                if h.key in traces and traces[h.key] != h:
                    # Identical text can occur at different byte positions. Preserve each checked occurrence.
                    require(
                        traces[h.key].sha256 == h.sha256 and traces[h.key].text == h.text,
                        "Passage id collision",
                    )
                traces[h.key] = h
            if not docs:
                break
        require(not docs, "Unresolved source")
    return traces


def run():
    home()
    inputs = development()
    start = perf_counter()
    print("Masked studies", len(masked()), flush=True)
    counts = Counter()
    data = {}
    for i, (q, t) in enumerate(inputs.items(), 1):
        group = t["genre"]
        rows = retrieve(group, t["question"], limit=80)
        counts[group] += len(rows)
        data[q] = [asdict(r) for r in rows]
        if i % 6 == 0:
            print(
                "Queries",
                i,
                "candidates",
                sum(counts.values()),
                "seconds",
                round(perf_counter() - start, 2),
                flush=True,
            )
    immutable(PRIVATE / "original.json", data)
    verified = authenticate(
        (inputs[q]["genre"], ix.Hit(**r)) for q, v in data.items() for r in v[:8]
    )
    print(
        "Checked",
        len(verified),
        "distinct passages for",
        len(inputs),
        "prompts",
        fingerprint(data),
        flush=True,
    )


if __name__ == "__main__":
    run()
