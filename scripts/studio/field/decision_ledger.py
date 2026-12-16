"""One durable spending limit across Google jobs, workers, restarts and failed calls."""

import json
import os
import re
import sqlite3
import time
from contextlib import closing, contextmanager
from hashlib import sha256
from pathlib import Path

from funatlas.studio.reader import no_duplicates

from .decision_cloud import MODEL, CloudError

# The global Standard price is $0.10 per 1M text input tokens. Account in
# tenths of a microdollar, exactly one unit per input token, without credits.
UNITS = 10_000_000
LIMIT = 100 * UNITS
MAX_INPUT = 262_144
LEDGER = Path.home() / ".local/share/funatlas/engine/decision-2.sqlite3"
VERSION = "decision-2-global-standard-2026-12-16"
INTERVAL_NS = 75_000_000
# Schedule by serialized input size as well as request count. The proxy affects
# throughput only. Every attempt still reserves the deployment maximum.
# In the first run, bursts reached about 245k tokens/minute while the
# effective rate across cooldowns was about 140k. Smooth the offered load.
PER_BYTE_NS = 107_000
COOLDOWN_NS = 70_000_000_000
SLOW_NS = 120_000_000_000
PACE = """CREATE TABLE IF NOT EXISTS pacing(
 id INTEGER PRIMARY KEY CHECK(id=1), next_ns INTEGER NOT NULL, slow_until_ns INTEGER NOT NULL
)"""
SCHEMA = """
CREATE TABLE account(
 id INTEGER PRIMARY KEY CHECK(id=1), version TEXT NOT NULL, cap INTEGER NOT NULL,
 used INTEGER NOT NULL CHECK(used>=0 AND used<=cap), stopped INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE calls(
 id INTEGER PRIMARY KEY, digest TEXT NOT NULL, stage TEXT NOT NULL,
 ts INTEGER NOT NULL, status TEXT NOT NULL, units INTEGER NOT NULL,
 elapsed_ms INTEGER, content BLOB, checksum TEXT
);
CREATE INDEX lookup ON calls(digest,id DESC);
CREATE UNIQUE INDEX once_only ON calls(digest) WHERE status IN ('ok','pending');
"""


class BudgetStop(RuntimeError):
    """All new sends stop when the worst-case charge could exceed the limit."""


def decode(raw):
    return json.loads(raw, object_pairs_hook=no_duplicates)


def tokens(raw: bytes) -> int:
    obj = decode(raw)
    usage = obj["usage"]
    n = usage["total_input_tokens"]
    if (
        type(n) is not int
        or not 0 < n <= MAX_INPUT
        or type(usage["total_output_tokens"]) is not int
        or usage["total_output_tokens"] != 0
        or type(usage["total_tokens"]) is not int
        or usage["total_tokens"] != n
        or obj.get("model", MODEL) != MODEL
    ):
        raise ValueError("Inconsistent Decision usage")
    return n


def usd(amount):
    return f"{amount // UNITS}.{amount % UNITS:07d}"


def initialize(path=LEDGER):
    """Explicit, exclusive creation so a restart can never silently reset an account."""
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    check_path(path, creating=True)
    with path.open("xb"):
        path.chmod(0o600)
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("PRAGMA journal_mode=WAL")
        db.executescript(SCHEMA)
        db.execute("INSERT INTO account VALUES(1,?,?,0,0)", (VERSION, LIMIT))


def check_path(path, *, creating=False):
    if path.resolve() != path.absolute() or path.is_symlink():
        raise ValueError("Expected a private ledger")
    for p in [path.parent] if creating else [path.parent, path]:
        meta = p.stat()
        if meta.st_uid != os.geteuid() or meta.st_mode & 0o077:
            raise ValueError("Expected a private operator-owned ledger")
    if not creating and (not path.is_file() or path.stat().st_nlink != 1):
        raise ValueError("Expected a single regular ledger")


def receipt(row):
    raw = row["content"]
    if (
        row["status"] != "ok"
        or not isinstance(raw, bytes)
        or sha256(raw).hexdigest() != row["checksum"]
        or tokens(raw) != row["units"]
    ):
        raise ValueError("Bad Decision receipt")
    return raw


def next_slot(db, now, size):
    """Share a clock between live workers. Replays consume neither money nor time slots."""
    db.execute(PACE)
    db.execute("INSERT OR IGNORE INTO pacing VALUES(1,0,0)")
    previous, slow_until = db.execute("SELECT next_ns,slow_until_ns FROM pacing").fetchone()
    send_at = max(previous, now)
    gap = max(INTERVAL_NS, PER_BYTE_NS * size) * (2 if now < slow_until else 1)
    db.execute("UPDATE pacing SET next_ns=? WHERE id=1", (send_at + gap,))
    return send_at


