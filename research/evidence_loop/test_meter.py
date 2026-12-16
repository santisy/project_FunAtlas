import sqlite3
from datetime import UTC, datetime, timedelta

import pytest

from funatlas.flash import MODEL, Completion, Usage, payload, request_digest
from funatlas.studio.billing import FINGERPRINT, SCALE, charged, reserved

from .meter import CAP, StudyMeter, Tape, committed


class Client:
    calls = 0

    def complete(self, body):
        self.calls += 1
        return Completion(
            input_sha256=request_digest(body),
            model=MODEL,
            finish="stop",
            ms=1,
            content="Example",
            requested_at=datetime.now(UTC),
            fingerprint=FINGERPRINT,
            usage=Usage(prompt_tokens=10, completion_tokens=7),
        )


BODY = payload("Test", "Sample", limit=50)


def test_cross_day_and_unknown_reservations(tmp_path):
    client = Client()
    path = tmp_path / "cost.db"
    model = StudyMeter(client, path, daily_limit=20 * SCALE)
    with sqlite3.connect(path) as db:
        old = (datetime.now(UTC) - timedelta(days=2)).isoformat()
        db.execute(
            "INSERT INTO requests(id,utc,stage,digest,amount) VALUES('a',?,'loop05-offline','',?)",
            (old, CAP - reserved(BODY) + 1),
        )
    with pytest.raises(RuntimeError, match="Study ceiling"):
        model.measure("try", BODY)
    assert client.calls == 0
    with pytest.raises(RuntimeError, match="Daily Flash"):
        StudyMeter(client, tmp_path / "account.db", daily_limit=1)("try", BODY)
    assert client.calls == 0


def test_exact_replay_and_unsettled_call(tmp_path):
    client = Client()
    model = StudyMeter(client, tmp_path / "bill.db")
    folder = tmp_path / "track"
    live = Tape(folder, "dev", model)
    reply = live("test", BODY)
    live.complete()
    offline = Tape(folder, "dev")
    with pytest.raises(ValueError, match="Unconsumed"):
        offline.complete()
    assert offline("test", BODY) == reply
    offline.complete()
    with pytest.raises(ValueError, match="Receipt mismatch"):
        Tape(folder, "dev", model)("test", payload("Test", "Changed", limit=50))
    (folder / "00.pending").touch()
    with pytest.raises(RuntimeError, match="Unresolved"):
        Tape(folder, "dev", model)("test", BODY)
    with sqlite3.connect(model.path) as db:
        assert committed(db) == charged(reply)
    assert client.calls == 1
