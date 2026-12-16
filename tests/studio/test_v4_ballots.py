"""Local receipt inspection must never expose a note in the aggregate report."""

import json
import sqlite3
from contextlib import closing
from pathlib import Path

import pytest

from scripts.studio.arena_feedback import Ballot, Inbox
from scripts.studio.trial4.ballots import read_inbox

ONE, TWO, OLD = "1" * 64, "2" * 64, "3" * 64


def builds(arm, name):
    return [
        {
            "sha256": str(i + 7) * 64,
            "funatlas": i == arm,
            "successfulCalls": int(i == arm) * 2,
            "experiment": name,
        }
        for i in range(2)
    ]


CATALOG = {ONE: builds(0, "Creation"), TWO: builds(1, "Revision")}


def save(box, index, pair, assignment, choice, notes=""):
    return box.save(
        Ballot(
            submission=f"{index:032x}", pair=pair, assignment=assignment, choice=choice, notes=notes
        )
    )


def test_receipt_and_random_labels(tmp_path):
    db = tmp_path / "votes.sqlite3"
    box = Inbox(db, {**CATALOG, OLD: builds(0, "Older pair")})
    receipt = save(box, 1, ONE, 0, "A", "private note")
    assert receipt == save(box, 1, ONE, 0, "A", "private note")
    save(box, 2, ONE, 1, "B")
    save(box, 3, ONE, 0, "neither")
    save(box, 4, TWO, 0, "A")
    save(box, 5, TWO, 1, "tie")
    other = save(box, 6, OLD, 0, "A", "legacy comment")
    before = db.read_bytes()
    out = read_inbox(db, CATALOG)
    assert not any(x in json.dumps(out) for x in ("private note", receipt, "legacy comment", OLD))
    a, b = out["pairs"].values()
    assert a["ballots"] == 3 and a["with_notes"] == 1
    assert a["outcomes"] == dict(with_funatlas=2, without_funatlas=0, neither=1, tie=0)
    assert a["choices_by_label"] == dict(A=1, B=1, tie=0, neither=1)
    assert b["funatlas_shown_as"]["B"]["without_funatlas"] == 1
    assert b["funatlas_shown_as"]["A"]["tie"] == 1
    assert read_inbox(db, CATALOG, receipt)["note"] == "private note"
    with pytest.raises(ValueError, match="No matching"):
        read_inbox(db, CATALOG, other)
    assert before == db.read_bytes()


def test_only_the_owner_can_read_verified_builds(tmp_path: Path):
    path = tmp_path / "votes.sqlite3"
    box = Inbox(path, CATALOG)
    save(box, 1, ONE, 0, "A", "secret")
    with closing(sqlite3.connect(path)) as conn, conn:
        conn.execute("UPDATE votes SET result = replace(result,'Creation','unexpected')")
    with pytest.raises(ValueError, match="Invalid stored") as err:
        read_inbox(path, CATALOG)
    assert "secret" not in str(err.value)
    fake = tmp_path / "alias"
    fake.symlink_to(path)
    with pytest.raises(ValueError, match="private inbox"):
        read_inbox(fake, CATALOG)
    path.chmod(0o644)
    with pytest.raises(ValueError, match="private inbox"):
        read_inbox(path, CATALOG)
