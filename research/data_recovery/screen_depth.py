"""Count Steam routing coverage by replaying private queues and Decision receipts offline."""

import argparse
import csv
import io
import json
import os
import re
import sqlite3
from collections import Counter, defaultdict
from hashlib import sha256
from itertools import groupby
from pathlib import Path
from statistics import median

from funatlas.studio.reader import no_duplicates
from scripts.studio.field import decision_ledger as ledger
from scripts.studio.field import decision_screen as screen
from scripts.studio.field import older_capture as capture
from scripts.studio.field import pagination_frame as pagination
from scripts.studio.field.passage_report import require

from . import inventory, older_queue, routing
from .queue import PARENT, file_hash
from .receipts import digest

PUBLIC = pagination.DEST / "screen-depth.json"
BATCH = 1024
ROUTES = ("priority", "retain", "defer", "audit", "hold")
PENDING = ("missing", "outstanding", "failed")
MIX = ("english", "schinese", "recommended", "not_recommended")
FIELDS = (
    "documents",
    "scored",
    "pending",
    *ROUTES,
    "tokens",
    *MIX,
    *("priority_" + k for k in MIX),
    "unjoined",
    *PENDING,
)
BANDS = {"0": 0, "1": 1, "2-4": 2, "5-9": 5, "10-19": 10, "20-49": 20, "50-99": 50, "100+": 100}
# First columns match inventory.input_rows. Leave the provider names intact for receipt().
QUERY = """
SELECT i.pool, i.ordinal, i.offset, i.size, i.checksum AS source_checksum, i.item,
       i.app, i.genre, i.language, i.sample, i.document, i.span, i.depth, i.rank,
       i.cohort, i.request, i.response, i.route, i.useful, i.noise, i.tokens,
       c.id AS call_id, c.digest, c.status, c.units, c.content, c.checksum, c.elapsed_ms
FROM inputs i LEFT JOIN provider.calls c ON i.request=c.digest
WHERE i.pool=? AND i.ordinal BETWEEN ? AND ?
ORDER BY i.ordinal, c.id
"""


def _load(path):
    return json.loads(path.read_bytes(), object_pairs_hook=no_duplicates)


def _plans(include_older):
    """Check already frozen policies and queues without invoking a seal writer."""
    path = inventory.MANIFEST
    original = _load(path)
    thresholds = inventory.PUBLIC / "thresholds.json"
    screen_policy = inventory.PUBLIC / "policy.json"
    rules, policy = _load(thresholds), _load(screen_policy)
    require(
        file_hash(path) == older_queue.INVENTORY_SHA256
        and original["routing"] == file_hash(thresholds)
        and rules["rule"] == file_hash(Path(routing.__file__))
        and rules["screen"] == file_hash(screen_policy)
        and policy["files"]["decision_screen.py"] == file_hash(Path(screen.__file__))
        and policy["model"] == screen.MODEL
        and original["queues"].keys() == set(inventory.SOURCES),
        "Changed original inventory or screening policy",
    )
    plans = {False: original}
    if include_older:
        extension = _load(inventory.OLDER_MANIFEST)
        queue = extension["queues"]["older"]
        require(
            extension["queues"].keys() == {"older"}
            and extension["routing"] == original["routing"]
            and queue == _load(older_queue.PUBLIC)
            and queue["format"] == "funatlas-older-queue-1"
            and queue["through"] == queue["streams"] == older_queue.TOTAL
            and queue["inventory_sha256"] == older_queue.INVENTORY_SHA256
            and queue["frame_sha256"] == pagination.FRAME_SHA256
            and queue["tsv_sha256"] == file_hash(older_queue.PUBLIC.with_suffix(".tsv")),
            "Incomplete or changed historical inventory",
        )
        plans[True] = extension
    return plans


def _controls(plan):
    for path, name in (
        (inventory.LOCAL / "mapping.jsonl", "study"),
        (inventory.PRIVATE / "confirm.jsonl", "confirmation"),
        (inventory.PRIVATE / "relabel-draw.jsonl", "relabel"),
    ):
        ledger.check_path(path)
        require(file_hash(path) == plan[name], "Changed study mask")
    return inventory.controls()


