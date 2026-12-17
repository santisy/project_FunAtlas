"""Check timing-only adjustments without live requests or changing the accounting path."""

import sqlite3
from contextlib import closing
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from research.data_recovery import pace_trial as trial
from scripts.studio.field import decision_ledger as ledger


def test_pacing_only_tunes_the_interval_and_length_proxy():
    regular = (ledger.INTERVAL_NS, ledger.PER_BYTE_NS)
    budget = (ledger.MAX_INPUT, ledger.LIMIT, ledger.VERSION, ledger.SLOW_NS, ledger.COOLDOWN_NS)
    with closing(sqlite3.connect(":memory:")) as db, db:
        now = 100_000_000_000
        assert ledger.next_slot(db, now, 10) == now
        with pytest.raises(InterruptedError), trial.pacing(42):
            assert budget == (
                ledger.MAX_INPUT,
                ledger.LIMIT,
                ledger.VERSION,
                ledger.SLOW_NS,
                ledger.COOLDOWN_NS,
            )
            start = ledger.next_slot(db, now, 10)
            assert start == now + regular[0]
            second = ledger.next_slot(db, now, 5000)
            assert second - start == 42_000_000
            third = ledger.next_slot(db, now, 100)
            assert third - second == 5000 * ledger.PER_BYTE_NS
            db.execute("update pacing set slow_until_ns=?", (now + ledger.SLOW_NS,))
            paused = ledger.next_slot(db, now, 10)
            assert ledger.next_slot(db, now, 10) - paused == 84_000_000
            raise InterruptedError
    assert regular == (ledger.INTERVAL_NS, ledger.PER_BYTE_NS)


@pytest.mark.parametrize("bad", [0, None, True, 9, 76, 0.5])
def test_invalid_intervals_never_change_the_clock(bad):
    with pytest.raises(ValueError), trial.pacing(bad):
        pytest.fail("Invalid interval accepted")


def test_operator_refresh_occurs_before_the_next_cohort(monkeypatch):
    monkeypatch.setattr(trial.time, "monotonic", lambda: 1000)
    auth = SimpleNamespace(expires=1800, token=Mock(return_value="synthetic"))
    trial.prepare_transport(SimpleNamespace(auth=auth))
    auth.token.assert_called_once_with()
    auth.expires = 1150
    trial.prepare_transport(SimpleNamespace(auth=auth))
    auth.token.assert_called_with(prior="synthetic")


def test_timings_count_all_consumers_and_failures():
    with closing(sqlite3.connect(":memory:")) as db, db:
        db.execute("create table calls(ts,status,units,elapsed_ms)")
        db.executemany(
            "insert into calls values (?,?,?,?)",
            [
                (15, "ok", 300, 10),
                (20, "http-429", ledger.MAX_INPUT, 40),
                (28, "pending", ledger.MAX_INPUT, None),
                (30, "ok", 200, 32),
            ],
        )
        assert trial.settled(db, 15, 30) == dict(
            ok=1,
            input_tokens=300,
            elapsed_ms=10,
            seconds=15e-9,
            other={"http-429": 1, "pending": 1},
        )


def test_cached_reuse_is_explicit_and_cannot_clear_uncertain_reservations():
    with closing(sqlite3.connect(":memory:")) as db, db:
        db.execute("CREATE TABLE calls(id INTEGER PRIMARY KEY,digest,status)")
        db.executemany(
            "INSERT INTO calls(digest,status) VALUES (?,?)",
            [
                ("a", "http-429"),
                ("a", "ok"),
                ("b", "pending"),
                ("c", "unsettled"),
                ("d", "http-429"),
            ],
        )
        assert trial.verify_slice(db, ["e", "f"], allow_cached=False) == 0
        assert trial.verify_slice(db, ["a", "f"], allow_cached=True) == 1
        for keys, reuse in [
            (["a"], False),
            (["b"], True),
            (["c"], True),
            (["d"], True),
            (["f", "f"], True),
        ]:
            with pytest.raises(ValueError):
                trial.verify_slice(db, keys, allow_cached=reuse)
        assert db.execute("SELECT count(*) FROM calls").fetchone()[0] == 5
