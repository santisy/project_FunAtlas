"""Freeze one first-person priority passage per title, with a separate confirmation cohort."""

from collections import Counter
from pathlib import Path

from research.label_recovery.panel import check
from scripts.studio.field.decision_ledger import Ledger

from . import (
    breadth,
    expansion,
    inventory,
    player_action,
    review_census,
    transport,
    work,
)
from .claim_report import AUDITS
from .decision_pass import PRIVATE
from .queue import file_hash
from .receipts import Cache, canonical, digest
from .run import read_lines, save
from .verified_account import read_screened

PLAN = Path(__file__).with_name("episode-plan.md")
DRAW = AUDITS / "episode-draw.json"
SIZES = {"development": 384, "confirmation": 1152}


def rank(role, identity):
    return digest(f"FunAtlas/player-episode/v1/{role}/{identity}".encode())


def choose(population, selected, read=inventory.resolve):
    excluded = {r["document"] for _, _, r in selected.values()}
    games = {}
    counts = Counter()
    for r in population:
        check(r["route"] == "prioritize" and r["cohort"] == "candidate", "Nonpriority input")
        if r["pool"] not in ("fresh", "extension") or r["document"] in excluded:
            continue
        group = player_action.stratum(read(r)["passage"])
        if group == "other":
            continue
        counts[group] += 1
        value = rank("document", r["document"])
        previous = games.get(r["app"])
        if previous is None or value < previous[0]:
            games[r["app"]] = (value, r, group)
    order = sorted(games, key=lambda a: (rank("title", a), a))
    check(len(order) >= sum(SIZES.values()), "Too few distinct titles")
    result = {}
    start = 0
    for part, size in SIZES.items():
        result[part] = [games[a][1:] for a in order[start : start + size]]
        start += size
    return result, dict(games=len(games), rows=dict(counts))


def path(part):
    check(part in SIZES, "Unknown episode cohort")
    return PRIVATE / f"episode-{part}-draw.jsonl"


def counts(rows):
    return dict(
        n=len(rows),
        games=len({r["app"] for r in rows}),
        writers=dict(Counter(r["baseline"] for r in rows)),
        languages=dict(Counter(r["language"] for r in rows)),
        cues=dict(Counter(r["stratum"] for r in rows)),
        pools=dict(Counter(r["pool"] for r in rows)),
        digest=digest(canonical(rows)),
    )


def proof():
    return dict(
        policy=file_hash(PLAN),
        code=file_hash(Path(__file__)),
        population=file_hash(expansion.PUBLIC / "coverage.json"),
        excluded=file_hash(player_action.SEAL),
        method=work.method(),
    )


def build(*, write=False):
    selected, _, _ = player_action.draw()
    sources, originals, binding = breadth.fetch("coverage", (("priority", 0, None),), replay=False)
    old = {r["key"]: r for r in originals}
    chosen, stats = choose(sources, selected)
    ledger = transport.ReservedDecision(Ledger())
    cache = transport.ReservedFlash(Cache())
    cohorts = {}
    for part, items in chosen.items():
        rows = []
        for ref, category in items:
            result = old[ref["item"]]
            check(
                transport.assess(ledger, None, cache, ref) == result, "Incorrect original decision"
            )
            rows.append(
                dict(
                    item=ref["item"],
                    app=ref["app"],
                    document=ref["document"],
                    pool=ref["pool"],
                    language=ref["language"],
                    stratum=category,
                    baseline=result.get("proposal", {}).get("mode", "none"),
                    identity=digest(canonical(expansion.identity(ref))),
                    original=digest(canonical(result)),
                )
            )
        target = path(part)
        work.check_file(target)
        check(write or target.exists(), "Missing episode cohort")
        save(target, rows)
        cohorts[part] = counts(rows)
    manifest = dict(**proof(), sources=digest(canonical(binding)), available=stats, cohorts=cohorts)
    review_census.freeze(DRAW, canonical(manifest) + b"\n", write)
    return manifest


def inputs(part):
    from .index_report import read_json

    check(part in SIZES, "Unknown episode cohort")
    manifest = read_json(DRAW)
    check(all(manifest[k] == v for k, v in proof().items()), "Modified episode methods")
    ledger = Ledger()
    games = set()
    tasks = []
    with inventory.inventory() as db:
        for name, size in SIZES.items():
            work.check_file(path(name))
            rows = list(read_lines(path(name)))
            check(
                counts(rows) == manifest["cohorts"][name]
                and len(rows) == size == len({r["app"] for r in rows})
                and not games.intersection(r["app"] for r in rows),
                "Changed or overlapping episode draws",
            )
            games.update(r["app"] for r in rows)
            if name != part:
                continue
            for row in rows:
                ref = db.execute("SELECT * FROM inputs WHERE item=?", (row["item"],)).fetchone()
                check(
                    ref is not None
                    and row["identity"] == digest(canonical(expansion.identity(ref)))
                    and ref["pool"] in ("fresh", "extension")
                    and ref["route"] == "prioritize"
                    and all(
                        ref[k] == row[k] for k in ("app", "item", "pool", "language", "document")
                    ),
                    "Changed episode source",
                )
                item = read_screened(ledger, ref)
                check(
                    row["stratum"] == player_action.stratum(item.passage) != "other", "Changed cue"
                )
                tasks.append((item, row))
    return tasks


if __name__ == "__main__":
    import argparse

    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--write", action="store_true")
    args = cli.parse_args()
    print(build(write=args.write)["cohorts"])
