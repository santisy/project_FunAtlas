"""Build a private review queue with byte locators, immutable sources and reusable decisions."""

import argparse
import json
import sqlite3
from collections import Counter
from contextlib import closing, contextmanager

from research.label_recovery.panel import same_or_new
from scripts.studio.field.decision_ledger import LEDGER, Ledger, receipt
from scripts.studio.field.decision_screen import message, parse

from .decision_pass import PRIVATE
from .filter_draw import LOCAL, PUBLIC
from .queue import PARENT, file_hash
from .receipts import canonical, digest, private_root
from .restore import FOLDER
from .routing import passed, register, scheduling
from .run import read_lines

SOURCES = ("fresh", "recover", "extension")
DB = PRIVATE / "inventory.sqlite"
MANIFEST = FOLDER / "inventory.json"
OLDER_DB = PRIVATE / "inventory-older.sqlite"
OLDER_MANIFEST = FOLDER / "inventory-older.json"
INSERT = """INSERT INTO inputs(pool,ordinal,offset,size,checksum,item,app,genre,language,
                   sample,document,span,depth,rank,cohort,request)
                   VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)"""
SCHEMA = """
CREATE TABLE inputs(
  id INTEGER PRIMARY KEY,
  pool TEXT NOT NULL, ordinal INTEGER NOT NULL,
  offset INTEGER NOT NULL, size INTEGER NOT NULL, checksum TEXT NOT NULL,
  item TEXT UNIQUE NOT NULL, app INTEGER NOT NULL, genre TEXT NOT NULL,
  language TEXT NOT NULL, sample TEXT NOT NULL,
  document TEXT UNIQUE NOT NULL, span TEXT UNIQUE NOT NULL,
  depth INTEGER NOT NULL, rank INTEGER NOT NULL,
  cohort TEXT NOT NULL, request TEXT NOT NULL UNIQUE,
  response TEXT, route TEXT, useful REAL, noise REAL, tokens INTEGER,
  UNIQUE(pool,ordinal)
);
CREATE INDEX by_title ON inputs(app,pool,rank);
CREATE TABLE version(manifest TEXT PRIMARY KEY);
"""


def data_path(pool):
    if pool not in (*SOURCES, "older"):
        raise ValueError("Unknown data pool")
    return PRIVATE / (pool + ".jsonl")


def controls():
    # Mask complete documents, even if a future extraction moves its byte range.
    seen = {}
    for r in read_lines(LOCAL / "mapping.jsonl"):
        seen[r["source"]] = "development"
    for r in read_lines(PRIVATE / "confirm.jsonl"):
        key = r["source"]["sha256"]
        if key in seen:
            raise ValueError("Overlapping confirmation")
        seen[key] = "confirmation"
    if len(seen) != 1800:
        raise ValueError("Incomplete holdouts")
    relabel = {r["key"] for r in read_lines(PRIVATE / "relabel-draw.jsonl")}
    if len(relabel) != 360:
        raise ValueError("Incomplete relabel pilot")
    return seen, relabel


def input_rows(pool, location, excluded, labels):
    position = 0
    with location.open("rb") as f:
        for i, line in enumerate(f, 1):
            r = json.loads(line)
            lang = r["source"]["language"]
            doc = r["source"]["sha256"]
            span = r["span"]["sha256"]
            if (
                digest(r["passage"].encode()) != span
                or r["key"] != f"{r['source']['key']}-{span[:10]}"
            ):
                raise ValueError("Unbound input")
            group = excluded.get(doc, "relabel" if r["key"] in labels else "candidate")
            key = digest(message(r["passage"]))
            yield (
                pool,
                i,
                position,
                len(line),
                digest(line),
                r["key"],
                r["app"],
                r["genre"],
                lang,
                r["sample"],
                doc,
                span,
                r["starting"],
                r["rank"],
                group,
                key,
            )
            position += len(line)


