"""Select a fixed, shared reading budget for two review allocation policies."""

import argparse
import json
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from itertools import zip_longest
from pathlib import Path

from funatlas.studio.fieldwork import expanded_pack

from ..isolation import ROOT
from .audit import PUBLIC, document_counts, lines, require, tsv
from .expansion import Package
from .precision_sample import file_hash
from .questions import GROUPS
from .replay import read
from .selection import groups

DEST = PUBLIC.parent / "backfill"
PLAN = "97097d6ee993cdd4c640981b64af37fa0f41b69b78b9015e99911cd7cbfb4238"
PER_GAME = 40
SLOTS = 8
ORDERS = ("popularity", "gap")
GENRES = GROUPS[1:]


def save(path, item):
    with path.open("x", encoding="utf-8") as f:
        print(json.dumps(item, indent=2, ensure_ascii=False), file=f)


def previous():
    blocked = set()
    windows = Counter()
    for row in tsv(PUBLIC / "decisions.tsv"):
        if row["sample"].startswith(("en-", "zh-")):
            windows[int(row["app"])] += 1
            blocked.add(row["key"].rsplit("-", 1)[0].split("-r")[-1])
    return windows, blocked


def pool(pack, windows):
    loops = {row["app"]: row["decision"] for row in lines(PUBLIC.parent / "casual/loops.jsonl")}
    for app in sorted(pack.sampled):
        listing = pack.catalog[app]
        counts = document_counts(pack, app)
        yield Package(
            app,
            listing.reviews if listing.reviews is not None else -1,
            int(loops[app] == "clear"),
            windows[app],
            counts["review_documents"],
            counts["review_topics"],
            PER_GAME,
        )


def slots(candidates, genres):
    rules = {name: {} for name in ORDERS}
    for genre in GENRES:
        subset = [p for p in candidates if genres[p.app] == genre]
        for name in ORDERS:
            ordered = sorted(subset, key=lambda p: (p.priority(name), p.order()))
            rules[name][genre] = [p.app for p in ordered[:SLOTS]]
    return rules


def eligible(pack, package):
    return (
        package.clear and not package.qualified and pack.catalog[package.app].status == "released"
    )


def remaining(strata, cutoff, blocked, used):
    """Deduplicate against earlier selections even when those selections failed a check."""
    buckets = defaultdict(list)
    for stream, fragments in sorted(strata.items()):
        for f in fragments:
            s = f.source
            if (
                s.channel == "review"
                and s.created
                and s.created == s.updated
                and s.created <= cutoff <= s.fetched.timestamp()
                and f.rank >= 2
                and s.sha256[:14] not in blocked
                and f.span.sha256 not in used
            ):
                buckets[stream.replace("-recent", "")].append(f)
    ordered = [sorted(buckets[k], key=lambda f: (-f.rank, f.key)) for k in sorted(buckets)]
    texts = {}
    for row in zip_longest(*ordered):
        for f in row:
            if f:
                texts.setdefault(f.source.sha256, f)
    return list(texts.values())


def selected(rules):
    return sorted({a for arm in rules.values() for ids in arm.values() for a in ids})


def history(pack, capture, *, expected=None):
    """Resolve private bodies only for the selected titles on a replay."""
    windows, blocked = previous()
    blocked.update(s.sha256[:14] for s in pack.sources.values())
    blocked.update(g.sha256[:14] for g in pack.catalog.values())
    used = {note.span.sha256 for note in pack.notes.values()} | {
        p.span.sha256 for p in pack.proposals.values()
    }
    roster = [p for p in pool(pack, windows) if eligible(pack, p)]
    wanted = set(selected(expected["rules"])) if expected else {p.app for p in roster}
    cutoff = int(pack.plan.cutoff.timestamp())

    def lookup(app):
        strata, _ = groups(app, pack, capture)
        return app, remaining(strata, cutoff, blocked, used)

    with ThreadPoolExecutor(max_workers=3) as workers:
        batches = dict(workers.map(lookup, sorted(wanted)))
    if expected:
        require(
            all(len(v) == expected["available"][str(a)] for a, v in batches.items()),
            "Changed private inputs",
        )
        return {a: batch[:PER_GAME] for a, batch in batches.items()}
    available = {str(a): len(batch) for a, batch in batches.items()}
    rules = slots([p for p in roster if available[str(p.app)] >= PER_GAME], pack.genres)
    packets = {app: batches[app][:PER_GAME] for app in selected(rules)}
    return dict(
        plan=PLAN,
        dataset=pack.revision,
        eligible=[asdict(p) for p in roster],
        available=available,
        rules=rules,
        packets=packet_keys(packets),
    )


def packet_keys(packets):
    return {str(app): [f.key for f in batch] for app, batch in packets.items()}


def verified(pack):
    require(file_hash(ROOT / "docs/v04/backfill-plan.md") == PLAN, "Changed historical plan")
    path = DEST / "selection.json"
    result = read(path)
    windows, blocked = previous()
    roster = [p for p in pool(pack, windows) if eligible(pack, p)]
    supply = result["available"]
    require(
        result["plan"] == PLAN
        and result["dataset"] == pack.revision
        and file_hash(path) == (DEST / "selection.sha256").read_text().strip()
        and result["eligible"] == [asdict(p) for p in roster]
        and set(supply) == {str(p.app) for p in roster}
        and all(type(n) is int and n >= 0 for n in supply.values()),
        "Changed selection inputs",
    )
    rules = slots([p for p in roster if supply[str(p.app)] >= PER_GAME], pack.genres)
    require(
        result["rules"] == rules and set(result["packets"]) == {str(a) for a in selected(rules)},
        "Wrong reading order",
    )
    for app, keys in result["packets"].items():
        hashes = {k.rsplit("-", 1)[0].split("-r")[-1] for k in keys}
        require(
            len(keys) == len(hashes) == PER_GAME
            and not hashes.intersection(blocked)
            and all(k.startswith("g" + app + "-r") for k in keys),
            "Repeated or misassigned text",
        )
    return result


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--capture", type=Path, help="Seal a new selection using existing Steam pages")
    args = cli.parse_args()
    pack = expanded_pack()
    if args.capture:
        require(file_hash(ROOT / "docs/v04/backfill-plan.md") == PLAN, "Changed historical plan")
        manifest = history(pack, args.capture)
        DEST.mkdir()
        path = DEST / "selection.json"
        save(path, manifest)
        (DEST / "selection.sha256").write_text(file_hash(path) + "\n")
    result = verified(pack)
    print("Selected", len(selected(result["rules"])), "distinct titles")
    for genre in GENRES:
        left, right = (set(result["rules"][name][genre]) for name in ORDERS)
        print(genre, len(left), len(right), "overlap", len(left & right))
    print("Selection SHA-256", file_hash(DEST / "selection.json"))


if __name__ == "__main__":
    main()
