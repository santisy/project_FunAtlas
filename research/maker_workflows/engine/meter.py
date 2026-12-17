"""Charge only requested engine evaluations, including every retry and lost response."""

import os
import re
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any

from funatlas.flash import MODEL, Completion, Flash
from funatlas.studio.billing import SCALE
from funatlas.studio.design_model import METER, DesignModel, committed_today, daily_ceiling
from research.evidence_loop.meter import Tape

PREFIX = "engine05-"
CAP = 5 * SCALE


def expense(db: sqlite3.Connection) -> int:
    return int(
        db.execute(
            "SELECT coalesce(sum(amount),0) FROM requests WHERE stage GLOB ?", (PREFIX + "*",)
        ).fetchone()[0]
    )


class EngineMeter(DesignModel):
    """Use the existing account ledger and reserve at the peak rate, across UTC days."""

    def __init__(self, client: Flash, *, path: Path = METER, ceiling: int = CAP):
        if not 0 < ceiling <= CAP:
            raise ValueError("Invalid engine budget")
        self.ceiling = ceiling
        # This separate authorization covers only the study. Preserve an explicit account cap.
        daily = (
            daily_ceiling() if "FUNATLAS_DAILY_CNY" in os.environ else committed_today(path) + CAP
        )
        super().__init__(client, path=path, daily_limit=daily)

    def check_reservation(self, db: sqlite3.Connection, now: datetime, estimate: int) -> None:
        super().check_reservation(db, now, estimate)
        if expense(db) + estimate > self.ceiling:
            raise RuntimeError("Cumulative engine cap reached before dispatch")

    def measure(self, stage: str, body: dict[str, Any]) -> Completion:
        if body.get("model") != MODEL or not re.fullmatch("[a-z0-9_-]{1,80}", stage):
            raise ValueError("Unexpected study request")
        return super().measure(PREFIX + stage, body)


def tape(folder: Path, tag: str, live: EngineMeter | None = None) -> Tape:
    return Tape(folder, tag, live)
