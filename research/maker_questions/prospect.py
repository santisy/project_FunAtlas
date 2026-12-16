"""Offline passage retrieval from the private Steam capture, with no model calls."""

import argparse
import json
import os
import sqlite3
from contextlib import closing, contextmanager

from funatlas.studio.examples import GENERIC
from funatlas.studio.names import normalize
from funatlas.studio.retrieval import STOP
from scripts.studio.field.audit import PUBLIC, require, tsv
from scripts.studio.field.capture import CUTOFF, digest
from scripts.studio.field.selection import windows

from .run import GROUPS, HERE, questions
from .trace import review_rows

CACHE = HERE.parents[1] / ".cache/v04"
PRIVATE = CACHE / "maker-study/prospect01"
UNTIL = int(CUTOFF.timestamp())


def passages(capture, games, counts):
    for app, expected in sorted(games.items()):
        total = 0
        for row in review_rows(capture, app):
            total += 1
            if row["language"] != "english" or row["created"] != row["updated"]:
                continue
            require(0 < row["created"] <= UNTIL, "Review outside capture period")
            counts["unchanged_english"] += 1
            body = row["text"]
            sha = bytes.fromhex(row["sha256"])
            previous = start = 0
            for i, (pos, text) in enumerate(windows(body, patch=False, chinese=False)):
                if i == 0:
                    counts["documents"] += 1
                start += len(body[previous:pos].encode())
                previous = pos
                counts["passages"] += 1
                yield text, app, sha, start
        require(total == expected, "Review count changed")
        counts["reviews"] += total


def build(db, capture, games):
    counts = dict(games=len(games), reviews=0, unchanged_english=0, documents=0, passages=0)
    db.execute("PRAGMA temp_store=MEMORY")
    with db:
        db.execute(
            "CREATE VIRTUAL TABLE passages USING fts5("
            "text, app UNINDEXED, sha UNINDEXED, start UNINDEXED, tokenize='porter unicode61')"
        )
        db.executemany("INSERT INTO passages VALUES(?, ?, ?, ?)", passages(capture, games, counts))
        db.execute("CREATE TABLE stats(cutoff INTEGER, counts TEXT)")
        db.execute("INSERT INTO stats VALUES(?, ?)", (UNTIL, json.dumps(counts)))
    return counts


def index():
    PRIVATE.mkdir(mode=0o700, parents=True, exist_ok=False)
    for genre in GROUPS:
        games = {
            int(r["app"]): int(r["review_inputs"])
            for r in tsv(PUBLIC / "by-game.tsv")
            if r["genre"] == genre
        }
        require(games, "Missing genre")
        with closing(sqlite3.connect(PRIVATE / f"{genre}.sqlite")) as db:
            print(genre, build(db, CACHE / "casual-steam", games), flush=True)


@contextmanager
def opened(genre):
    require(genre in GROUPS, "Unknown genre")
    require(PRIVATE.stat().st_mode & 0o777 == 0o700, "Check private directory permissions")
    path = PRIVATE / f"{genre}.sqlite"
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("PRAGMA temp_store=MEMORY")
        cutoff, counts = db.execute("SELECT cutoff, counts FROM stats").fetchone()
        require(cutoff == UNTIL, "Index cutoff changed")
        yield db, json.loads(counts)


def query(question, searches=()):
    terms = normalize(" ".join([question, *searches])).split()
    words = dict.fromkeys(t for t in terms if len(t) >= 3 and t not in STOP and t not in GENERIC)
    return " OR ".join(f'"{word}"' for word in words)


def retrieve(db, expression):
    """Score every matching window. Row IDs follow app, capture and window order."""
    seen = set()
    if not expression:
        return
    ranked = db.execute(
        "SELECT rowid FROM passages WHERE passages MATCH ? ORDER BY bm25(passages), rowid",
        (expression,),
    )
    for (rowid,) in ranked:
        text, app, sha, start = db.execute(
            "SELECT * FROM passages WHERE rowid=?", (rowid,)
        ).fetchone()
        if (app, sha) in seen:
            continue
        seen.add((app, sha))
        yield (
            text,
            dict(
                rank=len(seen),
                app=app,
                sha256=sha.hex(),
                span=digest(text),
                start=start,
                end=start + len(text.encode()),
            ),
        )
        if len(seen) == 3:
            break


def panel(db, number, item, searches):
    question = item["question"]
    routes = {
        "question": list(retrieve(db, query(question))),
        "expanded": list(retrieve(db, query(question, searches))),
    }
    excerpts = {text for hits in routes.values() for text, _ in hits}
    ordered = sorted(excerpts, key=lambda text: digest(f"{number}/{text}"))
    slots = {text: slot for slot, text in enumerate(ordered, 1)}
    masked = dict(
        question=question,
        criterion=item["criterion"],
        panel=number,
        records=[dict(slot=slot, text=text) for text, slot in slots.items()],
    )
    source = dict(id=item["id"], panel=number, exploratory=(number - 1) % 4 == 0)
    for route, hits in routes.items():
        require(len(hits) == 3, "Insufficient distinct documents")
        source[route] = [dict(slot=slots[text], **info) for text, info in hits]
    return masked, source


def phrases(path, items):
    expected = {item["id"]: item for item in items}
    result = {}
    with path.open() as rows:
        for line in rows:
            row = json.loads(line)
            if row.get("arm") != "update":
                continue
            key = row["id"]
            require(key not in result, "Repeated update")
            for field in ("question", "genre"):
                require(row["request"][field] == expected[key][field], "Request changed")
            result[key] = row["response"]["searches"]
    require(result.keys() == expected.keys(), "Missing update")
    return result


def save_or_verify(path, data):
    if path.exists():
        require(path.read_bytes() == data.encode(), f"Different results for {path.name}")
    else:
        with path.open("xb") as out:
            out.write(data.encode())


def study():
    items = questions()
    searches = phrases(HERE / "turns.jsonl", items)
    counts, panels, sources = {}, [], []
    for number, item in enumerate(items, 1):
        with opened(item["genre"]) as (db, stats):
            counts[item["genre"]] = stats
            masked, source = panel(db, number, item, searches[item["id"]])
            panels.append(masked)
            sources.append(source)
    data = json.dumps(panels, indent=2, ensure_ascii=False) + "\n"
    result = dict(cutoff=UNTIL, counts=counts, panel_sha256=digest(data), panels=sources)
    save_or_verify(PRIVATE / "panels.json", data)
    save_or_verify(HERE / "prospect.json", json.dumps(result, indent=2) + "\n")
    print(sum(len(p["records"]) for p in panels), result["panel_sha256"])


def main():
    os.umask(0o077)
    cli = argparse.ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(dest="command", required=True)
    commands.add_parser("index", help="Build new private indexes from the local capture")
    commands.add_parser("study", help="Run both routes for the 20 study questions")
    search = commands.add_parser("search", help="Search one genre and save private leads")
    search.add_argument("genre", choices=GROUPS)
    search.add_argument("question")
    search.add_argument("--phrase", action="append", default=[])
    args = cli.parse_args()
    if args.command == "index":
        index()
    elif args.command == "study":
        study()
    else:
        with opened(args.genre) as (db, _):
            hits = list(retrieve(db, query(args.question, args.phrase)))
        target = PRIVATE / f"search-{digest(json.dumps(vars(args)))}.json"
        save_or_verify(target, json.dumps([dict(text=t, **info) for t, info in hits], indent=2))
        print(len(hits), target)


if __name__ == "__main__":
    main()
