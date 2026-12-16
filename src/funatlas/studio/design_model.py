"""Meter DeepSeek Flash without writing prompts or generated advice to the usage log."""

import os
import re
import secrets
import sqlite3
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from ..flash import MODEL, Completion, Flash, request_digest
from .billing import CEILING, FINGERPRINT, SCALE, charged, reserved

METER = Path.home() / ".local" / "share" / "funatlas" / "engine" / "usage.sqlite3"


def daily_ceiling() -> int:
    """Keep the conservative default. Only a trusted process sets an explicit daily cap."""
    value = os.getenv("FUNATLAS_DAILY_CNY")
    if value is None:
        return CEILING
    if not re.fullmatch(r"[0-9]{1,7}(?:\.[0-9]{1,2})?", value):
        raise ValueError("FUNATLAS_DAILY_CNY must be a nonnegative yuan amount in cents.")
    yuan, _, cents = value.partition(".")
    return int(yuan) * SCALE + int(cents.ljust(2, "0")) * (SCALE // 100)


def _usage_index(db: sqlite3.Connection) -> None:
    """Upgrade existing ledgers atomically, including reservations from older clients."""
    db.execute("BEGIN IMMEDIATE")
    db.execute("CREATE TABLE IF NOT EXISTS totals(day TEXT PRIMARY KEY, used INTEGER NOT NULL)")
    # A single SUM over tens of thousands of receipts per reservation would hold
    # the global writer lock too long. Apply deltas in the receipt transaction.
    if not db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='trigger' AND name='charge_reserved'"
    ).fetchone():
        db.execute("DELETE FROM totals")
        db.execute(
            "INSERT INTO totals SELECT substr(utc,1,10),sum(amount) FROM requests GROUP BY 1"
        )
        db.execute("""CREATE TRIGGER charge_reserved AFTER INSERT ON requests BEGIN
            INSERT INTO totals VALUES(substr(new.utc,1,10),new.amount)
            ON CONFLICT(day) DO UPDATE SET used=used+excluded.used;
            END""")
        db.execute("""CREATE TRIGGER charge_final AFTER UPDATE OF amount,utc ON requests BEGIN
            UPDATE totals SET used=used-old.amount WHERE day=substr(old.utc,1,10);
            INSERT INTO totals VALUES(substr(new.utc,1,10),new.amount)
            ON CONFLICT(day) DO UPDATE SET used=used+excluded.used;
            END""")
        db.execute("""CREATE TRIGGER charge_removed AFTER DELETE ON requests BEGIN
            UPDATE totals SET used=used-old.amount WHERE day=substr(old.utc,1,10);
            END""")


def _used(db: sqlite3.Connection, now: datetime) -> int:
    row = db.execute(
        "SELECT coalesce(sum(used),0) FROM totals WHERE day >= ?",
        (now.date().isoformat(),),
    ).fetchone()
    return int(row[0])


def committed_today(path: Path) -> int:
    """Read the local ceiling usage, including outstanding reservations. Never reserve a call."""
    if path.is_symlink() or path.parent.is_symlink():
        raise ValueError("Choose a private usage ledger")
    if not path.exists():
        return 0
    now = datetime.now(UTC)
    with closing(sqlite3.connect(path.absolute().as_uri() + "?mode=ro", uri=True, timeout=2)) as db:
        if db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='trigger' AND name='charge_reserved'"
        ).fetchone():
            return _used(db, now)
        # Older meters acquire the daily index on the first write by a current client.
        return int(
            db.execute(
                "SELECT coalesce(sum(amount),0) FROM requests WHERE utc >= ?",
                (now.date().isoformat(),),
            ).fetchone()[0]
        )


class DesignModel:
    """Reserve before calling the provider, even with several concurrent MCP clients."""

    def __init__(self, client: Flash, path: Path = METER, daily_limit: int | None = None) -> None:
        self.client = client
        self.path = path
        self.daily_limit = daily_ceiling() if daily_limit is None else daily_limit
        path.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
        if path.parent.is_symlink() or path.is_symlink():
            raise ValueError("Choose a private usage ledger")
        os.close(os.open(path, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600))
        with closing(sqlite3.connect(path, timeout=45)) as db, db:
            db.execute("""CREATE TABLE IF NOT EXISTS requests (
                id TEXT PRIMARY KEY, utc TEXT NOT NULL, stage TEXT NOT NULL,
                digest TEXT NOT NULL, amount INTEGER NOT NULL,
                model TEXT, fingerprint TEXT, prompt INTEGER, cached INTEGER,
                generated INTEGER, ms REAL, finish TEXT)""")
            db.execute("CREATE INDEX IF NOT EXISTS usage_date ON requests(utc)")
            _usage_index(db)

    def __call__(self, stage: str, body: dict[str, Any]) -> Completion:
        receipt = self.measure(stage, body)
        if receipt.finish != "stop":
            raise RuntimeError("Flash did not complete this turn. Try a shorter question.")
        return receipt

    def check_reservation(self, db: sqlite3.Connection, now: datetime, estimate: int) -> None:
        """Apply ceilings while holding the same write lock as the reservation."""
        if _used(db, now) + estimate > self.daily_limit:
            raise RuntimeError("Daily Flash budget reached. No new request was sent.")

    def measure(self, stage: str, body: dict[str, Any]) -> Completion:
        """Account for truncated batches too. No incomplete text may become an answer."""
        now = datetime.now(UTC)
        digest = request_digest(body)
        ticket = secrets.token_hex(16)
        estimate = reserved(body)
        with closing(sqlite3.connect(self.path, timeout=45)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            self.check_reservation(db, now, estimate)
            db.execute(
                "INSERT INTO requests(id,utc,stage,digest,amount) VALUES(?,?,?,?,?)",
                (ticket, now.isoformat(), stage, digest, estimate),
            )
        # In a network failure the reservation stands, since billing may have occurred.
        receipt = self.client.complete(body)
        usage = receipt.usage
        with closing(sqlite3.connect(self.path, timeout=45)) as db, db:
            db.execute(
                """UPDATE requests SET amount=?, model=?, fingerprint=?, prompt=?, cached=?,
                generated=?, ms=?, finish=? WHERE id=?""",
                (
                    charged(receipt),
                    receipt.model,
                    receipt.fingerprint,
                    usage.prompt_tokens,
                    usage.prompt_cache_hit_tokens,
                    usage.completion_tokens,
                    receipt.ms,
                    receipt.finish,
                    ticket,
                ),
            )
        if receipt.model != MODEL or receipt.fingerprint != FINGERPRINT:
            raise RuntimeError("The provider returned a different Flash deployment.")
        if receipt.input_sha256 != digest or charged(receipt) > estimate:
            raise RuntimeError("The model receipt failed validation.")
        return receipt