def _rows(db, pool, info, controls):
    path = inventory.data_path(pool)
    ledger.check_path(path)
    require(
        info["parent"] == PARENT and file_hash(path) == info["queue"],
        "Wrong parent or changed queue",
    )
    source = inventory.input_rows(pool, path, *controls)
    for start in range(1, info["eligible"] + 1, BATCH):
        # Finish each indexed read before parsing any responses or private text.
        batch = db.execute(QUERY, (pool, start, start + BATCH - 1)).fetchall()
        for _, attempts in groupby(batch, key=lambda r: r["ordinal"]):
            rows = list(attempts)
            row = rows[-1]
            expected = next(source, None)
            require(
                expected and row[: len(expected)] == expected,
                "Inventory differs from sealed input or screen request",
            )
            yield row, _decision(rows)
    require(next(source, None) is None, "Missing inventory input")


def _decision(attempts):
    """Only HTTP errors can precede a retry. Validate even an as-yet unjoined reply."""
    indexed = ("response", "route", "useful", "noise", "tokens")
    result = None
    status = None
    for row in attempts:
        require(status is None or status.startswith("http-"), "Invalid Decision retry")
        status = row["status"]
        if row["call_id"] is None:
            route = "missing"
            continue
        require(
            row["digest"] == row["request"]
            and (
                row["elapsed_ms"] is None
                if status == "pending"
                else type(row["elapsed_ms"]) is int and row["elapsed_ms"] >= 0
            ),
            "Invalid Decision call",
        )
        if status == "ok":
            action, p = screen.parse(ledger.receipt(row))
            route = routing.scheduling(dict(action=action, probabilities=p, request=row["request"]))
            result = (row["checksum"], route, p and p["useful"], p and p["noise"], row["units"])
            if route == "prioritize":
                route = "priority"
        else:
            raw = row["content"]
            require(
                (
                    status in {"invalid", "unsettled", "pending"}
                    or re.fullmatch(r"http-[1-5]\d\d", status)
                )
                and row["units"] == ledger.MAX_INPUT
                and (status == "invalid" or raw is None)
                and row["checksum"] == (digest(raw) if raw else None),
                "Invalid Decision reservation",
            )
            route = "outstanding" if status == "pending" else "failed"
    stored = tuple(row[k] for k in indexed)
    joined = any(v is not None for v in stored)
    require(not joined or stored == result, "Stored screen decision disagrees with receipt")
    return route, row["units"] if result else 0, result is not None and not joined


def _count(counts, row, decision):
    route, tokens, unjoined = decision
    language, sample = row["language"], row["sample"]
    require(
        language in pagination.LANGUAGES
        and re.fullmatch(pagination.LANGUAGES[language] + r"-(recent-)?(up|down)", sample),
        "Unknown language or recommendation",
    )
    vote = "recommended" if sample.endswith("-up") else "not_recommended"
    counts["documents"] += 1
    counts["pending" if route in PENDING else "scored"] += 1
    counts[route] += 1
    counts["tokens"] += tokens
    counts["unjoined"] += unjoined
    counts[language] += 1
    counts[vote] += 1
    if route == "priority":
        counts["priority_" + language] += 1
        counts["priority_" + vote] += 1


