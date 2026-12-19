"""One cumulative ceiling for all stages, across UTC dates, workers and restarts."""

from __future__ import annotations

import fcntl
import json
import os
import re
import sqlite3
import unicodedata
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, nullcontext
from threading import Event

from funatlas.flash import MODEL, Completion, Flash, request_digest
from funatlas.studio.billing import FINGERPRINT, SCALE, charged
from funatlas.studio.design_model import METER, DesignModel, committed_today, daily_ceiling
from funatlas.studio.reader import no_duplicates
from research.data_recovery.news_inventory import safe
from research.evidence_loop.meter import Tape

from .common import WORK, check, read, sort_key

CAP = 12 * SCALE
PREFIX = "know17-"
START = "2026-12-17"
STORE = WORK / "ledger"
WHERE = " WHERE utc >= ? AND stage GLOB ?"
PARAMS = (START, PREFIX + "*")


def screen_passage(stage, body):
    """Deny a new send containing a potential credit, even on a historical selection."""
    if stage not in ("extract-turn", "verify-turn"):
        return
    from .formatting.privacy import hold
    from .transfer.corpus import CREDIT

    messages = body["messages"]
    check([m["role"] for m in messages] == ["system", "user"], "Unexpected input")
    data = json.loads(messages[1]["content"], object_pairs_hook=no_duplicates)

    def walk(item):
        if isinstance(item, dict):
            for child in item.values():
                walk(child)
        else:
            check(type(item) is str, "Unexpected source value")
            text = unicodedata.normalize("NFKC", item)
            check(
                safe(text) and not CREDIT.search(text) and not hold(text),
                "Potential source credit or private text",
            )

    check(data.get("source") and data.get("published"), "Missing source")
    walk(data)


def total(db):
    return db.execute("SELECT coalesce(sum(amount),0) FROM requests" + WHERE, PARAMS).fetchone()[0]


def usage(path=METER):
    if not path.exists():
        return {}
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        return {
            stage: dict(count=n, units=spent, pending=pending, prompt=p, cached=c, generated=g)
            for stage, n, spent, pending, p, c, g in db.execute(
                "SELECT stage,count(*),sum(amount),sum(finish IS NULL),sum(prompt),sum(cached),sum(generated) FROM requests"
                + WHERE
                + " GROUP BY stage ORDER BY stage",
                PARAMS,
            )
        }


class Study(DesignModel):
    def __init__(self, client, path=METER):
        super().__init__(
            client,
            path=path,
            daily_limit=daily_ceiling()
            if "FUNATLAS_DAILY_CNY" in os.environ
            else committed_today(path) + CAP,
        )

    def check_reservation(self, db, now, estimate):
        super().check_reservation(db, now, estimate)
        check(now.date().isoformat() >= START, "Unexpected clock")
        check(total(db) + estimate <= CAP, "Study cap reached. No request sent.")

    def measure(self, stage, body):
        check(
            re.fullmatch(r"[a-z0-9-]{1,32}-turn", stage) and body["model"] == MODEL,
            "Unknown operation",
        )
        screen_passage(stage, body)
        return super().measure(PREFIX + stage, body)


def dispatch(stage, requests, *, live=False, workers=6):
    check(re.fullmatch("[a-z0-9-]{1,32}", stage) and 1 <= workers <= 8, "Bad stage or workers")
    pairs = {k: request_digest(v) for k, v in requests.items()}
    unique = {pairs[k]: v for k, v in requests.items()}
    order = sorted(unique, key=lambda k: sort_key(stage, k))
    abort = Event()
    with Flash() if live else nullcontext(None) as client:
        model = Study(client) if client else None

        def one(key):
            if abort.is_set():
                return None
            folder = STORE / stage / key
            folder.mkdir(mode=0o700, parents=True, exist_ok=True)
            try:
                with (folder.parent / (key + ".guard")).open("a") as guard:
                    fcntl.flock(guard, fcntl.LOCK_EX)
                    if model and not (folder / "00.json").exists():
                        # Refuse before Tape creates an uncertainty ticket for an unsent request.
                        screen_passage(stage + "-turn", unique[key])
                    tape = Tape(folder, stage, model)
                    reply = tape.answer("turn", unique[key])
                    tape.complete()
                    return reply
            except Exception:
                abort.set()
                raise

        done = {}
        with ThreadPoolExecutor(workers) as pool:
            for key, reply in zip(order, pool.map(one, order), strict=True):
                if reply is not None:
                    done[key] = reply
                if live and len(done) % 100 == 0 and not abort.is_set():
                    print(stage, len(done), "/", len(order), flush=True)
        check(len(done) == len(order), "Unresolved request")
    return {k: done[q] for k, q in pairs.items()}


def audit(path=METER, *, retained=()):
    """Reject missing or changed receipts. Check against the account ledger as well."""
    tickets = []
    retained = tuple(retained)
    for p in sorted(STORE.glob("*/*/*.pending")):
        check(retained, "Uncertain request")
        check(not p.is_symlink() and not p.parent.is_symlink(), "Unexpected ticket link")
        stage, key = p.parent.parent.name, p.parent.name
        amount = read(p).get("reserved")
        check(
            p.name == "00.pending"
            and not p.is_symlink()
            and not p.with_suffix(".json").exists()
            and type(amount) is int
            and amount > 0
            and read(p) == dict(label=stage + "-turn", input_sha256=key, reserved=amount),
            "Damaged reservation",
        )
        tickets.append((stage, key, amount))
    check(sorted(tickets) == sorted(retained), "Uncertain request")
    # These are commitments only. Leave every unobserved field empty.
    rows = [
        (PREFIX + stage + "-turn", key, None, None, None, None, None, None, amount, None)
        for stage, key, amount in tickets
    ]
    for p in sorted(STORE.glob("*/*/00.json")):
        check(not p.is_symlink() and not p.parent.is_symlink(), "Unexpected receipt link")
        item = read(p)
        r = Completion.model_validate(item["reply"])
        label = p.parent.parent.name + "-turn"
        check(
            item["label"] == label
            and r.input_sha256 == p.parent.name
            and r.model == MODEL
            and r.fingerprint == FINGERPRINT,
            "Receipt identity mismatch",
        )
        u = r.usage
        rows.append(
            (
                PREFIX + label,
                r.input_sha256,
                r.model,
                r.fingerprint,
                r.finish,
                u.prompt_tokens,
                u.prompt_cache_hit_tokens,
                u.completion_tokens,
                charged(r),
                r.ms,
            )
        )
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        actual = db.execute(
            "SELECT stage,digest,model,fingerprint,finish,prompt,cached,generated,amount,ms FROM requests WHERE stage GLOB ?",
            (PREFIX + "*",),
        ).fetchall()
        check(
            Counter(actual) == Counter(rows) and len({r[:2] for r in rows}) == len(rows),
            "Unmatched receipts",
        )
        check(total(db) == sum(r[8] for r in rows) <= CAP, "Budget error")
    return rows


def display():
    stats = usage()
    print(
        "Study",
        sum(r["count"] for r in stats.values()),
        "calls, peak CNY",
        round(sum(r["units"] for r in stats.values()) / SCALE, 6),
        "pending",
        sum(r["pending"] for r in stats.values()),
        flush=True,
    )


if __name__ == "__main__":
    print(usage())
    display()
