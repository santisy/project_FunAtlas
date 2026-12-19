"""Project-local evidence challenges. Only the operator can activate or withdraw a change."""

import json
import os
import sqlite3
from collections import defaultdict
from collections.abc import Iterator
from contextlib import closing, contextmanager
from dataclasses import replace
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from typing import Any, Literal, Protocol, Self

from mcp.server import MCPServer
from pydantic import Field, TypeAdapter, field_validator, model_validator

from .mcp import QUEUE, READ, checked_input
from .pack import Pack
from .replay_limits import RecoveryNote
from .revision_types import ReviewNote, ReviewState
from .service import Library
from .sources import Digest, Key, Record

Category = Literal["scope", "source", "outdated", "conflict", "playtest"]
Decision = Literal["attach", "exclude", "dismiss", "withdraw"]
Status = Literal["pending", "attach", "exclude", "dismiss", "withdraw"]
DEFAULT = Path.home() / ".local" / "share" / "funatlas" / "projects"
SCHEMA = """
CREATE TABLE IF NOT EXISTS submissions (
    id TEXT PRIMARY KEY, edition TEXT NOT NULL, evidence TEXT NOT NULL, category TEXT NOT NULL,
    build TEXT, observation TEXT NOT NULL, report_sha256 TEXT
);
CREATE INDEX IF NOT EXISTS submitted_edition ON submissions(edition);
CREATE TABLE IF NOT EXISTS replays (
    id TEXT PRIMARY KEY REFERENCES submissions(id),
    runtime TEXT NOT NULL, trace TEXT NOT NULL, move INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS recoveries (
    id TEXT PRIMARY KEY REFERENCES replays(id), recovery TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS events (
    seq INTEGER PRIMARY KEY, id TEXT NOT NULL REFERENCES submissions(id),
    step INTEGER NOT NULL, status TEXT NOT NULL, shared INTEGER NOT NULL, utc TEXT NOT NULL,
    UNIQUE(id,step)
);
CREATE VIEW IF NOT EXISTS latest AS
    SELECT s.*,e.seq,e.step,e.status,e.shared,e.utc FROM submissions s
    JOIN events e ON s.id=e.id
    WHERE e.step=(SELECT max(step) FROM events WHERE id=s.id);
"""


class Submission(Record):
    """A build observation is a claim by the submitting client, never a verified game fact."""

    evidence: Key
    category: Category
    observation: str = Field(min_length=8, max_length=500)
    build: Key | None = None
    report_sha256: Digest | None = None

    @field_validator("observation")
    @classmethod
    def plain(cls, value: str) -> str:
        text = " ".join(value.split())
        if len(text) < 8 or not text.isprintable():
            raise ValueError("Supply a short plain-text observation")
        return text

    @model_validator(mode="after")
    def check_build(self) -> Self:
        if (self.category == "playtest" or self.report_sha256) and not self.build:
            raise ValueError("Identify the observed build with an opaque slug")
        return self


class Receipt(Record):
    id: Key
    evidence: Key
    status: Status
    step: int
    shared: bool


class ReplayLink(Record):
    """Browser checks recorded by a trusted playtest process, never supplied by a tool client."""

    runtime: Digest
    trace: Digest
    move: int = Field(strict=True, ge=1, le=160)
    recovery: Digest | None = Field(default=None, exclude_if=lambda value: value is None)


class Item(Receipt):
    """Only the local operator can read these fields."""

    category: Category
    observation: str
    build: Key | None
    report_sha256: Digest | None
    replay: ReplayLink | None = None
    utc: str


def code(value: object) -> str:
    return sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def receipt(row: sqlite3.Row) -> Receipt:
    return Receipt.model_validate({key: row[key] for key in Receipt.model_fields})


class ProjectSource(Protocol):
    """A local project binds to a release. No database pool or encoder is required."""

    @property
    def edition(self) -> str: ...

    @property
    def pack(self) -> Pack: ...


