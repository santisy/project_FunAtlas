"""Bound the whole study across workers, restarts and UTC dates, including lost replies."""

import json
import os
import re
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any, Protocol

from funatlas.flash import MODEL, Completion, request_digest
from funatlas.studio.billing import FINGERPRINT, SCALE, charged, reserved
from funatlas.studio.design_model import DesignModel
from funatlas.studio.reader import no_duplicates

PREFIX = "loop05-"
CAP = 5 * SCALE


def committed(db: sqlite3.Connection) -> int:
    return int(
        db.execute(
            "SELECT coalesce(sum(amount),0) FROM requests WHERE stage GLOB ?", (PREFIX + "*",)
        ).fetchone()[0]
    )


class StudyMeter(DesignModel):
    """The account limit still applies. Both checks run under the same SQLite write lock."""

    def check_reservation(self, db: sqlite3.Connection, now: datetime, estimate: int) -> None:
        super().check_reservation(db, now, estimate)
        if committed(db) + estimate > CAP:
            raise RuntimeError("Study ceiling reached. No request sent.")

    def measure(self, stage: str, body: dict) -> Completion:
        if not re.fullmatch("[a-z0-9_-]{1,60}", stage) or body["model"] != MODEL:
            raise ValueError("Unexpected study request")
        return super().measure(PREFIX + stage, body)


def exclusive(path: Path, obj: object) -> None:
    with path.open("x", encoding="utf-8") as f:
        json.dump(obj, f, indent=2, ensure_ascii=False, allow_nan=False)
        f.write("\n")
        f.flush()
        os.fsync(f.fileno())


def read(path: Path):
    return json.loads(path.read_bytes(), object_pairs_hook=no_duplicates)


class MeteredClient(Protocol):
    def measure(self, stage: str, body: dict[str, Any]) -> Completion: ...


class Tape:
    """Reuse exact calls. Refuse a changed input, a damaged reply or an uncertain submission."""

    def __init__(self, folder: Path, scope: str, live: MeteredClient | None = None):
        self.folder = folder
        self.scope = scope
        self.live = live
        self.calls: list[dict] = []
        self.cost = 0

    def answer(self, stage: str, body: dict) -> Completion:
        if not re.fullmatch("[a-z0-9_-]{1,32}", self.scope):
            raise ValueError("Invalid scope")
        label = f"{self.scope}-{stage}"
        key = request_digest(body)
        target = self.folder / f"{len(self.calls):02}.json"
        pending = target.with_suffix(".pending")
        if pending.exists():
            raise RuntimeError("Unresolved reservation. Reconcile before continuing.")
        if not target.exists():
            if self.live is None:
                raise ValueError("Missing offline receipt")
            self.folder.mkdir(mode=0o700, parents=True, exist_ok=True)
            exclusive(pending, dict(label=label, input_sha256=key, reserved=reserved(body)))
            reply = self.live.measure(label, body)
            exclusive(target, dict(label=label, reply=reply.model_dump(mode="json")))
            pending.unlink()
        item = read(target)
        response = Completion.model_validate(item["reply"])
        if (
            item["label"] != label
            or response.input_sha256 != key
            or response.model != MODEL
            or response.fingerprint != FINGERPRINT
            or charged(response) > reserved(body)
        ):
            raise ValueError("Receipt mismatch")
        self.calls.append(item)
        self.cost += charged(response)
        return response

    def __call__(self, stage: str, body: dict) -> Completion:
        reply = self.answer(stage, body)
        if reply.finish != "stop":
            raise RuntimeError("Incomplete study reply")
        return reply

    def complete(self) -> None:
        if self.folder.exists() and set(self.folder.iterdir()) != {
            self.folder / f"{i:02}.json" for i in range(len(self.calls))
        }:
            raise ValueError("Unconsumed call or reservation")
