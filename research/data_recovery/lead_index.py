"""Search private review leads offline. A match supplies a lead, never proof."""

import argparse
import csv
import json
import os
import re
import sqlite3
import unicodedata
from collections import Counter
from contextlib import closing, contextmanager
from dataclasses import dataclass, field

from funatlas.studio.genres import LABELS
from funatlas.studio.reader import no_duplicates
from scripts.studio.field import pagination_frame as pagination
from scripts.studio.field import passage_index as passages
from scripts.studio.field.passage_report import require

from . import expansion, inventory, older_queue, source_validation
from .queue import PARENT, file_hash
from .receipts import canonical, digest

FORMAT = "funatlas-private-leads-1"
# inventory.input_rows in order. Never select a response or a score.
INPUT = """pool,ordinal,offset,size,checksum,item,app,genre,language,sample,
           document,span,depth,rank,cohort,request"""
FIELDS = ["pool", "ordinal", "item", "app", "genre", "language", "sample", "document", "span"]
LANGUAGES = ("english", "schinese")
SCHEMA = """
PRAGMA temp_store=MEMORY;
CREATE TABLE titles(app INTEGER PRIMARY KEY, title TEXT NOT NULL, folded TEXT NOT NULL);
CREATE TABLE leads(pool TEXT, ordinal INTEGER, item TEXT UNIQUE, app INTEGER, genre TEXT,
                   language TEXT, sample TEXT, document TEXT, span TEXT, checksum TEXT);
CREATE INDEX by_app ON leads(app,language,document);
CREATE VIRTUAL TABLE english USING fts5(tokens, content='', tokenize='porter unicode61');
CREATE VIRTUAL TABLE schinese USING fts5(tokens, content='', tokenize='ascii');
"""


def _directory(path):
    require(
        path.is_dir()
        and not path.is_symlink()
        and path.resolve() == path.absolute()
        and path.stat().st_uid == os.geteuid()
        and not path.stat().st_mode & 0o077,
        "Expected a private operator-owned directory",
    )


def _private(path):
    _directory(path.parent)
    older_queue._check_target(path, private=True)
    require(path.is_file() and path.stat().st_nlink == 1, "Expected a single private file")


def _root(older):
    _directory(inventory.PRIVATE.parent)
    _directory(inventory.PRIVATE)
    return inventory.PRIVATE / ("lead-index-older" if older else "lead-index")


def _load(path):
    older_queue._check_target(path, private=False)
    return json.loads(path.read_bytes(), object_pairs_hook=no_duplicates)


def _plan(older):
    older_queue._check_target(inventory.MANIFEST, private=False)
    older_queue._check_target(passages.BY_GAME, private=False)
    require(file_hash(inventory.MANIFEST) == older_queue.INVENTORY_SHA256, "Wrong inventory")
    path = inventory.OLDER_MANIFEST if older else inventory.MANIFEST
    plan = _load(path)
    if older:
        queue = plan["queues"]["older"]
        older_queue._check_target(older_queue.PUBLIC.with_suffix(".tsv"), private=False)
        require(
            plan["queues"].keys() == {"older"}
            and queue == _load(older_queue.PUBLIC)
            and queue["format"] == "funatlas-older-queue-1"
            and queue["inventory_sha256"] == older_queue.INVENTORY_SHA256
            and queue["frame_sha256"] == pagination.FRAME_SHA256
            and queue["through"] == queue["streams"] == older_queue.TOTAL
            and queue["tsv_sha256"] == file_hash(older_queue.PUBLIC.with_suffix(".tsv")),
            "Incomplete historical inventory",
        )
    else:
        require(plan["queues"].keys() == set(inventory.SOURCES), "Incomplete inventory")
    return plan, file_hash(path)


