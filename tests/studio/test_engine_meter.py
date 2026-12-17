"""Costs are reserved before dispatch. No provider is contacted during these tests."""

import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import UTC, datetime

import pytest

from funatlas.flash import MODEL, Completion, Usage, payload, request_digest
from funatlas.studio.billing import FINGERPRINT, charged, reserved
from research.maker_workflows.engine.meter import CAP, EngineMeter, expense

BODY = payload("Policy", "Question", limit=32)


class Fake:
    def __init__(self, fail=False):
        self.fail = fail
        self.calls = 0

    def complete(self, body):
        self.calls += 1
        if self.fail:
            raise RuntimeError("Simulated network failure")
        return Completion(
            input_sha256=request_digest(body),
            requested_at=datetime.now(UTC),
            model=MODEL,
            fingerprint=FINGERPRINT,
            ms=12,
            finish="stop",
            usage=Usage(prompt_tokens=20, prompt_cache_hit_tokens=15, completion_tokens=2),
            content="{}",
        )


def test_always_debit_the_same_study_across_restarts_and_days(tmp_path, monkeypatch):
    monkeypatch.delenv("FUNATLAS_DAILY_CNY", raising=False)
    path = tmp_path / "engine.db"
    provider = Fake()
    meter = EngineMeter(provider, path=path, ceiling=reserved(BODY))
    first = meter("turn", BODY)
    with closing(sqlite3.connect(path)) as db, db:
        assert expense(db) == charged(first)
        db.execute("UPDATE requests SET utc='2025-01-01T10:00:00+00:00'")
    with pytest.raises(RuntimeError, match="before dispatch"):
        EngineMeter(provider, path=path, ceiling=reserved(BODY))("turn2", BODY)
    assert provider.calls == 1


def test_survives_concurrent_lost_replies(tmp_path, monkeypatch):
    monkeypatch.delenv("FUNATLAS_DAILY_CNY", raising=False)
    path = tmp_path / "engine.db"
    client = Fake(True)
    meter = EngineMeter(client, path=path, ceiling=2 * reserved(BODY))

    def attempt(i):
        with pytest.raises(RuntimeError) as exc:
            meter(f"case-{i}", BODY)
        return str(exc.value)

    with ThreadPoolExecutor(max_workers=8) as pool:
        errors = list(pool.map(attempt, range(20)))
    assert client.calls == 2
    assert sum("before dispatch" in msg for msg in errors) == 18
    with closing(sqlite3.connect(path)) as db:
        assert expense(db) == 2 * reserved(BODY)
        assert db.execute("SELECT count(*) FROM requests WHERE finish IS NULL").fetchone()[0] == 2


def test_cannot_raise_cap_or_ignore_operator(tmp_path, monkeypatch):
    monkeypatch.setenv("FUNATLAS_DAILY_CNY", "0")
    path = tmp_path / "engine.db"
    client = Fake()
    for ceiling in (0, -1, CAP + 1):
        with pytest.raises(ValueError):
            EngineMeter(client, path=path, ceiling=ceiling)
    meter = EngineMeter(client, path=path)
    with pytest.raises(RuntimeError, match="Daily"):
        meter("one", BODY)
    with pytest.raises(ValueError):
        meter("another", dict(BODY, model="other"))
    assert client.calls == 0
