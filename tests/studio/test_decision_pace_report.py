"""Exercise scheduling evidence only against synthetic, disposable SQLite files."""

import json
import sqlite3
from contextlib import closing
from datetime import UTC, datetime
from types import SimpleNamespace

import pytest

from research.data_recovery import pace_report as pace

MAX = 262_144


def stamp(clock):
    hour, minute, second = map(int, clock.split(":"))
    return int(datetime(2026, 12, 16, hour, minute, second, tzinfo=UTC).timestamp()) * 10**9


@pytest.fixture(autouse=True)
def closed(monkeypatch, tmp_path):
    monkeypatch.setattr(pace, "time", SimpleNamespace(time_ns=lambda: stamp("12:28:00")))
    monkeypatch.setattr(pace.ledger, "LEDGER", tmp_path / "synthetic.sqlite")
    monkeypatch.setattr(pace, "EVIDENCE", tmp_path / "pace.json")
    monkeypatch.setattr(pace, "REPORT", tmp_path / "scheduling.md")


def synthetic(*rows):
    path = pace.ledger.LEDGER
    path.parent.chmod(0o700)
    with closing(sqlite3.connect(path)) as db, db:
        path.chmod(0o600)
        db.execute("CREATE TABLE account(id,version,cap,used,stopped)")
        db.execute(
            "INSERT INTO account VALUES(1,?,1000000000,?,0)",
            (pace.ledger.VERSION, sum(row[2] for row in rows)),
        )
        db.execute("CREATE TABLE calls(ts,status,units,elapsed_ms,content)")
        db.executemany("INSERT INTO calls VALUES(?,?,?,?,'private text')", rows)
    return path


def test_nanosecond_windows_retain_failures_and_share_the_overlapping_period(monkeypatch):
    path = synthetic(
        (stamp("11:40:45") - 1, "ok", 111, 20),
        (stamp("11:40:45"), "ok", 200, 20),
        (stamp("11:50:45") - 1, "ok", 100, 30),
        (stamp("11:50:45"), "ok", 300, 40),
        (stamp("11:55:45"), "ok", 555, 49),
        (stamp("11:55:46"), "http-429", MAX, 100),
        (stamp("12:02:09") - 1, "ok", 70, 30),
        (stamp("12:02:09"), "ok", 200, 13),
        (stamp("12:03:00"), "ok", 250, 14),
        (stamp("12:09:10"), "ok", 300, 15),
        (stamp("12:13:00") - 1, "ok", 400, 16),
        *((stamp("12:13:00"), "ok", 100, ms) for ms in range(1, 20)),
        (stamp("12:28:00") - 1, "ok", 100, 20),
        *(
            (stamp("12:20:00"), s, MAX, 900)
            for s in ("http-429", "http-503", "invalid", "unsettled")
        ),
        (stamp("12:28:00"), "pending", MAX, None),
    )
    before = path.read_bytes()
    connect = sqlite3.connect

    def readonly(database, **kwargs):
        assert kwargs["uri"] and database.endswith("?mode=ro")
        db = connect(database, **kwargs)

        def protect(action, table, column, *_):
            if action == sqlite3.SQLITE_READ and table == "calls" and column == "content":
                pytest.fail("Read a provider payload")
            return sqlite3.SQLITE_OK

        db.set_authorizer(protect)
        return db

    monkeypatch.setattr(sqlite3, "connect", readonly)
    data = pace.collect(path)
    assert path.read_bytes() == before
    assert b"private text" not in data and b"pending" not in data
    windows = pace.summarize(data)
    assert [pace.seconds(k) for k in windows] == [600, 300, 383, 421, 600, 900]
    assert [w.input_tokens for w in windows.values()] == [300, 300, 70, 450, 950, 2000]
    assert windows["Cold pilot"].status == {"http-429": 1, "ok": 1}
    assert windows["Prewarmed pilot"].latency() == ("13.5", "14")
    assert windows["Before fixed window"].latency() == ("15.0", "16")
    fixed = windows["Fixed window"]
    assert fixed.held == 4 * MAX and fixed.status.total() == 24
    assert fixed.latency() == ("10.5", "19")
    page = pace.render(data)
    assert "| 900 | 24 | 20 | 0.022 | 1 | 10.5 | 19 |" in page
    assert "| 2,000 | 0.0002000 | 4 | 0.1048576 | 0.1050576 |" in page
    assert "dffb457" in page and "exclude waiting for a send slot" in page


@pytest.mark.parametrize(
    "ok,failed,speed,exposure",
    [
        (33, 9, "Pass", "Pass"),
        (32, 0, "Fail", "Pass"),
        (33, 10, "Pass", "Fail"),
        (0, 0, "Fail", "Pass"),
    ],
)
def test_predeclared_thresholds_use_full_wall_time_and_all_new_holds(ok, failed, speed, exposure):
    path = synthetic(
        *[(stamp("11:50:45"), "ok", 200, 10)] * 10,
        (stamp("11:55:46"), "http-429", MAX, 80),
        *[(stamp("12:13:00"), "ok", 100, 20)] * ok,
        *[(stamp("12:13:00"), "http-500", MAX, 30)] * failed,
    )
    page = pace.render(pace.collect(path))
    assert f"| {ok / 30 - 1:+.2%} | {speed} |" in page
    assert f"| USD {pace.ledger.usd(failed * MAX)} | {exposure} |" in page
    assert ("Both criteria passed" in page) == (speed == exposure == "Pass")
    if ok == 0:
        assert "| 900 | 0 | 0 | 0.000 | 0 | — | — |" in page


