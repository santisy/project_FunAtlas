"""Synthetic, local-only checks of the two independent spending reports."""

import json
import sqlite3
from contextlib import closing
from datetime import datetime
from hashlib import sha256

import pytest

from funatlas.flash import Completion, Usage
from funatlas.studio.billing import FINGERPRINT, SCALE, charged
from research.data_recovery import expenses, receipts
from scripts.studio.field import decision_ledger as decision


def execute(path, sql, params=()):
    with closing(sqlite3.connect(path)) as db, db:
        db.execute(sql, params)


@pytest.fixture(autouse=True)
def private_ledgers(tmp_path, monkeypatch):
    monkeypatch.setattr(decision, "LEDGER", tmp_path / "private" / "decision.sqlite")
    monkeypatch.setattr(receipts, "DB", tmp_path / "flash.sqlite")
    monkeypatch.setattr(expenses, "METER", tmp_path / "meter.sqlite")
    monkeypatch.setattr(expenses, "OUTPUT", tmp_path / "expenses.json")
    decision.initialize(decision.LEDGER)
    execute(receipts.DB, receipts.SCHEMA)
    execute(
        expenses.METER,
        """CREATE TABLE requests (
        utc TEXT, stage TEXT, digest TEXT, amount INTEGER,
        model TEXT, fingerprint TEXT, prompt INTEGER, cached INTEGER,
        generated INTEGER, ms REAL, finish TEXT)""",
    )


def add_decision(stage, status, seed, *, ms=10):
    units = 7 if status == "ok" else decision.MAX_INPUT
    raw = None
    if status == "ok":
        raw = receipts.canonical(
            {
                "usage": {
                    "total_input_tokens": units,
                    "total_output_tokens": 0,
                    "total_tokens": units,
                }
            }
        )
    if status == "invalid":
        raw = b"{}"
    with closing(sqlite3.connect(decision.LEDGER)) as db, db:
        db.execute(
            "INSERT INTO calls VALUES(NULL,?,?,1,?,?,?,?,?)",
            (
                sha256(seed).hexdigest(),
                stage,
                status,
                units,
                None if status == "pending" else ms,
                raw,
                sha256(raw).hexdigest() if raw else None,
            ),
        )
        db.execute("UPDATE account SET used=used+?", (units,))


def add_flash(stage, *, peak=False, finish="stop"):
    key = sha256(stage.encode()).hexdigest()
    # At 09:00 in China the call crosses the boundary *after* the meter's reservation.
    start = "2026-12-16T01:00:00Z" if peak else "2026-12-16T04:00:00Z"
    measured = "2026-12-16T00:59:59.999Z" if peak else start
    reply = Completion(
        input_sha256=key,
        requested_at=datetime.fromisoformat(start),
        model=receipts.MODEL,
        fingerprint=FINGERPRINT,
        ms=30.5 if peak else 14,
        finish=finish,
        usage=Usage(prompt_tokens=20, prompt_cache_hit_tokens=5, completion_tokens=3),
        content="",
    )
    raw = reply.model_dump_json()
    execute(
        receipts.DB,
        "INSERT INTO calls VALUES(?,?,?,'complete',?,?,?,?)",
        (key, stage, key, raw, receipts.digest(raw.encode()), receipts.priced(reply), 10000),
    )
    execute(
        expenses.METER,
        "INSERT INTO requests VALUES(?,?,?,?,?,?,20,5,3,?,?)",
        (
            measured,
            receipts.STAGES + stage,
            key,
            charged(reply),
            reply.model,
            FINGERPRINT,
            reply.ms,
            finish,
        ),
    )


def add_hold(status, *, metered=True):
    key = sha256(status.encode()).hexdigest()
    execute(
        receipts.DB,
        "INSERT INTO calls VALUES(?,'trial',?,?,NULL,NULL,0,10000)",
        (key, key, status),
    )
    if metered:
        execute(
            expenses.METER,
            "INSERT INTO requests(utc,stage,digest,amount) VALUES(?,?,?,10000)",
            ("2026-12-16T01:00:00Z", receipts.STAGES + "trial", key),
        )


