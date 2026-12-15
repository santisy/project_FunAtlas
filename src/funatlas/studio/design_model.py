"""Meter DeepSeek Flash without writing prompts or generated advice to the usage log."""

import os
import secrets
import sqlite3
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from ..flash import MODEL, Completion, Flash, request_digest
from .billing import CEILING, FINGERPRINT, charged, reserved

METER = Path.home() / ".local" / "share" / "funatlas" / "engine" / "usage.sqlite3"


class DesignModel:
    """Reserve before calling the provider, even with several concurrent MCP clients."""

    def __init__(self, client: Flash, path: Path = METER, daily_limit: int = CEILING) -> None:
        self.client = client
        self.path = path
        self.daily_limit = daily_limit
        path.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
        if path.parent.is_symlink() or path.is_symlink():
            raise ValueError("Choose a private usage ledger")
        os.close(os.open(path, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600))
        with closing(sqlite3.connect(path)) as db:
            db.execute("""CREATE TABLE IF NOT EXISTS requests (
                id TEXT PRIMARY KEY, utc TEXT NOT NULL, stage TEXT NOT NULL,
                digest TEXT NOT NULL, amount INTEGER NOT NULL,
                model TEXT, fingerprint TEXT, prompt INTEGER, cached INTEGER,
                generated INTEGER, ms REAL, finish TEXT)""")
            db.execute("CREATE INDEX IF NOT EXISTS usage_date ON requests(utc)")

    def __call__(self, stage: str, body: dict[str, Any]) -> Completion:
        now = datetime.now(UTC)
        digest = request_digest(body)
        ticket = secrets.token_hex(16)
        estimate = reserved(body)
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            used = db.execute(
                "SELECT coalesce(sum(amount),0) FROM requests WHERE utc >= ?",
                (now.date().isoformat(),),
            ).fetchone()[0]
            if used + estimate > self.daily_limit:
                raise RuntimeError("Daily Flash budget reached. No new request was sent.")
            db.execute(
                "INSERT INTO requests(id,utc,stage,digest,amount) VALUES(?,?,?,?,?)",
                (ticket, now.isoformat(), stage, digest, estimate),
            )
        # In a network failure the reservation stands, since billing may have occurred.
        receipt = self.client.complete(body)
        usage = receipt.usage
        with closing(sqlite3.connect(self.path)) as db, db:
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
        if receipt.finish != "stop":
            raise RuntimeError("Flash did not complete this turn. Try a shorter question.")
        return receipt
