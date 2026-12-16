"""Private offline passage retrieval. Never serve or publish these files or hits."""

import argparse
import csv
import hashlib
import json
import os
import re
import sqlite3
import unicodedata
from collections.abc import Iterator
from contextlib import closing, contextmanager
from dataclasses import dataclass, field
from datetime import datetime
from functools import lru_cache
from pathlib import Path

from funatlas.studio.examples import GENERIC
from funatlas.studio.genres import LABELS
from funatlas.studio.names import normalize
from funatlas.studio.reader import no_duplicates
from funatlas.studio.retrieval import STOP
from funatlas.studio.sources import Source

from .capture import CUTOFF, LANGUAGES, digest, streams_for
from .selection import source_for, windows

UNTIL = int(CUTOFF.timestamp())
VERSION = 1
BY_GAME = Path(__file__).resolve().parents[3] / "eval/v04/field/by-game.tsv"
RUN = re.compile(r"[^\W_]+")


@dataclass(frozen=True)
class Hit:
    app: int
    language: str
    text: str = field(repr=False)
    sha256: str
    start: int
    end: int
    span: str
    key: str


def _bigrams(text: str) -> Iterator[str]:
    for run in RUN.findall(unicodedata.normalize("NFKC", text).casefold()):
        for i in range(len(run) - 1):
            yield run[i : i + 2]


def _file_hash(path: Path) -> str:
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def _catalog(path: Path) -> dict[str, dict[int, tuple[int, int]]]:
    groups: dict[str, dict[int, tuple[int, int]]] = {genre: {} for genre in LABELS}
    seen = set()
    with path.open(newline="") as f:
        for row in csv.DictReader(f, delimiter="\t"):
            app, genre = int(row["app"]), row["genre"]
            if app <= 0 or app in seen or genre not in groups:
                raise ValueError("Invalid game or cohort")
            seen.add(app)
            groups[genre][app] = int(row["steam_pages"]), int(row["review_inputs"])
    if not all(groups.values()):
        raise ValueError("Missing cohort")
    return groups


def _reviews(capture: Path, app: int, pages: list[str]) -> Iterator[tuple[dict, str]]:
    """Recover the first record per identity and body within this app, before filtering."""
    folder = capture / str(app)
    identities, bodies = set(), set()
    for stream in streams_for(folder):
        raw = (folder / f"{stream}.json").read_bytes()
        pages.append(hashlib.sha256(raw).hexdigest())
        page = json.loads(raw, object_pairs_hook=no_duplicates)
        fetched = datetime.fromisoformat(page["fetched"])
        if (
            page["app"] != app
            or page["stream"] != stream
            or page["until"] != UNTIL
            or fetched.tzinfo is None
            or page["received"] != len(page["records"]) + sum(page["rejected"].values())
        ):
            raise ValueError(f"Capture metadata mismatch for {app}/{stream}")
        for row in page["records"]:
            sha = row["sha256"]
            identity = row.get("dedup", row.get("gid", sha))
            if identity in identities or sha in bodies:
                continue
            identities.add(identity)
            bodies.add(sha)
            if stream == "patch":
                if row["channel"] != "announcement":
                    raise ValueError("Invalid announcement page")
                continue
            if (
                row["channel"] != "review"
                or row["language"] != LANGUAGES[stream.split("-")[0]]
                or not 0 < row["created"] <= row["updated"] <= min(UNTIL, fetched.timestamp())
                or digest(row["text"]) != sha
            ):
                raise ValueError(f"Invalid review for {app}/{stream}")
            yield row, page["fetched"]


def _schema(db: sqlite3.Connection, genre: str) -> None:
    db.execute("PRAGMA temp_store=MEMORY")
    db.executescript("""
        CREATE TABLE identity(version INTEGER, genre TEXT, cutoff INTEGER);
        CREATE TABLE games(app INTEGER PRIMARY KEY, first INTEGER, stop INTEGER);
        CREATE TABLE documents(app INTEGER, language TEXT, sha BLOB);
        CREATE TABLE passages(doc INTEGER, start INTEGER, text TEXT);
        CREATE VIRTUAL TABLE english USING fts5(tokens, content='', tokenize='porter unicode61');
        CREATE VIRTUAL TABLE schinese USING fts5(tokens, content='', tokenize='ascii');
    """)
    db.execute("INSERT INTO identity VALUES(?, ?, ?)", (VERSION, genre, UNTIL))