def _masks(plan, older):
    if older:
        return ({}, set()), set()
    for path, label in (
        (inventory.LOCAL / "mapping.jsonl", "study"),
        (inventory.PRIVATE / "confirm.jsonl", "confirmation"),
        (inventory.PRIVATE / "relabel-draw.jsonl", "relabel"),
    ):
        _private(path)
        require(file_hash(path) == plan[label], "Study mask changed")
    for trial in expansion.HOLDOUTS:
        _private(trial.INPUT)
        older_queue._check_target(trial.SEAL, private=False)
    return inventory.controls(), expansion.exclusions()


@contextmanager
def _inventory(older):
    _private(inventory.OLDER_DB if older else inventory.DB)
    with inventory.inventory(older=older) as db:
        db.execute("PRAGMA query_only=ON")
        db.execute("PRAGMA trusted_schema=OFF")
        yield db


def _inputs(db, plan, controls, older):
    """Replay every immutable field, including the study mask and exact line boundaries."""
    pools = ("older",) if older else inventory.SOURCES
    counts = {p: plan["queues"][p]["eligible"] for p in pools}
    require(
        dict(db.execute("SELECT pool,count(*) FROM inputs GROUP BY pool")) == counts,
        "Inventory pool counts changed",
    )
    cohorts = Counter()
    for pool in pools:
        path, info = inventory.data_path(pool), plan["queues"][pool]
        _private(path)
        require(info["parent"] == PARENT and file_hash(path) == info["queue"], "Queue changed")
        expected = inventory.input_rows(pool, path, *controls)
        # Release the inventory read lock between batches, even during a concurrent join.
        for start in range(1, counts[pool] + 1, 1024):
            rows = db.execute(
                f"SELECT {INPUT} FROM inputs WHERE pool=? AND ordinal BETWEEN ? AND ? ORDER BY ordinal",
                (pool, start, min(start + 1023, counts[pool])),
            ).fetchall()
            for row in rows:
                require(tuple(row) == next(expected, None), "Inventory position changed")
                cohorts[row["cohort"]] += 1
                yield row
        require(next(expected, None) is None, "Missing position")
    require(dict(cohorts) == plan["cohorts"], "Study counts changed")


def _fold(title):
    return unicodedata.normalize("NFKC", title).casefold()


def _image(older):
    """Build in RAM so the audit can independently reproduce even the FTS postings."""
    plan, seal = _plan(older)
    controls, trials = _masks(plan, older)
    with passages.BY_GAME.open(newline="", encoding="utf-8") as source:
        catalog = {
            int(row["app"]): (row["genre"], row["title"])
            for row in csv.DictReader(source, delimiter="\t")
        }
    pools, languages, apps = Counter(), Counter(), set()
    withheld = set()
    with closing(sqlite3.connect(":memory:")) as db, _inventory(older) as inputs:
        db.executescript(SCHEMA)
        for row in _inputs(inputs, plan, controls, older):
            if row["cohort"] != "candidate":
                continue
            if row["document"] in trials:
                withheld.add(row["document"])
                continue
            source = inventory.resolve(row)
            app, language = row["app"], row["language"]
            require(
                language in LANGUAGES and catalog.get(app) == (row["genre"], source["title"]),
                "Unrecognized title or language",
            )
            if app not in apps:
                title = catalog[app][1]
                db.execute("INSERT INTO titles VALUES(?,?,?)", (app, title, _fold(title)))
                apps.add(app)
            key = db.execute(
                "INSERT INTO leads VALUES(?,?,?,?,?,?,?,?,?,?)",
                (*[row[k] for k in FIELDS], row["checksum"]),
            ).lastrowid
            text = source["passage"]
            tokens = " ".join(passages._bigrams(text)) if language == "schinese" else text
            db.execute(f"INSERT INTO {language}(rowid,tokens) VALUES(?,?)", (key, tokens))
            pools[row["pool"]] += 1
            languages[language] += 1
        require(
            withheld == trials and pools.total() + len(trials) == plan["cohorts"]["candidate"],
            "Trial exclusions changed",
        )
        for lang in LANGUAGES:
            db.execute(f"INSERT INTO {lang}({lang}) VALUES('integrity-check')")
            require(
                db.execute(f"SELECT count(*) FROM {lang}").fetchone()[0] == languages[lang],
                "Incomplete language index",
            )
        db.commit()
        raw = db.serialize()
    return raw, dict(
        format=FORMAT,
        sqlite=sqlite3.sqlite_version,
        inventory=seal,
        catalog=file_hash(passages.BY_GAME),
        trials=digest(canonical(sorted(trials))),
        leads=pools.total(),
        pools=dict(pools),
        languages=dict(languages),
        games=len(apps),
        bytes=len(raw),
        sha256=digest(raw),
    )