def check_plan():
    register()
    test = json.loads((PUBLIC / "confirm-results.json").read_bytes())
    if test["can_defer"] is not True or not passed(test["results"]["all"]["strategies"]["revised"]):
        raise ValueError("The confirmation did not qualify a routing policy")
    selected = json.loads((PUBLIC / "sample.json").read_bytes())["private"]["mapping.jsonl"]
    confirm = json.loads((PUBLIC / "confirmation.json").read_bytes())["queue"]
    relabel = json.loads((FOLDER / "audits/relabel-draw.json").read_bytes())["draw"]
    for f, expected in (
        (LOCAL / "mapping.jsonl", selected),
        (PRIVATE / "confirm.jsonl", confirm),
        (PRIVATE / "relabel-draw.jsonl", relabel),
    ):
        if file_hash(f) != expected:
            raise ValueError("Holdout changed")
    pools = {}
    for name in SOURCES:
        p = data_path(name)
        info = json.loads(p.with_suffix(".json").read_bytes())
        if info["parent"] != PARENT or file_hash(p) != info["queue"]:
            raise ValueError("Input queue changed")
        pools[name] = info
    return {
        "queues": pools,
        "confirmation": confirm,
        "relabel": relabel,
        "study": selected,
        "routing": file_hash(PUBLIC / "thresholds.json"),
        "policy_results": file_hash(PUBLIC / "confirm-results.json"),
    }


def older_plan():
    from . import older_queue

    register()
    path = data_path("older")
    data = json.loads(path.with_suffix(".json").read_bytes())
    if (
        data != json.loads(older_queue.PUBLIC.read_bytes())
        or data["parent"] != PARENT
        or data["format"] != "funatlas-older-queue-1"
        or data["inventory_sha256"] != file_hash(MANIFEST)
        or data["through"] != older_queue.TOTAL
        or data["queue"] != file_hash(path)
        or data["tsv_sha256"] != file_hash(older_queue.PUBLIC.with_suffix(".tsv"))
    ):
        raise ValueError("Incomplete or changed historical extension")
    original = json.loads(MANIFEST.read_bytes())
    if original["routing"] != file_hash(PUBLIC / "thresholds.json"):
        raise ValueError("Different routing rule")
    return {"queues": {"older": data}, "routing": original["routing"]}


def check_collisions(db):
    """The old and new inventories must be disjoint in both directions."""
    for left, right in (
        ("document", "document"),
        ("span", "span"),
        ("document", "span"),
        ("span", "document"),
        ("item", "item"),
        ("request", "request"),
    ):
        sql = f"SELECT 1 FROM inputs a JOIN original.inputs b ON a.{left}=b.{right} LIMIT 1"
        if db.execute(sql).fetchone():
            raise ValueError("Passage or document appears in both inventories")


def build(*, older=False):
    private_root(PRIVATE)
    target, manifest = (OLDER_DB, OLDER_MANIFEST) if older else (DB, MANIFEST)
    plan = older_plan() if older else check_plan()
    exclude, labels = ({}, set()) if older else controls()
    temp = target.with_suffix(".building")
    if target.exists() or temp.exists() or target.is_symlink() or temp.is_symlink():
        raise ValueError("Choose a new edition before rebuilding the inventory")
    with temp.open("xb"):
        temp.chmod(0o600)
    with closing(sqlite3.connect(temp.absolute().as_uri(), uri=True)) as db, db:
        db.execute("PRAGMA cache_size=-256000")
        db.executescript(SCHEMA)
        for name in plan["queues"]:
            cur = db.executemany(
                INSERT,
                input_rows(name, data_path(name), exclude, labels),
            )
            if cur.rowcount != plan["queues"][name]["eligible"]:
                raise ValueError("Incomplete pool")
            print(name, cur.rowcount, flush=True)
        counts = dict(db.execute("SELECT cohort,count(*) FROM inputs GROUP BY 1"))
        if older:
            with inventory() as source:
                expected = sum(json.loads(MANIFEST.read_bytes())["cohorts"].values())
                if source.execute("SELECT count(*) FROM inputs").fetchone()[0] != expected:
                    raise ValueError("Incomplete original inventory")
            db.execute("ATTACH DATABASE ? AS original", (DB.absolute().as_uri() + "?mode=ro",))
            check_collisions(db)
        elif any(
            counts.get(k) != v
            for k, v in (("development", 360), ("confirmation", 1080), ("relabel", 360))
        ):
            raise ValueError("Incorrect study mask")
        plan["cohorts"] = counts
        plan["titles"] = db.execute("SELECT count(DISTINCT app) FROM inputs").fetchone()[0]
        plan["zero_start"] = db.execute(
            "SELECT count(DISTINCT app) FROM inputs WHERE depth=0"
        ).fetchone()[0]
        seal = canonical(plan) + b"\n"
        db.execute("INSERT INTO version VALUES(?)", (digest(seal),))
        if older and any(
            plan[key] != plan["queues"]["older"][name]
            for key, name in (("titles", "games"), ("zero_start", "zero_start"))
        ):
            raise ValueError("Historical title counts changed")
        same_or_new(manifest, seal)
        print(counts, plan["titles"], plan["zero_start"])
    temp.rename(target)