def _populate(db: sqlite3.Connection, capture: Path, games: dict[int, tuple[int, int]]) -> dict:
    stats = {
        language: dict(reviews=0, unchanged=0, documents=0, passages=0)
        for language in LANGUAGES.values()
    }
    pages: list[str] = []
    passage_id = doc = 0
    for app, (expected_pages, expected_reviews) in sorted(games.items()):
        previous_pages, first, reviews = len(pages), passage_id + 1, 0
        for row, _ in _reviews(capture, app, pages):
            reviews += 1
            language, body = row["language"], row["text"]
            counts = stats[language]
            counts["reviews"] += 1
            if row["created"] != row["updated"]:
                continue
            counts["unchanged"] += 1
            chinese = language == "schinese"
            previous = start = 0
            for i, (pos, text) in enumerate(windows(body, patch=False, chinese=chinese)):
                if i == 0:
                    doc += 1
                    counts["documents"] += 1
                    db.execute(
                        "INSERT INTO documents(rowid, app, language, sha) VALUES(?, ?, ?, ?)",
                        (doc, app, language, bytes.fromhex(row["sha256"])),
                    )
                # Window starts are monotone, including overlapping pairs.
                start += len(body[previous:pos].encode())
                previous = pos
                passage_id += 1
                counts["passages"] += 1
                db.execute(
                    "INSERT INTO passages(rowid, doc, start, text) VALUES(?, ?, ?, ?)",
                    (passage_id, doc, start, text),
                )
                tokens = " ".join(_bigrams(text)) if chinese else text
                db.execute(
                    f"INSERT INTO {language}(rowid, tokens) VALUES(?, ?)", (passage_id, tokens)
                )
        if len(pages) - previous_pages != expected_pages or reviews != expected_reviews:
            raise ValueError(f"Archive totals differ for {app}")
        db.execute("INSERT INTO games VALUES(?, ?, ?)", (app, first, passage_id + 1))
    for language, counts in stats.items():
        db.execute(f"INSERT INTO {language}({language}) VALUES('integrity-check')")
        if db.execute(f"SELECT count(*) FROM {language}").fetchone()[0] != counts["passages"]:
            raise ValueError("Incomplete passage index")
    return dict(games=len(games), pages=len(pages), capture_sha256=digest("".join(pages)), **stats)


def build(root: Path, archive: Path, by_game: Path = BY_GAME) -> dict:
    """Build in a fresh private directory, writing the manifest only after all checks."""
    groups = _catalog(by_game)
    root.mkdir(mode=0o700, parents=True, exist_ok=False)
    genres = {}
    for genre, games in groups.items():
        capture = archive / ("steam" if genre == "deckbuilder" else "casual-steam")
        path = root / f"{genre}.sqlite"
        path.touch(mode=0o600, exist_ok=False)
        with closing(sqlite3.connect(path)) as db, db:
            _schema(db, genre)
            stats = _populate(db, capture, games)
        genres[genre] = dict(**stats, bytes=path.stat().st_size, sha256=_file_hash(path))
    manifest = dict(
        version=VERSION,
        cutoff=UNTIL,
        sqlite=sqlite3.sqlite_version,
        by_game_sha256=_file_hash(by_game),
        genres=genres,
    )
    target = root / "manifest.json"
    target.touch(mode=0o600, exist_ok=False)
    target.write_text(json.dumps(manifest, indent=2) + "\n")
    return manifest


def _manifest(root: Path) -> dict:
    if root.is_symlink() or root.stat().st_mode & 0o077:
        raise ValueError("Passage index must use a private directory")
    manifest = json.loads((root / "manifest.json").read_bytes(), object_pairs_hook=no_duplicates)
    if (
        manifest["version"] != VERSION
        or manifest["cutoff"] != UNTIL
        or manifest["genres"].keys() != LABELS.keys()
    ):
        raise ValueError("Wrong passage index version, cutoff or cohorts")
    return manifest