def build(*, older=False):
    root = _root(older)
    if root.exists() or root.is_symlink():
        raise FileExistsError("Choose a new edition before rebuilding the lead index")
    raw, summary = _image(older)
    root.mkdir(mode=0o700)
    _directory(root)
    for name, data in (("index.sqlite", raw), ("manifest.json", canonical(summary) + b"\n")):
        with os.fdopen(
            os.open(root / name, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb"
        ) as f:
            f.write(data)
    return summary


@contextmanager
def _open(older):
    root = _root(older)
    index, manifest = root / "index.sqlite", root / "manifest.json"
    _private(manifest)
    _private(index)
    info = _load(manifest)
    stat = index.stat()
    identity = (stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns)
    require(
        info["format"] == FORMAT
        and info["inventory"] == _plan(older)[1]
        and info["catalog"] == file_hash(passages.BY_GAME)
        and info["bytes"] == stat.st_size
        and info["sha256"] == passages._checked_hash(index, identity),
        "Lead index seal mismatch",
    )
    uri = index.absolute().as_uri() + "?mode=ro&immutable=1"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA temp_store=MEMORY")
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute("PRAGMA query_only=ON")
        yield db, info


def audit(*, older=False):
    with _open(older) as (db, summary):
        require(db.execute("PRAGMA quick_check").fetchone()[0] == "ok", "Damaged index")
        require(summary == _image(older)[1], "Lead index replay mismatch")
    return summary


def _expression(query, language):
    require(isinstance(query, str) and len(query) <= 256, "Expected short search terms")
    if language == "schinese":
        return passages._expression([query], language)
    # Keep generic terms and short words. Operators become literal quoted words too.
    words = passages.RUN.findall(_fold(query))
    return " OR ".join(f'"{word}"' for word in dict.fromkeys(words))


def _bound(db, lead, *, route=False):
    columns = INPUT + (",route" if route else "")
    row = db.execute(f"SELECT {columns} FROM inputs WHERE item=?", (lead["item"],)).fetchone()
    require(
        row
        and row["cohort"] == "candidate"
        and all(row[k] == lead[k] for k in (*FIELDS, "checksum")),
        "Lead no longer matches inventory",
    )
    return row


def search(
    query=None,
    *,
    language="english",
    app=None,
    title=None,
    genre=None,
    pool=None,
    sample=None,
    limit=20,
    offset=0,
    older=False,
    routes=False,
):
    """Page through metadata only. Optional scheduling labels are fetched after ranking."""
    require(
        type(language) is str
        and language in LANGUAGES
        and (genre is None or (isinstance(genre, str) and genre in LABELS))
        and (pool is None or pool in (("older",) if older else inventory.SOURCES))
        and (
            sample is None
            or (isinstance(sample, str) and re.fullmatch("(en|zh)-(recent-)?(up|down)", sample))
        )
        and type(older) is type(routes) is bool
        and type(limit) is int
        and 0 <= limit <= 500
        and type(offset) is int
        and 0 <= offset < 2**63,
        "Invalid lead query",
    )
    if app is not None:
        passages._check_app(app)
    sql = "SELECT l.*, t.title FROM leads l JOIN titles t USING(app)"
    order = "l.app,l.document"
    where, params = ["l.language=?"], [language]
    if query is not None:
        expression = _expression(query, language)
        if not expression:
            return []
        sql += f" JOIN {language} ON {language}.rowid=l.rowid"
        where.append(f"{language} MATCH ?")
        params.append(expression)
        order = f"bm25({language})," + order
    for name, value in (("app", app), ("genre", genre), ("pool", pool), ("sample", sample)):
        if value is not None:
            where.append(f"l.{name}=?")
            params.append(value)
    if title is not None:
        require(isinstance(title, str) and title.strip(), "Expected a title")
        where.append("instr(t.folded,?)>0")
        params.append(_fold(title))
    sql += " WHERE " + " AND ".join(where) + f" ORDER BY {order} LIMIT ? OFFSET ?"
    with _open(older) as (db, _):
        rows = db.execute(sql, (*params, limit, offset)).fetchall()
    hits = [
        dict(kind="lead", cohort="candidate", title=r["title"], **{k: r[k] for k in FIELDS})
        for r in rows
    ]
    if routes:
        with _inventory(older) as db:
            for hit, row in zip(hits, rows, strict=True):
                route = _bound(db, row, route=True)["route"]
                require(
                    route in (None, "prioritize", "retain", "audit", "defer", "hold"),
                    "Invalid route",
                )
                hit["route"] = route or "pending"
    return hits


@dataclass(frozen=True)
class ViewedLead:
    item: str
    passage: str = field(repr=False)


def resolve(item, *, older=False):
    """Explicit offline inspection of one indexed item. Never echo the selected text."""
    require(isinstance(item, str) and re.fullmatch("[a-z0-9-]+", item), "Expected one item ID")
    with _open(older) as (db, summary):
        lead = db.execute("SELECT * FROM leads WHERE item=?", (item,)).fetchone()
        require(lead is not None, "Unknown lead")
    with _inventory(older) as db:
        row = _bound(db, lead)
    path = inventory.data_path(row["pool"])
    _private(path)
    plan, _ = _plan(older)
    (studies, labels), trials = _masks(plan, older)
    require(
        digest(canonical(sorted(trials))) == summary["trials"]
        and row["document"] not in trials
        and row["document"] not in studies
        and item not in labels,
        "Changed exclusions or withheld source",
    )
    require(file_hash(path) == plan["queues"][row["pool"]]["queue"], "Changed source queue")
    source = inventory.resolve(row)
    if not older:
        # A prior batch marker distinguishes legacy sample names. Discard any prior writing.
        allowed = (
            "key",
            "title",
            "app",
            "genre",
            "starting",
            "source",
            "span",
            "passage",
            "sample",
            "prior_batch",
            "origin_key",
            "exclude",
        )
        source = {k: source[k] for k in allowed if k in source}
    source_validation.verify_sources([source])
    return ViewedLead(item, source["passage"])


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(dest="action", required=True)
    actions = {"build": build, "audit": audit, "search": search}
    parsers = {name: commands.add_parser(name) for name in actions}
    for parser in parsers.values():
        parser.add_argument("--older", action="store_true")
    cmd = parsers["search"]
    cmd.add_argument("query", nargs="?")
    cmd.add_argument("--language", choices=LANGUAGES, default="english")
    cmd.add_argument("--app", type=int)
    cmd.add_argument("--title")
    cmd.add_argument("--genre", choices=LABELS)
    cmd.add_argument("--pool", choices=(*inventory.SOURCES, "older"))
    cmd.add_argument("--sample")
    cmd.add_argument("--routes", action="store_true")
    cmd.add_argument("--limit", type=int, default=20)
    cmd.add_argument("--offset", type=int, default=0)
    args = vars(cli.parse_args())
    action = args.pop("action")
    try:
        result = actions[action](**args)
    except (OSError, sqlite3.Error, ValueError, TypeError, LookupError, OverflowError):
        raise SystemExit(
            "Private lead operation failed. Check inputs, permissions and seals."
        ) from None
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