class Ledger:
    def __init__(self, path=LEDGER):
        self.path = path
        check_path(path)
        self.original = path.stat()
        with self.db() as db:
            db.execute("BEGIN")
            account = db.execute("SELECT * FROM account WHERE id=1").fetchone()
            if not account or (account["version"], account["cap"]) != (VERSION, LIMIT):
                raise ValueError("Wrong Decision account or tariff")
            total = 0
            for row in db.execute("SELECT * FROM calls"):
                status = row["status"]
                if status == "ok":
                    receipt(row)
                elif row["units"] != MAX_INPUT or (
                    status not in {"pending", "invalid", "unsettled"}
                    and not re.fullmatch(r"http-[1-5][0-9]{2}", status)
                ):
                    raise ValueError("Invalid Decision ledger status or reservation")
                total += row["units"]
            if total != account["used"] or total > LIMIT:
                raise ValueError("Decision ledger does not reconcile")

    @contextmanager
    def db(self, write=False):
        if not os.path.samestat(self.original, self.path.stat()):
            raise ValueError("Decision ledger replaced during work")
        with (
            closing(
                sqlite3.connect(
                    self.path.absolute().as_uri() + "?mode=" + ("rw" if write else "ro"),
                    uri=True,
                    timeout=35,
                )
            ) as conn,
            conn,
        ):
            conn.row_factory = sqlite3.Row
            if write:
                conn.execute("PRAGMA synchronous=FULL")
                conn.execute("BEGIN IMMEDIATE")
            yield conn

    def _reserve(self, key, stage, live, size):
        stopped = False
        with self.db(live) as db:
            row = db.execute(
                "SELECT * FROM calls WHERE digest=? ORDER BY id DESC LIMIT 1", (key,)
            ).fetchone()
            if row:
                if row["status"] == "ok":
                    return None, receipt(row), 0
                if not re.fullmatch(r"http-[1-5][0-9]{2}", row["status"]):
                    raise RuntimeError("Unresolved prior call requires reconciliation")
            if not live:
                raise ValueError("Missing offline Decision receipt")
            accepted = db.execute(
                """UPDATE account SET used=used+?
                WHERE id=1 AND stopped=0 AND version=? AND cap=? AND used<=cap-?""",
                (MAX_INPUT, VERSION, LIMIT, MAX_INPUT),
            )
            if accepted.rowcount != 1:
                db.execute("UPDATE account SET stopped=1")
                stopped = True
            else:
                record = db.execute(
                    "INSERT INTO calls(digest,stage,ts,status,units) VALUES(?,?,?,'pending',?)",
                    (key, stage, time.time_ns(), MAX_INPUT),
                )
                return record.lastrowid, None, next_slot(db, time.time_ns(), size)
        if stopped:
            raise BudgetStop("Global Decision 2 budget reached. No more calls allowed.")

    def _wait(self, send_at, size):
        # A rate limit in another process invalidates earlier slots, even
        # reservations made before the server reported the first rejection.
        while True:
            delay = send_at - time.time_ns()
            if delay > 0:
                time.sleep(delay / 1_000_000_000)
            with self.db() as db:
                slow = db.execute("SELECT slow_until_ns FROM pacing WHERE id=1").fetchone()[0]
            if send_at >= slow - SLOW_NS:
                return
            with self.db(True) as db:
                send_at = next_slot(db, time.time_ns(), size)

    def _finish(self, ident, key, status, amount, start, raw=None):
        with self.db(True) as db:
            changed = db.execute(
                """UPDATE calls SET status=?,units=?,elapsed_ms=?,content=?,checksum=?
                WHERE id=? AND digest=? AND status='pending' AND units=?""",
                (
                    status,
                    amount,
                    (time.monotonic_ns() - start) // 1_000_000,
                    raw,
                    sha256(raw).hexdigest() if raw else None,
                    ident,
                    key,
                    MAX_INPUT,
                ),
            )
            if changed.rowcount != 1:
                raise RuntimeError("Duplicate settlement")
            if status == "http-429":
                now = time.time_ns()
                db.execute(
                    "UPDATE pacing SET next_ns=max(next_ns,?),slow_until_ns=?",
                    (now + COOLDOWN_NS, now + COOLDOWN_NS + SLOW_NS),
                )
            db.execute("UPDATE account SET used=used-? WHERE id=1", (MAX_INPUT - amount,))

    def call(self, stage, body, client=None):
        if not re.fullmatch(r"[a-z0-9-]{1,36}", stage):
            raise ValueError("Bad Decision stage")
        data = decode(body)
        if data.get("model") != MODEL or not isinstance(data.get("input"), str):
            raise ValueError("Expected the pinned text deployment")
        key = sha256(body).hexdigest()
        size = len(body)
        ident, cached, send_at = self._reserve(key, stage, client is not None, size)
        if cached is not None:
            return cached
        self._wait(send_at, size)
        start = time.monotonic_ns()
        try:
            raw = client.decide(body)
        except CloudError as error:
            self._finish(
                ident, key, f"http-{error.code}" if error.code else "unsettled", MAX_INPUT, start
            )
            raise
        except Exception:
            self._finish(ident, key, "unsettled", MAX_INPUT, start)
            raise
        try:
            actual = tokens(raw)
        except (TypeError, KeyError, ValueError, AttributeError, RecursionError):
            self._finish(ident, key, "invalid", MAX_INPUT, start, raw)
            raise ValueError("Unverified Decision usage. Full reservation kept.") from None
        self._finish(ident, key, "ok", actual, start, raw)
        return raw

    def summary(self):
        with self.db() as db:
            db.execute("BEGIN")
            counts = {
                r[0]: r[1] for r in db.execute("SELECT status,count(*) FROM calls GROUP BY status")
            }
            used, stopped = db.execute("SELECT used,stopped FROM account WHERE id=1").fetchone()
        held = (sum(counts.values()) - counts.get("ok", 0)) * MAX_INPUT
        return dict(
            status=counts,
            confirmed_input_tokens=used - held,
            estimated_usd=usd(used - held),
            reserved_usd=usd(held),
            upper_usd=usd(used),
            limit_usd=usd(LIMIT),
            stopped=bool(stopped),
        )


if __name__ == "__main__":
    import argparse

    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--initialize", action="store_true")
    if cli.parse_args().initialize:
        initialize()
    print(json.dumps(Ledger().summary()))
