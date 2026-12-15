"""Private, write-only playtest feedback. Keep votes out of the distributed pages."""

import json
import os
import secrets
import sqlite3
import stat
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from .host import digest, verify

DATABASE = Path.home() / ".local/share/funatlas/wispwood/votes.sqlite3"
CHOICES = {"A": "Test A", "B": "Test B", "tie": "Both equally", "neither": "Neither"}


class Ballot(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)
    submission: str = Field(pattern=r"^[a-f0-9]{32}$")
    pair: str = Field(pattern=r"^[a-f0-9]{64}$")
    assignment: int = Field(ge=0, le=1)
    choice: Literal["A", "B", "tie", "neither"]
    notes: str = Field(max_length=800)


def metadata(builds):
    return [
        {"sha256": b["sha256"], "funatlas": b["used"], "successfulCalls": b["successes"]}
        for b in builds
    ]


def pair_id(games):
    return digest([g["sha256"] for g in games])


def result_for(ballot, catalog):
    """Recreate the browser export using verified build metadata only."""
    verify(ballot.pair in catalog, "Unknown pair")
    games = catalog[ballot.pair]
    return {
        "experiment": games[0].get("experiment", "FunAtlas Wispwood"),
        "pair": ballot.pair,
        "initialSeed": 733,
        "choice": CHOICES[ballot.choice],
        "notes": ballot.notes,
        "builds": {"A": games[ballot.assignment], "B": games[1 - ballot.assignment]},
    }


def from_export(result, catalog):
    """Validate a hand-delivered, original JSON export against the same catalog."""
    ballot = Ballot(
        submission=digest(result)[:32],
        pair=result["pair"],
        choice={v: k for k, v in CHOICES.items()}[result["choice"]],
        notes=result["notes"],
        assignment=catalog[result["pair"]].index(result["builds"]["A"]),
    )
    verify(digest(result_for(ballot, catalog)) == digest(result), "Invalid result")
    return ballot


class Inbox:
    def __init__(self, path: Path, catalog):
        self.path = path
        self.catalog = catalog
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        folder = path.parent.lstat()
        verify(
            stat.S_ISDIR(folder.st_mode)
            and folder.st_uid == os.geteuid()
            and not folder.st_mode & 0o077,
            "Feedback requires a private directory",
        )
        fd = os.open(path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
        os.close(fd)
        with closing(sqlite3.connect(path)) as db:
            db.execute(
                """CREATE TABLE IF NOT EXISTS votes (
                submission TEXT PRIMARY KEY, receipt TEXT UNIQUE NOT NULL,
                received TEXT NOT NULL, source TEXT NOT NULL, result TEXT NOT NULL)"""
            )

    def save(self, ballot: Ballot, *, source: Literal["browser", "chat"] = "browser"):
        result = result_for(ballot, self.catalog)
        body = json.dumps(result, ensure_ascii=False, separators=(",", ":"))
        with closing(sqlite3.connect(self.path, timeout=3)) as db, db:
            # A manual import can be followed by a retry from the old tab.
            db.execute("BEGIN IMMEDIATE")
            if ballot.notes and source == "browser":
                prior = db.execute(
                    "SELECT receipt FROM votes WHERE submission=? AND source='chat' AND result=?",
                    (digest(result)[:32], body),
                ).fetchone()
                if prior:
                    return prior[0]
            db.execute(
                """INSERT INTO votes VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(submission) DO NOTHING""",
                (
                    ballot.submission,
                    secrets.token_hex(8),
                    datetime.now(UTC).isoformat(),
                    source,
                    body,
                ),
            )
            receipt, stored = db.execute(
                "SELECT receipt, result FROM votes WHERE submission=?", (ballot.submission,)
            ).fetchone()
            verify(stored == body, "Submission already used")
            return receipt