@lru_cache(maxsize=12)
def _checked_hash(path: Path, _file_identity: tuple[int, ...]) -> str:
    """Hash once per unchanged file. No passages or queries are cached."""
    return _file_hash(path)


@contextmanager
def _open(root: Path, genre: str) -> Iterator[sqlite3.Connection]:
    if genre not in LABELS:
        raise ValueError("Unknown cohort")
    group = _manifest(root)["genres"][genre]
    path = (root / f"{genre}.sqlite").absolute()
    info = path.stat()
    identity = (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns)
    if (
        path.is_symlink()
        or info.st_mode & 0o077
        or info.st_size != group["bytes"]
        or _checked_hash(path, identity) != group["sha256"]
    ):
        raise ValueError("Check index permissions and file hash")
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("PRAGMA temp_store=MEMORY")
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute("PRAGMA query_only=ON")
        if db.execute("SELECT * FROM identity").fetchall() != [(VERSION, genre, UNTIL)]:
            raise ValueError("Wrong cohort index")
        yield db


def _expression(terms: list[str], language: str) -> str:
    if not isinstance(terms, list) or not all(isinstance(term, str) for term in terms):
        raise ValueError("Expected a list of search phrases")
    if language == "english":
        words = normalize(" ".join(terms)).split()
        tokens = (w for w in words if len(w) >= 3 and w not in STOP and w not in GENERIC)
    elif language == "schinese":
        tokens = (pair for term in terms for pair in _bigrams(term))
    else:
        raise ValueError("Unsupported language")
    # Both tokenizers produce only alphanumerics. Quote even reserved FTS operators.
    return " OR ".join(f'"{token}"' for token in dict.fromkeys(tokens))


def _hit(app: int, language: str, text: str, sha: str, start: int) -> Hit:
    span = digest(text)
    key = f"g{app}-r{sha[:14]}-{span[:10]}"
    return Hit(app, language, text, sha, start, start + len(text.encode()), span, key)


def _check_app(app: int) -> None:
    if type(app) is not int or not 0 < app < 2**32:
        raise ValueError("Invalid Steam app")


def search(
    root: Path,
    genre: str,
    terms: list[str],
    *,
    language: str = "english",
    limit: int = 20,
    app: int | None = None,
) -> list[Hit]:
    """Return private leads, one best BM25 passage per distinct review."""
    if type(limit) is not int or limit < 0 or genre not in LABELS:
        raise ValueError("Invalid limit or cohort")
    if app is not None:
        _check_app(app)
    expression = _expression(terms, language)
    if not expression or not limit:
        return []
    with _open(root, genre) as db:
        # The language is one of two fixed table names. Only bound data enters MATCH.
        sql = f"SELECT rowid FROM {language} WHERE {language} MATCH ?"
        bounds = ()
        if app is not None:
            bounds = db.execute("SELECT first, stop FROM games WHERE app=?", (app,)).fetchone()
            if bounds is None:
                return []
            sql += " AND rowid >= ? AND rowid < ?"
        sql += f" ORDER BY bm25({language}), rowid"
        hits = []
        seen = set()
        for (rowid,) in db.execute(sql, (expression, *bounds)):
            doc, game, lang, sha, start, text = db.execute(
                "SELECT p.doc, d.app, d.language, d.sha, p.start, p.text "
                "FROM passages p JOIN documents d ON p.doc=d.rowid WHERE p.rowid=?",
                (rowid,),
            ).fetchone()
            if lang != language or (app is not None and game != app):
                raise ValueError("Index scope mismatch")
            if doc in seen:
                continue
            seen.add(doc)
            hits.append(_hit(game, lang, text, sha.hex(), start))
            if len(hits) == limit:
                break
        return hits


def verify(hit: Hit, capture: Path) -> Source:
    """Resolve a hit to an unchanged review and recheck its exact safe UTF-8 window."""
    _check_app(hit.app)
    if type(hit.start) is not int or type(hit.end) is not int or not 0 <= hit.start < hit.end:
        raise ValueError("Invalid passage offsets")
    for row, fetched in _reviews(capture, hit.app, []):
        if row["sha256"] != hit.sha256:
            continue
        body = row["text"].encode()
        if (
            row["created"] != row["updated"]
            or hit.language != row["language"]
            or hit.end > len(body)
            or body[hit.start : hit.end] != hit.text.encode()
            or hit != _hit(hit.app, hit.language, hit.text, hit.sha256, hit.start)
        ):
            raise ValueError("Passage does not match the archived review")
        offset = len(body[: hit.start].decode())
        choices = windows(row["text"], patch=False, chinese=hit.language == "schinese")
        if (offset, hit.text) not in choices:
            raise ValueError("Not an eligible passage")
        return source_for(f"g{hit.app}", row, fetched)
    raise ValueError("Missing archived review")