def test_retries_reservations_and_actual_tariff(capsys):
    add_decision("probe", "http-429", b"a")
    add_decision("retry", "ok", b"a")
    add_decision("retry", "ok", b"b", ms=80)
    add_decision("check", "unsettled", b"c")
    add_flash("screen", peak=True)
    add_flash("verify", finish="length")
    add_hold("http-500")
    for unrelated in ("data04-screen", "Data05-screen", "data05", "old-data05-screen"):
        execute(expenses.METER, "INSERT INTO requests(stage) VALUES(?)", (unrelated,))
    assert expenses.main(["--final"]) == 0
    output = capsys.readouterr().out
    assert all(sha256(seed).hexdigest() not in output for seed in [b"a", b"screen", b"verify"])
    assert FINGERPRINT not in output and "input_sha256" not in output
    report = json.loads(output)
    assert report["ready"] and not expenses.OUTPUT.exists()
    google, flash = report["decision"], report["flash"]
    assert google["limit_usd"] == "100.0000000" and google["distinct_requests"] == 3
    assert google["total"] == {
        "attempts": 4,
        "retry_attempts": 1,
        "confirmed_input_tokens": 14,
        "status": {"http-429": 1, "ok": 2, "unsettled": 1},
        "estimated_usd": "0.0000014",
        "reserved_usd": "0.0524288",
        "upper_usd": "0.0524302",
        "confirmed_latency_ms": {"p50": 10, "p95": 80},
    }
    assert google["stages"]["probe"]["estimated_usd"] == "0.0000000"
    assert google["stages"]["retry"]["retry_attempts"] == 1
    total = flash["total"]
    assert total["requests"] == total["meter_entries"] == flash["distinct_requests"] == 3
    assert total["returned"] == 2 and total["non_stop"] == 1 and total["unresolved"] == 1
    assert total["estimated_cny"] == 8130 / SCALE
    assert total["unresolved_reservation_cny"] == 10000 / SCALE
    assert total["non_stop_cny"] == 2710 / SCALE
    assert total["confirmed_latency_ms"] == {"p50": 14, "p95": 30.5}
    assert total["input_miss_tokens"] == 30 and total["cached_tokens"] == 10
    assert total["generated_tokens"] == 6 and total["prompt_tokens"] == 40
    assert total["token_costs"] == {
        "input_hit_cny": 30 / SCALE,
        "input_miss_cny": 4500 / SCALE,
        "output_cny": 3600 / SCALE,
        "cache_savings_cny": 1470 / SCALE,
        "uncached_equivalent_cny": 9600 / SCALE,
    }
    assert total["by_tariff"]["peak"]["estimated_cny"] == 5420 / SCALE
    assert total["by_tariff"]["off_peak"]["estimated_cny"] == 2710 / SCALE
    assert flash["stages"]["screen"]["estimated_cny"] == 5420 / SCALE
    assert expenses.build() == report


@pytest.mark.parametrize("status", ["pending", "invalid"])
def test_in_flight_decision(status, capsys):
    add_decision("batch", status, b"a")
    assert expenses.main([]) == 0
    report = json.loads(capsys.readouterr().out)
    assert not report["ready"] and report["decision"]["total"]["reserved_usd"] == "0.0262144"
    assert expenses.main(["--final"]) == 1
    assert json.loads(capsys.readouterr().out) == report


@pytest.mark.parametrize("phase", ["before-meter", "reserved", "before-cache"])
def test_pending_flash_reservation_counted_once_across_writes(phase, capsys):
    if phase == "before-cache":
        add_flash("batch")
        execute(
            receipts.DB, "UPDATE calls SET status='pending',units=0,raw=NULL,response_hash=NULL"
        )
    else:
        add_hold("pending", metered=phase == "reserved")
    assert expenses.main([]) == 0
    total = json.loads(capsys.readouterr().out)["flash"]["total"]
    assert total["estimated_cny"] == 0
    assert total["unresolved_reservation_cny"] == 10000 / SCALE
    assert total["meter_entries"] == int(phase != "before-meter")
    assert expenses.main(["--final", "--record"]) == 1
    assert not expenses.OUTPUT.exists()


