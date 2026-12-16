"""Build deterministic, disjoint queues of previously checked and unsampled review bodies."""

import argparse
import csv
import re
from collections import Counter, defaultdict
from pathlib import Path

from funatlas.studio.sources import Source, Span
from research.evidence_loop.editions import parent
from research.label_recovery.panel import PRIVATE, same_or_new
from scripts.studio.field.release import SENSITIVE
from scripts.studio.field.selection import clean_key

from .reading import Item
from .receipts import canonical, digest
from .restore import RAW, ROOT
from .run import read_lines, save

FRESH = ROOT / "raw" / "coverage.jsonl"
EXTENSION = ROOT / "raw" / "extension.jsonl"
FRAME = Path("docs/v05/passage-depth.tsv")
PARENT = "7d25f74ce942f4e6da9870030c17085c130d5f59d16e780a857ba5f20f2babfd"


def file_hash(path):
    from hashlib import file_digest

    with path.open("rb") as f:
        return file_digest(f, "sha256").hexdigest()


def excluded():
    documents = {r["source_sha256"] for r in read_lines(PRIVATE / "linkage.jsonl")}
    for sample, prefix, n in (("dev", "m", 20), ("prospective", "h", 30)):
        base = Path(".cache/v05") / sample / "accounts"
        for j in range(1, n + 1):
            import json

            rows = json.loads((base / f"{prefix}{j:02}" / "leads.json").read_bytes())
            documents.update(row["sha256"] for row in rows["pool"])
    return documents


def convert(raw, recycle):
    if recycle:
        r = raw["row"]
        n = r["note"]
        return {
            "key": raw["key"],
            "genre": raw["genre"],
            "title": raw["title"],
            "app": r["app"],
            "passage": raw["passage"],
            "source": r["source"],
            "span": n["span"],
            "sample": r["sample"],
            "statement": n["statement"],
            "prior_batch": raw["prior_batch"],
            "prior_verifier": raw["prior_verifier"],
            "reason": raw["reason"],
            "exclude": bool(raw["exclude"]),
        }
    return {
        k: raw[k]
        for k in (
            "key",
            "genre",
            "title",
            "app",
            "passage",
            "source",
            "span",
            "sample",
            "rank",
            "priority",
            "score",
        )
    }


def eligible(r, state, prior, seen):
    pack = state.pack
    app = r["app"]
    s = Source.model_validate(r["source"])
    span = Span.model_validate(r["span"])
    raw = r["passage"].encode()
    old = s.game
    legacy = (
        s.recommended is None
        and "prior_batch" in r
        and re.fullmatch(re.escape(old) + r"-(en|zh)[0-9]{2}", s.key)
    )
    if (
        pack.catalog[app].title != r["title"]
        or pack.genres[app] != r["genre"]
        or s.channel != "review"
        or not s.created
        or not s.updated
        or s.language not in ("english", "schinese")
        or old not in {f"g{app}", pack.games[app].key if app in pack.games else f"g{app}"}
        or (not legacy and s.key != f"{old}-r{s.sha256[:14]}")
        or r["key"] != f"{s.key}-{span.sha256[:10]}"
        or span.sha256 != digest(raw)
        or span.end > s.nbytes
        or span.end - span.start != len(raw)
        or (s.language == "english") != r["sample"].startswith("en-")
        or (not legacy and s.recommended != r["sample"].endswith("-up"))
    ):
        raise ValueError("Malformed source binding")
    if legacy:
        # A stream name cannot recover a missing review-level recommendation.
        return "legacy-no-polarity"
    if r.get("exclude") or s.sha256 in prior:
        return "earlier-study"
    if s.created != s.updated:
        return "edited"
    if s.created > state.original_cutoff.timestamp() or s.fetched < state.original_cutoff:
        return "time"
    if pack.catalog[app].status != "released":
        return "unreleased"
    if SENSITIVE.search(r["passage"]):
        return "screen"
    try:
        Item(r["key"], r["passage"], r.get("statement")).public_safe()
    except ValueError:
        return "screen"
    canonical_name = pack.games[app].key if app in pack.games else f"g{app}"
    pieces = (s.sha256, span.sha256, digest(clean_key(r["passage"]).encode()))
    if any(p in seen for p in pieces):
        return "duplicate"
    seen.update(pieces)
    if old != canonical_name:
        r["origin_key"] = r["key"]
        r["source"] = {
            **r["source"],
            "game": canonical_name,
            "key": f"{canonical_name}-r{s.sha256[:14]}",
        }
        r["key"] = f"{r['source']['key']}-{span.sha256[:10]}"
    return "eligible"


def priority(r, depth):
    return (depth[r["app"]], digest(("coverage-order/" + r["key"]).encode()))


def arrange(eligible, depth):
    number = Counter()
    eligible.sort(key=lambda r: priority(r, depth))
    for row in eligible:
        number[row["app"]] += 1
        row["rank"] = number[row["app"]]
    eligible.sort(key=lambda r: (r["rank"] + min(depth[r["app"]], 10), *priority(r, depth)))
    for i, r in enumerate(eligible):
        r["priority"] = i + 1


def create(kind):
    state = parent()
    if state.pack.revision != PARENT:
        raise ValueError("Select the checked parent")
    recover = kind == "recover"
    source = {"recover": RAW, "fresh": FRESH, "extension": EXTENSION}[kind]
    prior = excluded()
    seen = {s.sha256 for s in state.pack.sources.values()} | {
        n.span.sha256 for n in state.pack.notes.values()
    }
    seen.update(s.sha256 for s in state.pack.catalog.values())
    seen.update(p.span.sha256 for p in state.pack.proposals.values())
    if kind == "extension":
        for name in ("fresh", "recover"):
            for earlier in read_lines(ROOT / "private" / (name + ".jsonl")):
                seen.update(
                    (
                        earlier["source"]["sha256"],
                        earlier["span"]["sha256"],
                        digest(clean_key(earlier["passage"]).encode()),
                    )
                )
        for audit in read_lines(ROOT / "filter/mapping.jsonl"):
            seen.update(
                (audit["source"], audit["span"], digest(clean_key(audit["passage"]).encode()))
            )
    # The new selection excludes all previous draws. Recheck cross-stream duplicates at merge.
    with FRAME.open(encoding="utf-8") as f:
        depth = {int(r["app"]): int(r["retained_docs"]) for r in csv.DictReader(f, delimiter="\t")}
    dispositions = defaultdict(Counter)
    queue = []
    for raw in read_lines(source):
        row = convert(raw, recover)
        verdict = eligible(row, state, prior, seen)
        dispositions[row["genre"]][verdict] += 1
        if verdict == "eligible":
            row["starting"] = depth[row["app"]]
            queue.append(row)
    if recover:
        arrange(queue, depth)
    output = ROOT / "private" / (kind + ".jsonl")
    save(output, queue)
    record = {
        "parent": PARENT,
        "source": file_hash(source),
        "queue": file_hash(output),
        "games": len({r["app"] for r in queue}),
        "eligible": len(queue),
        "reasons": dict(dispositions),
        "zero_start": len({r["app"] for r in queue if r["starting"] == 0}),
        "distribution": dict(Counter(r["source"]["language"] for r in queue)),
    }
    same_or_new(ROOT / "private" / (kind + ".json"), canonical(record) + b"\n")
    print(record)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kind", choices=["recover", "fresh", "extension"])
    create(parser.parse_args().kind)