def test_rounded_improvement_cannot_promote_a_near_miss():
    path = synthetic(
        (stamp("11:50:45"), "ok", 1, 1),
        (stamp("11:55:46"), "http-429", MAX, 30),
        (stamp("12:13:00"), "ok", 1, 2),
    )
    proof = json.loads(pace.collect(path))
    for item in proof["periods"]:
        if item["status"].get("ok"):
            n = 10_000 if item["start_utc"] == "11:50:45" else 32_999
            item.update(status={"ok": n}, confirmed_input_tokens=n, units=n, ok_ms=[[1, n]])
    page = pace.render(pace.canonical(proof) + b"\n")
    assert "| +10.00% | Fail |" in page
    assert "at least 33,000 valid answers" in page


def test_cannot_prepare_early_or_with_inflight_reservations(monkeypatch):
    path = synthetic((stamp("12:28:00") - 1, "pending", MAX, None))
    monkeypatch.setattr(pace.time, "time_ns", lambda: stamp("12:28:00") - 1)
    with pytest.raises(ValueError, match="still open"):
        pace.collect(path)
    monkeypatch.setattr(pace.time, "time_ns", lambda: stamp("12:28:00"))
    with pytest.raises(ValueError, match="still pending"):
        pace.collect(path)
    assert pace.main(["--prepare"]) == 1
    assert not pace.EVIDENCE.exists()


@pytest.mark.parametrize(
    "assignment",
    ["version='other'", "cap=99", "used=1", "stopped=4"],
)
def test_account_and_balance_are_verified_across_the_whole_ledger(assignment):
    path = synthetic((stamp("11:50:45"), "ok", 1, 0), (stamp("12:29:00"), "pending", MAX, None))
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("UPDATE account SET " + assignment)
    with pytest.raises(ValueError, match=r"account|balance"):
        pace.collect(path)


@pytest.mark.parametrize(
    "status,units,ms",
    [
        ("ok", MAX + 1, 20),
        ("ok", 0, 20),
        ("ok", 0.5, 20),
        ("ok", 15, None),
        ("http-429", MAX - 1, 0),
        ("unsettled", MAX, -1),
        ("pending", MAX, 1),
        ("unrecognized", MAX, 100),
    ],
)
def test_bad_metadata_never_reaches_the_public_evidence(status, units, ms):
    synthetic((stamp("11:50:45"), "ok", 10, 1), (stamp("12:15:00"), status, units, ms))
    assert pace.main(["--prepare"]) == 1
    assert not pace.EVIDENCE.exists()


def test_once_sealed_the_report_needs_only_public_files(monkeypatch):
    path = synthetic((stamp("11:50:45"), "ok", 10, 1), (stamp("12:13:00"), "ok", 10, 2))
    assert pace.main(["--prepare"]) == pace.main(["--prepare"]) == 0
    original = pace.EVIDENCE.read_bytes()
    assert not pace.REPORT.exists()
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("UPDATE calls SET elapsed_ms=3")
    assert pace.main(["--prepare"]) == 1
    assert pace.EVIDENCE.read_bytes() == original
    monkeypatch.setattr(sqlite3, "connect", lambda *_a, **_k: pytest.fail("Opened a ledger"))
    assert pace.main(["--write"]) == pace.main([]) == pace.main(["--check"]) == 0
    assert pace.digest(original) in pace.REPORT.read_text()
    pace.REPORT.write_text("changed")
    assert pace.main([]) == 1 and pace.REPORT.read_text() == "changed"
    assert pace.main(["--write"]) == 0
    assert pace.REPORT.read_text() == pace.render(original)


def test_report_writer_cannot_overwrite_a_linked_file(tmp_path):
    synthetic((stamp("11:50:45"), "ok", 10, 1))
    assert pace.main(["--prepare"]) == 0
    other = tmp_path / "other"
    other.write_text("unchanged")
    pace.REPORT.symlink_to(other)
    assert pace.main(["--write"]) == 1
    assert other.read_text() == "unchanged"


@pytest.mark.parametrize(
    "edit",
    [
        {"ok_ms": [[2, 2]]},
        {"ok_ms": [[-1, 1]]},
        {"confirmed_input_tokens": 0},
        {"units": 1},
        {"status": {"ok": True}},
        {"status": {"pending": 1}},
        {"start_utc": "12:13:01"},
        {"payload": "unwanted"},
    ],
)
def test_offline_replay_rejects_changed_periods_or_extra_fields(edit):
    path = synthetic((stamp("11:50:45"), "ok", 10, 1), (stamp("12:13:00"), "ok", 10, 2))
    proof = json.loads(pace.collect(path))
    proof["periods"][-1].update(edit)
    pace.EVIDENCE.write_bytes(pace.canonical(proof) + b"\n")
    assert pace.main(["--write"]) == 1
    assert not pace.REPORT.exists()