@pytest.mark.parametrize(
    ("target", "sql"),
    [
        ("decision", "UPDATE account SET used=0"),
        ("decision", "UPDATE account SET cap=cap+1"),
        ("decision", "UPDATE calls SET checksum=NULL"),
        ("decision", "ALTER TABLE calls RENAME COLUMN checksum TO missing"),
        ("decision", "UPDATE calls SET units=units+1"),
        ("decision", "UPDATE calls SET stage='not a stage'"),
        ("cache", "DELETE FROM calls"),
        ("cache", "UPDATE calls SET body=''"),
        ("cache", "UPDATE calls SET units=units+1"),
        ("cache", "UPDATE calls SET raw=''"),
        ("cache", "UPDATE calls SET reservation=1"),
        ("meter", "DELETE FROM requests"),
        ("meter", "INSERT INTO requests SELECT * FROM requests"),
        ("meter", "UPDATE requests SET stage='data05-other'"),
        ("meter", "UPDATE requests SET amount=amount-1"),
        ("meter", "UPDATE requests SET cached=cached+1"),
        ("meter", "UPDATE requests SET finish='length'"),
        ("meter", "UPDATE requests SET fingerprint=NULL"),
        ("meter", "UPDATE requests SET utc='not a timestamp'"),
    ],
)
def test_corruption_blocks_final_without_private_details(target, sql, capsys):
    add_decision("pilot", "ok", b"pilot")
    add_flash("pilot")
    paths = {"cache": receipts.DB, "meter": expenses.METER, "decision": decision.LEDGER}
    execute(paths[target], sql)
    assert expenses.main(["--final", "--record"]) == 1
    captured = capsys.readouterr()
    assert captured.err == "" and not expenses.OUTPUT.exists()
    assert set(json.loads(captured.out)) == {"schema", "ready", "error"}
    assert "pilot" not in captured.out and "timestamp" not in captured.out


def test_held_amounts_and_duplicate_success_cannot_bypass_limits():
    add_hold("unsettled")
    execute(expenses.METER, "UPDATE requests SET amount=1")
    with pytest.raises(expenses.Inconsistent, match="reservation mismatch"):
        expenses.build()
    add_decision("test", "ok", b"a")
    execute(decision.LEDGER, "DROP INDEX once_only")
    add_decision("test", "ok", b"a")
    with pytest.raises(expenses.Inconsistent, match="Duplicate"):
        expenses.build()


@pytest.mark.parametrize("journal", ["DELETE", "WAL"])
def test_verification_does_not_hold_meter_lock_or_consume_later_receipts(journal):
    execute(receipts.DB, "PRAGMA journal_mode=WAL")
    execute(expenses.METER, f"PRAGMA journal_mode={journal}")
    add_flash("first")
    with expenses.paired_rows(receipts.DB, expenses.METER) as (cache, meter):
        add_flash("later")
        assert [r["stage"] for r in cache] == ["first"]
        assert [r["stage"] for r in meter] == ["data05-first"]
    assert expenses.build()["flash"]["total"]["returned"] == 2


def test_no_implicit_creation_or_overwrite(capsys):
    add_flash("demo")
    with (
        expenses.snapshot(receipts.DB) as db,
        pytest.raises(sqlite3.OperationalError, match="readonly"),
    ):
        db.execute("DELETE FROM calls")
    assert expenses.main(["--record"]) == 1
    assert not expenses.OUTPUT.exists()
    capsys.readouterr()
    assert expenses.main(["--final", "--record"]) == 0
    original = expenses.OUTPUT.read_bytes()
    assert capsys.readouterr().out.encode() == original
    assert expenses.main(["--final", "--record"]) == 0
    add_decision("new", "ok", b"test")
    assert expenses.main(["--final", "--record"]) == 1
    assert expenses.OUTPUT.read_bytes() == original
    expenses.METER.unlink()
    assert expenses.main([]) == 1
    assert not expenses.METER.exists()