def _replay(db: sqlite3.Connection, capture: Path, games: dict[int, tuple[int, int]]) -> dict:
    """Compare every row and FTS membership with a fresh pass over the archive."""
    if db.execute("PRAGMA quick_check").fetchall() != [("ok",)]:
        raise ValueError("Database integrity check failed")
    records = db.execute(
        "SELECT p.rowid, p.doc, d.app, d.language, d.sha, p.start, p.text "
        "FROM passages p JOIN documents d ON p.doc=d.rowid ORDER BY p.rowid"
    )
    indexes = {
        lang: db.execute(f"SELECT rowid FROM {lang} ORDER BY rowid") for lang in LANGUAGES.values()
    }
    stats = {lang: dict(reviews=0, unchanged=0, documents=0, passages=0) for lang in indexes}
    pages: list[str] = []
    index = doc = 0
    ranges = db.execute("SELECT app, first, stop FROM games ORDER BY app")
    for app, (page_count, review_count) in sorted(games.items()):
        first = index + 1
        previous_pages = len(pages)
        reviews = 0
        for row, _ in _reviews(capture, app, pages):
            reviews += 1
            lang = row["language"]
            counts = stats[lang]
            counts["reviews"] += 1
            if row["updated"] != row["created"]:
                continue
            counts["unchanged"] += 1
            body = row["text"]
            sha = bytes.fromhex(row["sha256"])
            choices = windows(body, patch=False, chinese=lang == "schinese")
            for i, (pos, text) in enumerate(choices):
                if i == 0:
                    doc += 1
                    counts["documents"] += 1
                index += 1
                counts["passages"] += 1
                # Recompute the absolute byte offset independently of the writer.
                start = len(body[:pos].encode())
                expected = (index, doc, app, lang, sha, start, text)
                if next(records, None) != expected or next(indexes[lang], None) != (index,):
                    raise ValueError(f"Passage replay failed at {app}/{index}")
        if (
            next(ranges, None) != (app, first, index + 1)
            or len(pages) - previous_pages != page_count
            or reviews != review_count
        ):
            raise ValueError(f"App or review count mismatch for {app}")
    if (
        any(next(cursor, None) for cursor in (ranges, records, *indexes.values()))
        or db.execute("SELECT count(*) FROM documents").fetchone() != (doc,)
        or db.execute("SELECT count(*) FROM passages").fetchone() != (index,)
    ):
        raise ValueError("Unexpected remaining data")
    return dict(games=len(games), pages=len(pages), capture_sha256=digest("".join(pages)), **stats)


def audit(root: Path, archive: Path, by_game: Path = BY_GAME) -> dict:
    """Reconcile input and output hashes, group counts, source spans and file sizes."""
    manifest = _manifest(root)
    if manifest["by_game_sha256"] != _file_hash(by_game):
        raise ValueError("Cohort table changed")
    for genre, games in _catalog(by_game).items():
        capture = archive / ("steam" if genre == "deckbuilder" else "casual-steam")
        with _open(root, genre) as db:
            stats = _replay(db, capture, games)
        if any(manifest["genres"][genre][k] != v for k, v in stats.items()):
            raise ValueError(f"Input hashes or counts changed for {genre}")
    return manifest


def main() -> None:
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["build", "audit"])
    parser.add_argument("archive", type=Path, help="Private parent of steam and casual-steam")
    parser.add_argument("root", type=Path, help="Private index directory, new for build")
    args = parser.parse_args()
    run = build if args.action == "build" else audit
    result = run(args.root, args.archive)
    for genre, group in result["genres"].items():
        print(genre, group["english"]["passages"], group["schinese"]["passages"], group["bytes"])


if __name__ == "__main__":
    main()
