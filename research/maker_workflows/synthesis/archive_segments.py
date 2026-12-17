"""Offline, contentless retrieval over the two authenticated review archives. Never serve this index."""

import hashlib
import os
import re
import sqlite3
import tempfile
from collections import Counter, defaultdict
from contextlib import closing, contextmanager
from functools import cache
from pathlib import Path

from funatlas.studio.genres import LABELS
from research.data_recovery import capture_depth, older_queue
from scripts.studio.field import pagination_frame as pagination
from scripts.studio.field.selection import BLOCK, BOUNDARY

from .archive import INDEX, PRIVATE, home, ix, masked
from .cohort import HERE, fingerprint, immutable, read, require
from .contrast_search import eligible

BASE = PRIVATE / "segments"
DB = BASE / "segments.sqlite"
MANIFEST = BASE / "manifest.json"
CAPTURE_HASH = "c6241ac1037bee45a9d1ad1eaff7a6d69479d3e5cd541affbdb24d93fb8fde16"
LANGUAGES = ("english", "schinese")
WIDTH = {"english": 760, "schinese": 400}
MINIMUM = {"english": 24, "schinese": 8}
EXTRA = re.compile(
    r"(?:\b(?:user\s*id|my handles?|telegram|steamcommunity|whats\s*app|instagram|reddit\.com|pastebin|gmail)\b|(?:\d[.() -]*){7,}|(?:QQ|qq|群号|群聊|加群|微信|VX)[号群:：\s]*[A-Za-z0-9])",
    re.I,
)


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def receipt():
    require(digest(capture_depth.PUBLIC) == CAPTURE_HASH, "Archive summary changed")
    record = read(capture_depth.PUBLIC)
    require(
        record["complete"] and record["total"]["cumulative_captured"] == 981295, "Incomplete census"
    )
    require(
        digest(INDEX / "manifest.json") == record["inputs"]["index_manifest_sha256"],
        "Source manifest changed",
    )
    return record


def init():
    home()
    BASE.mkdir(mode=0o700, exist_ok=True)
    require(
        BASE.resolve() == BASE.absolute()
        and BASE.stat().st_uid == os.geteuid()
        and not BASE.stat().st_mode & 0o077,
        "Bad private root",
    )
    return receipt()


def clean(hit):
    return eligible(hit) and not EXTRA.search(hit.text)


def table(genre, lang):
    require(genre in LABELS and lang in LANGUAGES, "Unknown domain")
    return genre + "_" + lang