def _collect(games, plans):
    pools, cohorts = {}, defaultdict(Counter)
    seen = set()
    receipts = sha256()
    ledger.check_path(ledger.LEDGER)
    initial = ledger.LEDGER.stat()
    for older, plan in plans.items():
        controls = ({}, set()) if older else _controls(plan)
        ledger.check_path(inventory.OLDER_DB if older else inventory.DB)
        with inventory.inventory(older=older) as db:
            db.execute("PRAGMA query_only=ON")
            db.execute("PRAGMA trusted_schema=OFF")
            db.execute(
                "ATTACH DATABASE ? AS provider", (ledger.LEDGER.absolute().as_uri() + "?mode=ro",)
            )
            account = db.execute("SELECT version,cap FROM provider.account WHERE id=1").fetchone()
            require(
                account and tuple(account) == (ledger.VERSION, ledger.LIMIT),
                "Wrong Decision account",
            )
            require(
                dict(db.execute("SELECT pool,count(*) FROM inputs GROUP BY pool"))
                == {p: info["eligible"] for p, info in plan["queues"].items()},
                "Incomplete inventory",
            )
            titles, mask = set(), Counter()
            for pool in ("older",) if older else inventory.SOURCES:
                info = plan["queues"][pool]
                counts = pools[pool] = defaultdict(Counter)
                for row, decision in _rows(db, pool, info, controls):
                    app = row["app"]
                    require(
                        app in games
                        and row["genre"] == games[app]["genre"]
                        and row["depth"] == games[app]["retained_docs"],
                        "Unknown title or changed parent depth",
                    )
                    doc, span = bytes.fromhex(row["document"]), bytes.fromhex(row["span"])
                    require(doc not in seen and span not in seen, "Repeated document or passage")
                    seen.update((doc, span))
                    if row["status"] == "ok":
                        receipts.update(bytes.fromhex(row["request"]))
                        receipts.update(bytes.fromhex(row["checksum"]))
                    _count(counts[app], row, decision)
                    _count(cohorts[row["cohort"]], row, decision)
                    mask[row["cohort"]] += 1
                titles.update(counts)
                require(
                    sum(c["documents"] for c in counts.values()) == info["eligible"]
                    and len(counts) == info["games"]
                    and sum(games[a]["retained_docs"] == 0 for a in counts) == info["zero_start"],
                    "Pool totals disagree with the queue",
                )
                require(
                    all(
                        sum(c[lang] for c in counts.values()) == info["distribution"].get(lang, 0)
                        for lang in pagination.LANGUAGES
                    ),
                    "Language counts disagree with the queue",
                )
            require(
                dict(mask) == plan["cohorts"]
                and len(titles) == plan["titles"]
                and sum(games[a]["retained_docs"] == 0 for a in titles) == plan["zero_start"],
                "Inventory totals changed",
            )
    require(os.path.samestat(initial, ledger.LEDGER.stat()), "Decision ledger replaced")
    return pools, cohorts, receipts.hexdigest()


def _distribution(values):
    counts = Counter(next(k for k in reversed(BANDS) if v >= BANDS[k]) for v in values)
    return dict(median=median(values), maximum=max(values), bands={k: counts[k] for k in BANDS})


def _group(rows):
    counts = {k: sum(r[k] for r in rows) for k in FIELDS}
    require(
        counts["documents"]
        == counts["pending"] + counts["scored"]
        == counts["english"] + counts["schinese"]
        == counts["recommended"] + counts["not_recommended"]
        and counts["scored"] == sum(counts[k] for k in ROUTES)
        and counts["pending"] == sum(counts[k] for k in PENDING)
        and counts["priority"]
        == counts["priority_english"] + counts["priority_schinese"]
        == counts["priority_recommended"] + counts["priority_not_recommended"],
        "Unreconciled routing counts",
    )
    group = dict(
        games=len(rows),
        games_with_documents=sum(bool(r["documents"]) for r in rows),
        games_with_scores=sum(bool(r["scored"]) for r in rows),
        priority_games=sum(bool(r["priority"]) for r in rows),
        ten_priority_games=sum(r["priority"] >= 10 for r in rows),
        parent_below_1_games=sum(r["parent_depth"] < 1 for r in rows),
        parent_below_10_games=sum(r["parent_depth"] < 10 for r in rows),
        priority_parent_below_1=sum(r["priority"] > 0 and r["parent_depth"] < 1 for r in rows),
        priority_parent_below_10=sum(r["priority"] > 0 and r["parent_depth"] < 10 for r in rows),
        distribution={
            k: _distribution([r[k] for r in rows])
            for k in ("parent_depth", "documents", "scored", "priority")
        },
        **counts,
    )
    if "older_priority" in rows[0]:
        first = [r for r in rows if r["priority"] == r["older_priority"] > 0]
        group.update(
            older_first_priority_games=len(first),
            older_first_priority_parent_below_1=sum(r["parent_depth"] < 1 for r in first),
            older_first_priority_parent_below_10=sum(r["parent_depth"] < 10 for r in first),
            older_new_games_with_priority=sum(
                r["documents"] == r["older_documents"] for r in first
            ),
        )
    return group


