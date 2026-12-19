"""Use only metered Flash calls. Preserve unknown reservations and deduplicate exact requests."""

from __future__ import annotations

import fcntl
import json
import os
import re
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, nullcontext
from hashlib import sha256
from pathlib import Path
from threading import Event

from funatlas.flash import MODEL, Flash, request_digest
from funatlas.studio.billing import SCALE
from funatlas.studio.design_model import METER, DesignModel, daily_ceiling
from research.evidence_loop.meter import Tape, exclusive, read

WORK = Path(".cache/work/preview19")
HERE = Path(__file__).parent
CAP = 12 * SCALE
PREFIX = "maker19-"


def digest(x):
    return sha256(
        json.dumps(x, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def save(path, data):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    if path.exists():
        if digest(read(path)) != digest(data):
            raise ValueError("Changed frozen artifact " + path.name)
    else:
        exclusive(path, data)


def usage(path=METER):
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        return {
            stage: dict(count=n, peak_units=spent, pending=pending, prompt=p, cached=c, generated=g)
            for stage, n, spent, pending, p, c, g in db.execute(
                "SELECT stage,count(*),sum(amount),sum(finish IS NULL),sum(prompt),sum(cached),sum(generated) FROM requests WHERE stage GLOB ? GROUP BY stage ORDER BY stage",
                (PREFIX + "*",),
            )
        }


class Meter(DesignModel):
    def __init__(self, client, path=METER):
        limit = daily_ceiling() if "FUNATLAS_DAILY_CNY" in os.environ else CAP
        super().__init__(client, path=path, daily_limit=limit)

    def check_reservation(self, db, now, estimate):
        super().check_reservation(db, now, estimate)
        used = db.execute(
            "SELECT coalesce(sum(amount),0) FROM requests WHERE stage GLOB ?", (PREFIX + "*",)
        ).fetchone()[0]
        if used + estimate > CAP:
            raise RuntimeError("Study ceiling reached.")

    def measure(self, stage, body):
        if not re.fullmatch(r"[a-z0-9-]{1,48}", stage) or body["model"] != MODEL:
            raise ValueError("Unexpected request")
        return super().measure(PREFIX + stage, body)


def dispatch(stage, tasks, *, live=False, workers=4):
    if not re.fullmatch("[a-z0-9-]{1,23}", stage) or not 1 <= workers <= 6:
        raise ValueError("Unexpected study stage")
    pairs = {k: request_digest(v) for k, v in tasks.items()}
    unique = {pairs[k]: v for k, v in tasks.items()}
    abort = Event()
    folder = WORK / "requests" / stage
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    with Flash() if live else nullcontext(None) as flash:
        model = Meter(flash) if flash else None

        def one(key):
            if abort.is_set():
                raise RuntimeError("Paused after an earlier request failure.")
            try:
                with (folder / (key + ".lock")).open("a") as guard:
                    fcntl.flock(guard, fcntl.LOCK_EX)
                    tape = Tape(folder / key, stage, model)
                    reply = tape.answer("turn", unique[key])
                    tape.complete()
                    return reply
            except Exception:
                abort.set()
                raise

        order = sorted(unique, key=lambda k: digest([stage, k]))
        done = {}
        with ThreadPoolExecutor(workers) as pool:
            for key, reply in zip(order, pool.map(one, order), strict=True):
                done[key] = reply
                if live and len(done) % 50 == 0:
                    print(stage, len(done), "/", len(order), flush=True)
    return {k: done[v] for k, v in pairs.items()}