def slices(body, language):
    """Consecutive sentence groups with a bounded overlap, stopping at explicit markup breaks."""
    width, lower = WIDTH[language], MINIMUM[language]
    begin = 0
    for edge in [*BLOCK.finditer(body), None]:
        stop = edge.start() if edge else len(body)
        if stop - begin >= lower:
            ends = [m.end() for m in BOUNDARY.finditer(body, begin, stop)]
            left = begin
            while left < stop:
                end = min(stop, left + width)
                if end < stop:
                    end = max((p for p in ends if left + width // 2 < p <= end), default=end)
                raw = body[left:end]
                text = raw.strip()
                if len(text) >= lower and sum(c.isalpha() for c in text) >= len(text) * 0.48:
                    yield left + raw.index(text), text
                if end == stop:
                    break
                restart = end - width // 4
                left = max((p for p in ends if restart <= p < end), default=restart)
        begin = edge.end() if edge else stop


def segments(row, app):
    raw, lang, sha = row["text"], row["language"], row["sha256"]
    if sha in masked() or row["created"] != row["updated"]:
        return
    previous = offset = 0
    for index, text in slices(raw, lang):
        offset += len(raw[previous:index].encode())
        previous = index
        hit = ix._hit(app, lang, text, sha, offset)
        if clean(hit):
            yield hit


def schema(db):
    db.executescript("""
    PRAGMA temp_store=MEMORY;
    PRAGMA cache_size=-98304;
    PRAGMA synchronous=OFF;
    PRAGMA journal_mode=OFF;
    CREATE TABLE docs(app INTEGER,lang TEXT,hash BLOB,stream INTEGER,page INTEGER,slot INTEGER);
    CREATE TABLE spans(doc INTEGER,extended INTEGER,offset INTEGER,stop INTEGER,hash BLOB);
    """)
    for genre in LABELS:
        for lang in LANGUAGES:
            tokenizer = "porter unicode61" if lang == "english" else "ascii"
            db.execute(
                f"CREATE VIRTUAL TABLE {table(genre, lang)} USING fts5(tokens, content='',tokenize='{tokenizer}')"
            )


class Writer:
    def __init__(self, db):
        self.db = db
        self.counts = defaultdict(Counter)
        self.digest = hashlib.sha256()

    def add(self, genre, app, row, stream=0, page=0, slot=0):
        label = "historical" if stream else "initial"
        lang = row["language"]
        channel = table(genre, lang)
        stats = self.counts[label + "-" + genre + "-" + lang]
        stats["captured"] += 1
        require(
            row["channel"] == "review" and ix.digest(row["text"]) == row["sha256"],
            "Unverified text",
        )
        if row["created"] != row["updated"]:
            stats["edited"] += 1
            return
        if row["sha256"] in masked():
            stats["withheld"] += 1
            return
        doc = None
        for hit in segments(row, app):
            tokens = " ".join(ix._bigrams(hit.text)) if lang == "schinese" else hit.text
            if not tokens:
                continue
            if doc is None:
                doc = self.db.execute(
                    "INSERT INTO docs VALUES (?,?,?,?,?,?)",
                    (app, lang, bytes.fromhex(hit.sha256), stream, page, slot),
                ).lastrowid
                stats["indexed"] += 1
            rid = self.db.execute(
                "INSERT INTO spans VALUES (?,?,?,?,?)",
                (doc, int(bool(stream)), hit.start, hit.end, bytes.fromhex(hit.span)),
            ).lastrowid
            self.db.execute(f"INSERT INTO {channel}(rowid,tokens) VALUES (?,?)", (rid, tokens))
            self.digest.update(
                f"{app} {lang} {hit.sha256} {hit.start} {hit.end} {hit.span}\n".encode()
            )
            stats["spans"] += 1
        if doc is None:
            stats["no_safe_segment"] += 1


def initial(writer, baseline):
    old = ix._manifest(INDEX)
    for genre, games in ix._catalog(ix.BY_GAME).items():
        checks = []
        for app in sorted(games):
            count = unchanged = 0
            require(baseline[app]["genre"] == genre, "Genre changed")
            for row, _ in ix._reviews(pagination.archive_path(app).parent, app, checks):
                writer.add(genre, app, row)
                count += 1
                unchanged += row["created"] == row["updated"]
            require(
                count == baseline[app]["previous_captured"]
                and unchanged == baseline[app]["previous_unchanged"],
                "Capture count mismatch",
            )
        require(
            ix.digest("".join(checks)) == old["genres"][genre]["capture_sha256"],
            "Previous page hashes changed",
        )
        print("Initial", genre, len(games), flush=True)


def historical(writer, baseline, expected):
    streams = pagination.frame()
    active = {}
    remaining = Counter(s.app for s in streams)
    counts = defaultdict(Counter)
    ledger = hashlib.sha256()
    for ordinal, s in enumerate(streams, 1):
        app = s.app
        require(s.ordinal == ordinal and s.genre == baseline[app]["genre"], "Frame changed")
        if app not in active:
            active[app] = capture_depth._history(baseline[app])
        for n, page, checksum in older_queue._pages(s):
            ledger.update(checksum.encode("ascii"))
            for pos, row in enumerate(page["records"], 1):
                if active[app].observe(row, counts[s.genre]):
                    require(row["language"] == s.language, "Wrong language")
                    writer.add(s.genre, app, row, ordinal, n, pos)
        remaining[app] -= 1
        if not remaining[app]:
            del active[app]
        if ordinal % 250 == 0:
            print("Historical", ordinal, len(streams), flush=True)
    require(
        not active and ledger.hexdigest() == expected["inputs"]["pages_sha256"],
        "Historical pages changed",
    )
    for genre, group in counts.items():
        require(
            all(
                expected["by_genre"][genre][k] == group[k]
                for k in (
                    "added",
                    "added_edited",
                    "added_unchanged",
                    "duplicate_id",
                    "changed_id",
                    "body_match",
                )
            ),
            "Historical inclusion changed",
        )


def finish(writer, expected):
    db = writer.db
    counts = {k: dict(v) for k, v in writer.counts.items()}
    by_wave = {}
    for wave in ("initial", "historical"):
        totals = Counter()
        for k, v in counts.items():
            if k.startswith(wave + "-"):
                require(
                    v["captured"]
                    == sum(
                        v.get(s, 0) for s in ("indexed", "edited", "withheld", "no_safe_segment")
                    ),
                    "Unassigned record",
                )
                totals.update(v)
        key, unchanged = (
            ("previous_captured", "previous_unchanged")
            if wave == "initial"
            else ("added", "added_unchanged")
        )
        require(
            totals["captured"] == expected["total"][key]
            and totals["captured"] - totals["edited"] == expected["total"][unchanged],
            "Totals changed",
        )
        by_wave[wave] = dict(totals)
    db.execute("CREATE UNIQUE INDEX documents_by_hash ON docs(app,hash)")
    db.execute("CREATE INDEX spans_by_document ON spans(doc)")
    for genre in LABELS:
        for lang in LANGUAGES:
            channel = table(genre, lang)
            db.execute(f"INSERT INTO {channel}({channel}) VALUES ('optimize')")
            db.execute(f"INSERT INTO {channel}({channel}) VALUES ('integrity-check')")
            count = db.execute(f"SELECT count(*) FROM {channel}").fetchone()[0]
            require(
                count
                == sum(
                    v.get("spans", 0)
                    for k, v in counts.items()
                    if k.endswith("-" + genre + "-" + lang)
                ),
                "Missing postings",
            )
    require(db.execute("PRAGMA quick_check").fetchall() == [("ok",)], "Corrupt index")
    return dict(
        inputs=CAPTURE_HASH,
        policy=digest(HERE / "archive-routing.md"),
        builder=digest(HERE / "archive_segments.py"),
        masks=fingerprint(sorted(masked())),
        counts=counts,
        waves=by_wave,
        ordered_segments=writer.digest.hexdigest(),
    )


def build():
    expected = init()
    require(not DB.exists() and not MANIFEST.exists(), "Use a fresh path")
    baseline = capture_depth._baseline()
    with tempfile.TemporaryDirectory(dir=BASE) as directory:
        path = Path(directory) / "build.sqlite"
        with closing(sqlite3.connect(path)) as db:
            path.chmod(0o600)
            schema(db)
            writer = Writer(db)
            initial(writer, baseline)
            historical(writer, baseline, expected)
            item = finish(writer, expected)
            db.commit()
        item["database"] = digest(path)
        os.link(path, DB)
    immutable(MANIFEST, item)
    print("Finished", item["waves"], flush=True)


@cache
def checked(info):
    return digest(DB)


@contextmanager
def opened():
    init()
    older_queue._check_target(DB, private=True)
    older_queue._check_target(MANIFEST, private=True)
    saved = read(MANIFEST)
    stat = DB.stat()
    require(
        stat.st_nlink == 1
        and saved["database"]
        == checked((stat.st_ino, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns))
        and saved["inputs"] == CAPTURE_HASH
        and saved["builder"] == digest(HERE / "archive_segments.py")
        and saved["masks"] == fingerprint(sorted(masked())),
        "Private index drift",
    )
    with closing(sqlite3.connect(DB.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute("PRAGMA temp_store=MEMORY")
        db.execute("PRAGMA query_only=ON")
        yield db


if __name__ == "__main__":
    build()