def _by_genre(rows):
    return {
        g: _group([r for r in rows if r["genre"] == g]) for g in sorted({r["genre"] for r in rows})
    }


def _report(games, pools, cohorts):
    rows, by_pool = [], defaultdict(list)
    for app, game in sorted(games.items()):
        total = Counter()
        parts = {}
        for pool, counts in pools.items():
            c = counts.get(app, Counter())
            total.update(c)
            parts[pool + "_documents"] = c["documents"]
            parts[pool + "_priority"] = c["priority"]
            by_pool[pool].append(
                dict(
                    genre=game["genre"],
                    parent_depth=game["retained_docs"],
                    **{k: c[k] for k in FIELDS},
                )
            )
        rows.append(
            dict(
                app=app,
                genre=game["genre"],
                parent_depth=game["retained_docs"],
                **{k: total[k] for k in FIELDS},
                **parts,
            )
        )
    depths = defaultdict(list)
    for row in rows:
        depth = row["parent_depth"]
        band = "10+" if depth >= 10 else next(k for k in reversed(BANDS) if depth >= BANDS[k])
        depths[band].append(row)
    report = dict(
        total=_group(rows),
        by_genre=_by_genre(rows),
        by_parent_depth={k: _group(part) for k, part in depths.items()},
        by_pool={p: _group(part) for p, part in by_pool.items()},
        by_pool_and_genre={p: _by_genre(part) for p, part in by_pool.items()},
        by_cohort={g: {k: c[k] for k in FIELDS} for g, c in cohorts.items()},
    )
    return report, rows


def build(*, partial=False, write=False, verify=False):
    require(sum((partial, write, verify)) <= 1, "Choose one report mode")
    older = inventory.OLDER_DB.exists()
    require(partial or older, "Full report requires the historical inventory")
    plans = _plans(older)
    games = pagination._games()
    pools, cohorts, receipts = _collect(games, plans)
    report, rows = _report(games, pools, cohorts)
    report.update(format="funatlas-screen-depth-1", partial=partial, includes_older=older)
    if partial:
        return report
    require(
        not report["total"]["pending"] and not report["total"]["unjoined"],
        "Full report requires every receipt and inventory join",
    )
    buf = io.StringIO()
    writer = csv.DictWriter(buf, tuple(rows[0]), delimiter="\t", lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    table = buf.getvalue().encode()
    report.update(
        tsv_sha256=digest(table),
        inputs=dict(
            parent=PARENT,
            passage_depth_sha256=pagination.SEALS["passage_depth_sha256"],
            inventory_sha256=older_queue.INVENTORY_SHA256,
            older_inventory_sha256=file_hash(inventory.OLDER_MANIFEST),
            routing_sha256=plans[False]["routing"],
            screen_receipts_sha256=receipts,
        ),
    )
    if write or verify:
        files = {
            PUBLIC.with_suffix(".tsv"): table,
            PUBLIC: (json.dumps(report, sort_keys=True, indent=2) + "\n").encode(),
        }
        for path, data in files.items():
            older_queue._check_target(path, private=False)
            if verify or path.exists():
                require(path.is_file() and path.read_bytes() == data, "Missing or stale report")
        if write:
            for path, data in files.items():
                if not path.exists():
                    capture.exclusive(path, data)
    return report


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument(
        "--partial", action="store_true", help="Print progress for available inventories"
    )
    mode.add_argument("--write", action="store_true", help="Write missing complete reports")
    mode.add_argument(
        "--verify", action="store_true", help="Rebuild and compare both complete reports"
    )
    args = cli.parse_args(argv)
    try:
        report = build(**vars(args))
    except (
        OSError,
        ValueError,
        LookupError,
        TypeError,
        AttributeError,
        OverflowError,
        RecursionError,
        sqlite3.Error,
    ):
        cli.error("Could not verify routing coverage. Check private inputs, receipts and joins.")
    counts = {k: v for k, v in report["total"].items() if k != "distribution"}
    print(
        json.dumps(
            dict(partial=args.partial, includes_older=report["includes_older"], **counts),
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()
