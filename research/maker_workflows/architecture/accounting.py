"""Small prospective Flash budget. Concurrent reservations, byte-exact replay and no automatic retries."""

from __future__ import annotations

import fcntl
import os
import sqlite3
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, nullcontext

from funatlas.flash import MODEL, Completion, Flash, request_digest
from funatlas.studio.billing import FINGERPRINT, SCALE, charged
from funatlas.studio.design_model import METER, DesignModel, committed_today, daily_ceiling
from funatlas.studio.investigation_prompts import PLAN, READ, SELECT
from research.evidence_loop.meter import Tape

from .common import BASE, check, read

CAP = 12 * SCALE
PREFIX = "arch07-"
STORE = BASE / "ledger"
STEPS = {"plan": (PLAN, 320), "read": (READ, 180), "select": (SELECT, 96)}


def total(db):
    return db.execute(
        "SELECT coalesce(sum(amount),0) FROM requests WHERE stage GLOB ?", (PREFIX + "*",)
    ).fetchone()[0]


def usage(path=METER):
    if not path.exists():
        return {}
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        return {
            stage: dict(count=n, reserved=spent, pending=open_count, prompt=p, cached=c, output=g)
            for stage, n, spent, open_count, p, c, g in db.execute(
                "SELECT stage,count(*),sum(amount),sum(finish IS NULL),sum(prompt),sum(cached),sum(generated) FROM requests WHERE stage GLOB ? GROUP BY stage",
                (PREFIX + "*",),
            )
        }


class Meter(DesignModel):
    def __init__(self, client, path=METER):
        # An explicit account policy is always enforced in addition to the study-wide bound.
        super().__init__(
            client,
            path=path,
            daily_limit=daily_ceiling()
            if "FUNATLAS_DAILY_CNY" in os.environ
            else committed_today(path) + CAP,
        )

    def check_reservation(self, db, now, estimate):
        super().check_reservation(db, now, estimate)
        check(total(db) + estimate <= CAP, "Study cap. No request sent.")

    def measure(self, stage, body):
        check(stage in {k + "-turn" for k in STEPS}, "Unknown stage")
        prompt, limit = STEPS[stage.removesuffix("-turn")]
        check(
            body["model"] == MODEL
            and body["max_tokens"] == limit
            and len(body["messages"]) == 2
            and body["messages"][0] == {"role": "system", "content": prompt}
            and body["messages"][1]["role"] == "user",
            "Unknown study request",
        )
        return super().measure(PREFIX + stage, body)


def dispatch(stage, requests, *, live=False, workers=6):
    check(stage in STEPS and 1 <= workers <= 8, "Unrecognized operation")
    jobs = {request_digest(b): b for b in requests.values()}
    with Flash() if live else nullcontext(None) as api:
        meter = Meter(api) if api else None

        def answer(item):
            key, body = item
            path = STORE / stage / key
            path.mkdir(mode=0o700, parents=True, exist_ok=True)
            with (path.parent / (key + ".guard")).open("a") as guard:
                fcntl.flock(guard, fcntl.LOCK_EX)
                tape = Tape(path, stage, meter)
                reply = tape.answer("turn", body)
                tape.complete()
                return key, reply

        with ThreadPoolExecutor(workers) as pool:
            output = dict(pool.map(answer, jobs.items()))
    return {q: output[request_digest(b)] for q, b in requests.items()}


def audit(path=METER):
    rows = []
    check(not list(STORE.glob("*/*/*.pending")), "Uncertain request")
    for p in sorted(STORE.glob("*/*/00.json")):
        r = Completion.model_validate(read(p)["reply"])
        check(
            r.input_sha256 == p.parent.name and r.model == MODEL and r.fingerprint == FINGERPRINT,
            "Wrong provider identity",
        )
        u = r.usage
        rows.append(
            (
                PREFIX + p.parent.parent.name + "-turn",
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
        recorded = db.execute(
            "SELECT stage,digest,model,fingerprint,finish,prompt,cached,generated,amount,ms FROM requests WHERE stage GLOB ?",
            (PREFIX + "*",),
        ).fetchall()
        check(
            Counter(rows) == Counter(recorded) and len({r[1] for r in rows}) == len(rows),
            "Unmatched receipts",
        )
        check(total(db) <= CAP, "Budget error")
    return rows


def display():
    stats = usage()
    print(
        "Meter",
        sum(r["count"] for r in stats.values()),
        "calls, peak CNY",
        round(sum(r["reserved"] for r in stats.values()) / SCALE, 6),
        "pending",
        sum(r["pending"] for r in stats.values()),
        flush=True,
    )


if __name__ == "__main__":
    print(usage())
    display()