@contextmanager
def inventory(*, write=False, older=False):
    path, manifest = (OLDER_DB, OLDER_MANIFEST) if older else (DB, MANIFEST)
    if path.is_symlink() or path.resolve() != path.absolute() or path.stat().st_mode & 0o077:
        raise ValueError("Insecure input queue")
    with (
        closing(
            sqlite3.connect(
                path.absolute().as_uri() + "?mode=" + ("rw" if write else "ro"),
                uri=True,
                timeout=30,
            )
        ) as db,
        db,
    ):
        db.row_factory = sqlite3.Row
        if [r[0] for r in db.execute("SELECT manifest FROM version")] != [file_hash(manifest)]:
            raise ValueError("Inventory seal mismatch")
        yield db


def resolve(row):
    with data_path(row["pool"]).open("rb") as f:
        f.seek(row["offset"])
        data = f.read(row["size"])
    if digest(data) != row["checksum"]:
        raise ValueError("Source locator no longer matches")
    source = json.loads(data)
    if (
        source["key"] != row["item"]
        or source["source"]["sha256"] != row["document"]
        or source["span"]["sha256"] != row["span"]
        or source["app"] != row["app"]
        or digest(message(source["passage"])) != row["request"]
    ):
        raise ValueError("Review identity changed")
    return source


def join(*, older=False):
    # Compute from verified replies. A missing row stays pending. Errors never mean noise.
    Ledger()
    with inventory(write=True, older=older) as db:
        db.execute("ATTACH DATABASE ? AS provider", (LEDGER.absolute().as_uri() + "?mode=ro",))
        cursor = db.execute(
            """SELECT i.id AS item_id, c.* FROM provider.calls c JOIN inputs i ON i.request=c.digest
             WHERE c.status='ok' AND i.route IS NULL"""
        )
        counts = Counter()
        while batch := cursor.fetchmany(1000):
            updates = []
            for row in batch:
                action, p = parse(receipt(row))
                state = scheduling({"action": action, "probabilities": p, "request": row["digest"]})
                counts[state] += 1
                updates.append(
                    (
                        row["checksum"],
                        state,
                        p["useful"] if p else None,
                        p["noise"] if p else None,
                        row["units"],
                        row["item_id"],
                    )
                )
            changed = db.executemany(
                """UPDATE inputs SET response=?,route=?,useful=?,noise=?,tokens=?
                WHERE id=? AND route IS NULL""",
                updates,
            )
            if changed.rowcount != len(updates):
                raise ValueError("Duplicated or concurrent decision")
        print("Scored", counts)


def status(*, older=False):
    with inventory(older=older) as db:
        for row in db.execute("""
          SELECT pool,cohort,ifnull(route,'pending') AS stage,count(*) AS records,
                 count(distinct app) AS games, sum(tokens) AS tokens
          FROM inputs GROUP BY pool,cohort,route ORDER BY pool,cohort,route"""):
            print(dict(row))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("action", choices=("build", "join", "status"))
    cli.add_argument("--older", action="store_true")
    args = cli.parse_args()
    if args.action == "build":
        build(older=args.older)
    if args.action == "join":
        join(older=args.older)
    status(older=args.older)
