"""An independent, cumulative receipt ledger namespace for this small diagnostic."""

import os
import re
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, nullcontext
from datetime import datetime
from pathlib import Path

from funatlas.flash import MODEL, Flash, request_digest
from funatlas.studio.billing import SCALE, charged, reserved
from funatlas.studio.design_model import METER, DesignModel, committed_today, daily_ceiling
from research.evidence_loop.meter import Tape

from .cohort import ROOT, require

PREFIX = "source06-"
CAP = 5 * SCALE


def total(db):
    return db.execute(
        "SELECT coalesce(sum(amount),0) FROM requests WHERE stage GLOB ?", (PREFIX + "*",)
    ).fetchone()[0]


class Meter(DesignModel):
    def __init__(self, client, path: Path = METER, ceiling: int = CAP):
        require(type(ceiling) is int and 0 < ceiling <= CAP, "Study budget above the ceiling")
        self.ceiling = ceiling
        account = (
            daily_ceiling() if "FUNATLAS_DAILY_CNY" in os.environ else committed_today(path) + CAP
        )
        super().__init__(client, path=path, daily_limit=account)

    def check_reservation(self, db: sqlite3.Connection, now: datetime, estimate: int) -> None:
        super().check_reservation(db, now, estimate)
        require(total(db) + estimate <= self.ceiling, "Study ceiling reached before dispatch")

    def measure(self, stage, body):
        require(
            body.get("model") == MODEL
            and re.fullmatch("[a-z0-9_-]{1,55}", stage)
            and type(body.get("max_tokens")) is int
            and 1 <= body["max_tokens"] <= 640,
            "Invalid request",
        )
        return super().measure(PREFIX + stage, body)


def usage(path=METER):
    if not path.exists():
        return {}
    with closing(sqlite3.connect(path.absolute().as_uri() + "?mode=ro", uri=True)) as db:
        return {
            stage: dict(
                calls=n, reserved_or_charged=amount, pending=pending, prompt=p, cached=c, output=g
            )
            for stage, n, amount, pending, p, c, g in db.execute(
                "SELECT stage,count(*),sum(amount),sum(finish is null),sum(prompt),sum(cached),sum(generated) FROM requests WHERE stage GLOB ? GROUP BY stage",
                (PREFIX + "*",),
            )
        }


def obtain(name, requests, *, live=False, ceiling=CAP, workers=4):
    """Replay byte-identical calls. Persist a marker before dispatch and never retry uncertain calls."""
    require(re.fullmatch("[a-z0-9-]{1,25}", name) and 1 <= workers <= 6, "Bad call scope")
    total_cost = sum(reserved(v) for v in requests.values())
    jobs = {request_digest(v): v for v in requests.values()}
    print(
        "Dispatch" if live else "Offline",
        name,
        len(requests),
        len(jobs),
        "worst-case reservation before reuse",
        round(total_cost / SCALE, 6),
        flush=True,
    )
    with Flash() if live else nullcontext(None) as client:
        meter = Meter(client, ceiling=ceiling) if client else None

        def one(digest):
            folder = ROOT / "tapes" / name / digest
            tape = Tape(folder, name, meter)
            reply = tape.answer("turn", jobs[digest])
            tape.complete()
            return reply

        with ThreadPoolExecutor(workers) as executor:
            replies = dict(zip(jobs, executor.map(one, jobs), strict=True))
    print(
        "Peak-rate CNY incl. replay",
        round(sum(map(charged, replies.values())) / SCALE, 7),
        "pending or billed across all stages",
        round(sum(row["reserved_or_charged"] for row in usage().values()) / SCALE, 7),
        flush=True,
    )
    return {q: replies[request_digest(v)] for q, v in requests.items()}


if __name__ == "__main__":
    for name, detail in usage().items():
        print(name, detail)
