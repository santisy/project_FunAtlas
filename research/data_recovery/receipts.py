"""Content-addressed, private Flash receipts with durable reservations and offline replay."""

import json
import os
import re
import sqlite3
from collections import Counter
from contextlib import closing, contextmanager
from hashlib import sha256
from pathlib import Path
from threading import Lock
from typing import Any

from funatlas.flash import MODEL, Completion, Flash, FlashHTTPError, request_digest
from funatlas.studio.billing import FINGERPRINT, SCALE, charged, reserved
from funatlas.studio.design_model import DesignModel

from .restore import ROOT

STAGES = "data05-"
DB = ROOT / "private" / "flash.sqlite"
TARIFF = {"miss": 100, "hit": 2, "output": 400, "units_per_cny": SCALE}
SCHEMA = """CREATE TABLE IF NOT EXISTS calls(
 key TEXT PRIMARY KEY, stage TEXT NOT NULL, body TEXT NOT NULL,
 status TEXT NOT NULL, raw TEXT, response_hash TEXT, units INTEGER NOT NULL,
 reservation INTEGER NOT NULL
) WITHOUT ROWID"""


def canonical(data: Any) -> bytes:
    return json.dumps(
        data, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False
    ).encode()


def digest(raw: bytes) -> str:
    return sha256(raw).hexdigest()


def private_root(folder: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    if (
        folder.is_symlink()
        or folder.resolve() != folder.absolute()
        or folder.stat().st_mode & 0o077
        or folder.stat().st_uid != os.geteuid()
    ):
        raise ValueError("Expected a private, operator-owned directory")


def priced(reply: Completion) -> int:
    usage = reply.usage
    return (
        (usage.prompt_tokens - usage.prompt_cache_hit_tokens) * TARIFF["miss"]
        + usage.prompt_cache_hit_tokens * TARIFF["hit"]
        + usage.completion_tokens * TARIFF["output"]
    )


def unpack(row: sqlite3.Row) -> Completion:
    if row["status"] != "complete" or digest(row["raw"].encode()) != row["response_hash"]:
        raise ValueError("Missing or damaged response")
    result = Completion.model_validate_json(row["raw"])
    if (
        result.input_sha256 != row["body"]
        or result.model != MODEL
        or result.fingerprint != FINGERPRINT
        or row["units"] != priced(result)
        or charged(result) > row["reservation"]
    ):
        raise ValueError("Wrong deployment, cost or response binding")
    return result


class Cache:
    """Two processes cannot submit the same in-flight request. Failures stay visible."""

    def __init__(self, meter: DesignModel | None = None, path: Path = DB):
        self.path = path
        self.meter = meter
        self.lock = Lock()
        self.calls: dict[str, tuple[str, int, str]] = {}
        private_root(path.parent)
        if path.is_symlink():
            raise ValueError("Do not follow ledger links")
        if not path.exists() and meter is None:
            raise ValueError("No offline receipts")
        if meter:
            with self.db(write=True) as db:
                db.execute("PRAGMA journal_mode=WAL")
                db.execute(SCHEMA)
            path.chmod(0o600)

    @contextmanager
    def db(self, *, write=False):
        mode = "rwc" if write else "ro"
        with (
            closing(
                sqlite3.connect(
                    self.path.absolute().as_uri() + "?mode=" + mode, uri=True, timeout=40
                )
            ) as db,
            db,
        ):
            db.row_factory = sqlite3.Row
            yield db

    def get(self, stage: str, body: dict) -> Completion:
        if not re.fullmatch("[a-z0-9-]{1,38}", stage) or body.get("model") != MODEL:
            raise ValueError("Bad stage or model")
        key = request_digest(body)
        with self.db(write=bool(self.meter)) as db:
            if self.meter:
                db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT * FROM calls WHERE key=?", (key,)).fetchone()
            if row:
                if (
                    row["body"] != key
                    or row["stage"] != stage
                    or row["reservation"] != reserved(body)
                ):
                    raise ValueError("Wrong receipt label or digest")
                if row["status"] != "complete":
                    raise RuntimeError("Prior reservation requires reconciliation")
                response = unpack(row)
            elif self.meter:
                db.execute(
                    "INSERT INTO calls VALUES(?,?,?,'pending',NULL,NULL,0,?)",
                    (key, stage, key, reserved(body)),
                )
                response = None
            else:
                raise ValueError("Offline receipt not found")
        if response is None:
            if self.meter is None:
                raise ValueError("Missing provider")
            try:
                response = self.meter.measure(STAGES + stage, body)
            except Exception as error:
                problem = (
                    f"http-{error.status}" if isinstance(error, FlashHTTPError) else "unsettled"
                )
                with self.db(write=True) as db:
                    db.execute("UPDATE calls SET status=? WHERE key=?", (problem, key))
                raise
            raw = response.model_dump_json()
            with self.db(write=True) as db:
                db.execute(
                    "UPDATE calls SET raw=?,units=?,status='complete',response_hash=? WHERE key=? AND status='pending'",
                    (raw, priced(response), digest(raw.encode()), key),
                )
                response = unpack(db.execute("SELECT * FROM calls WHERE key=?", (key,)).fetchone())
        with self.lock:
            self.calls[key] = (stage, priced(response), response.finish)
        return response

    def summary(self):
        with self.lock:
            calls = list(self.calls.values())
        return {
            "distinct": len(calls),
            "stages": dict(Counter(r[0] for r in calls)),
            "estimated_cny": sum(r[1] for r in calls) / SCALE,
            "nonstop": sum(r[2] != "stop" for r in calls),
        }


@contextmanager
def session(live: bool, path: Path = DB):
    if live:
        with Flash() as provider:
            yield Cache(DesignModel(provider), path)
    else:
        yield Cache(None, path)