class Project:
    """A trusted launch-time scope, orthogonal to the immutable evidence edition."""

    def __init__(self, lib: ProjectSource, slug: str, root: Path = DEFAULT) -> None:
        self.slug = TypeAdapter(Key).validate_python(slug)
        self.edition = lib.edition
        self.evidence = lib.pack.apps.keys()
        self.path = root / (self.slug + ".sqlite3")
        root.mkdir(mode=0o700, parents=True, exist_ok=True)
        if root.is_symlink() or root.stat().st_mode & 0o077 or root.stat().st_uid != os.getuid():
            raise ValueError("Use a private, owner-only project directory")
        fd = os.open(self.path, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
        try:
            info = os.fstat(fd)
            if info.st_nlink != 1 or info.st_mode & 0o077 or info.st_uid != os.getuid():
                raise ValueError("Expected an owner-only project database")
        finally:
            os.close(fd)
        with closing(sqlite3.connect(self.path)) as db:
            db.executescript(SCHEMA)

    @contextmanager
    def open(self, *, write: bool = False) -> Iterator[sqlite3.Connection]:
        with closing(sqlite3.connect(self.path, timeout=15)) as db, db:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            yield db

    def _current(self, db: sqlite3.Connection, identifier: str) -> Receipt:
        row = db.execute(
            "SELECT id,evidence,status,step,shared FROM latest WHERE id=? AND edition=?",
            (identifier, self.edition),
        ).fetchone()
        if not row:
            raise ValueError("Unknown feedback receipt for this project and edition")
        return receipt(row)

    def status(self, identifier: str) -> Receipt:
        with self.open() as db:
            return self._current(db, identifier)

    def submit(self, item: Submission, *, replay: ReplayLink | None = None) -> Receipt:
        if item.evidence not in self.evidence:
            raise ValueError("Choose a specific evidence key from the active edition")
        fields = {"edition": self.edition, **item.model_dump()}
        identity: list[object] = [self.slug, fields]
        if replay:
            if (
                item.category != "playtest"
                or not item.report_sha256
                or item.build != "build-" + replay.runtime[:32]
            ):
                raise ValueError("Inconsistent measured build")
            identity.append(replay.model_dump())
        identifier = "r" + code(identity)[:28]
        with self.open(write=True) as db:
            if db.execute("SELECT 1 FROM submissions WHERE id=?", (identifier,)).fetchone():
                return self._current(db, identifier)
            if (
                db.execute(
                    "SELECT count(*) FROM latest WHERE edition=? AND status='pending'",
                    (self.edition,),
                ).fetchone()[0]
                >= 200
            ):
                raise ValueError("Review pending feedback before adding further observations")
            db.execute(
                """INSERT INTO submissions(id,edition,evidence,category,build,observation,report_sha256)
                        VALUES(:id,:edition,:evidence,:category,:build,:observation,:report_sha256)""",
                {**fields, "id": identifier},
            )
            if replay:
                db.execute(
                    "INSERT INTO replays(id,runtime,trace,move) VALUES(?,?,?,?)",
                    (identifier, replay.runtime, replay.trace, replay.move),
                )
                if replay.recovery:
                    db.execute(
                        "INSERT INTO recoveries(id,recovery) VALUES(?,?)",
                        (identifier, replay.recovery),
                    )
            db.execute(
                "INSERT INTO events(id,step,status,shared,utc) VALUES(?,1,'pending',0,?)",
                (identifier, datetime.now(UTC).isoformat()),
            )
            return self._current(db, identifier)

    def decide(
        self, identifier: str, step: int, action: Decision, *, share: bool = False
    ) -> Receipt:
        """An approval is scoped to this edition. Duplicate or stale approvals fail closed."""
        if share and action != "attach":
            raise ValueError("Only an attached observation can be shared")
        with self.open(write=True) as db:
            current = self._current(db, identifier)
            allowed = {
                "pending": {"attach", "exclude", "dismiss"},
                "attach": {"withdraw"},
                "exclude": {"withdraw"},
            }
            if current.step != step or action not in allowed.get(current.status, set()):
                raise ValueError("Stale or invalid decision. Check the most recent state")
            db.execute(
                "INSERT INTO events(id,step,status,shared,utc) VALUES(?,?,?,?,?)",
                (identifier, step + 1, action, int(share), datetime.now(UTC).isoformat()),
            )
            return self._current(db, identifier)

    def entries(self, *, history: bool = False) -> list[Item]:
        sql = (
            "SELECT s.*,e.* FROM submissions s JOIN events e ON s.id=e.id"
            if history
            else "SELECT * FROM latest"
        )
        with self.open() as db:
            data = db.execute(
                "SELECT t.*,r.runtime,r.trace,r.move,c.recovery FROM (" + sql + ") t "
                "LEFT JOIN replays r ON r.id=t.id LEFT JOIN recoveries c ON c.id=t.id "
                "WHERE t.edition=? ORDER BY t.seq",
                (self.edition,),
            )
            items = []
            for row in data:
                fields = {k: row[k] for k in Item.model_fields if k != "replay"}
                if row["runtime"]:
                    fields["replay"] = {k: row[k] for k in ReplayLink.model_fields}
                items.append(Item.model_validate(fields))
            return items

    def __call__(self) -> ReviewState:
        # A pending or dismissed report never changes the active retrieval revision.
        with self.open() as db:
            events = db.execute(
                """SELECT e.seq,e.id,e.status,e.shared FROM events e JOIN submissions s
                             ON e.id=s.id WHERE s.edition=? AND e.status IN ('attach','exclude','withdraw')
                             ORDER BY e.seq""",
                (self.edition,),
            ).fetchall()
            active = db.execute(
                """SELECT t.*,r.move AS recovery_move FROM latest t
                   LEFT JOIN (SELECT id,move FROM replays JOIN recoveries USING (id)) r
                          ON r.id=t.id AND t.shared=1
                   WHERE t.edition=? AND t.status IN ('attach','exclude') ORDER BY t.seq""",
                (self.edition,),
            ).fetchall()
        if not events:
            return ReviewState()
        excluded: set[str] = set()
        notes: dict[str, list[ReviewNote]] = defaultdict(list)
        for row in active:
            key = row["evidence"]
            if key not in self.evidence:
                raise ValueError("Missing reviewed evidence")
            if row["status"] == "exclude":
                excluded.add(key)
            else:
                item = ReviewNote(
                    id=row["id"], text=row["observation"], share_with_model=bool(row["shared"])
                )
                if row["recovery_move"] is not None:
                    item = RecoveryNote(**item.model_dump(), latest_move=row["recovery_move"])
                notes[key].append(item)
        return ReviewState(
            revision=code([self.slug, self.edition, [tuple(r) for r in events]]),
            excluded=sorted(excluded),
            notes=dict(notes),
        )


def enable(lib: Library) -> Library:
    """No project, no storage and no write tools. The client cannot select a different path."""
    slug = os.environ.get("FUNATLAS_PROJECT")
    return replace(lib, reviews=Project(lib, slug)) if slug else lib


def register(server: MCPServer[Any], lib: Library) -> None:
    project = lib.reviews
    if not isinstance(project, Project):
        return

    @server.tool(annotations=QUEUE)
    @checked_input
    def submit_feedback(
        evidence: Key,
        category: Category,
        observation: str,
        build: Key | None = None,
        report_sha256: Digest | None = None,
    ) -> Receipt:
        """With project permission, queue a local challenge or playtest observation about one evidence key. Use an opaque build slug for playtests. No secrets or personal details. A separate operator reviews it before it can affect suggestions. Sending an identical report is safe."""
        return project.submit(
            Submission(
                evidence=evidence,
                category=category,
                observation=observation,
                build=build,
                report_sha256=report_sha256,
            )
        )

    @server.tool(annotations=READ)
    @checked_input
    def feedback_status(id: Key) -> Receipt:
        """Read the status and review step for a feedback receipt. No private text is returned."""
        return project.status(id)
