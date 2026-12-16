"""Exercise the full extraction chain using local synthetic receipts only."""

import json
import sqlite3
from contextlib import closing
from datetime import datetime

import pytest

from funatlas.flash import Completion, Usage, request_digest
from funatlas.studio.billing import FINGERPRINT, charged, reserved
from research.data_recovery import blind_index, entailment, expenses, inventory, receipts, transport
from research.data_recovery import cohort_expenses as costs
from research.data_recovery.receipts import canonical, digest
from scripts.studio.field import decision_ledger as decision
from scripts.studio.field import decision_screen


def write(path, data):
    path.write_bytes(data)
    path.chmod(0o600)


def execute(path, sql, values=()):
    with closing(sqlite3.connect(path, timeout=0)) as db, db:
        db.execute(sql, values)
    path.chmod(0o600)


def reply(screen):
    answers = {}
    for key, test in ({"screen": decision_screen.PROMPT} if screen else blind_index.TESTS).items():
        label = {"screen": "useful", "topic": "economy", "mode": "rule"}.get(key, "pass")
        answers[key] = dict(
            type="choice",
            choice=label,
            confidence=1,
            probabilities={k: int(k == label) for k in test["criteria"]},
        )
    usage = dict(total_input_tokens=7, total_output_tokens=0, total_tokens=7)
    return canonical(dict(answers=answers, usage=usage))


class Synthetic:
    """Generate a frozen example and provider ledgers with the same request builders."""

    def __init__(self, failure):
        self.failure = failure
        self.cache = {}

    def call(self, stage, body, client):
        screen = stage == "replay"
        stage = "fresh" if screen else stage
        key = digest(body)
        raw = reply(screen)
        held = not screen and self.failure in ("decision-pending", "invalid", "unsettled")
        with closing(sqlite3.connect(decision.LEDGER)) as db, db:
            if screen:
                db.execute(
                    "INSERT INTO calls VALUES(NULL,?,?,1,'http-429',?,8,NULL,NULL)",
                    (key, stage, decision.MAX_INPUT),
                )
            if held:
                status = self.failure.removeprefix("decision-")
                ms = None if status == "pending" else 10
                content = b"{}" if status == "invalid" else None
                db.execute(
                    "INSERT INTO calls VALUES(NULL,?,?,2,?,?,?,?,?)",
                    (
                        key,
                        stage,
                        status,
                        decision.MAX_INPUT,
                        ms,
                        content,
                        digest(content) if content else None,
                    ),
                )
            else:
                db.execute(
                    "INSERT INTO calls VALUES(NULL,?,?,2,'ok',7,10,?,?)",
                    (key, stage, raw, digest(raw)),
                )
            db.execute("UPDATE account SET used=(SELECT sum(units) FROM calls)")
        if held:
            raise transport.Unresolved(stage, key, status)
        return raw

    def get(self, stage, body):
        key = request_digest(body)
        if key in self.cache:
            return self.cache[key]
        peak = stage in ("literal-claim", "scope-reader")
        start = "2026-12-16T01:00:00Z" if peak else "2026-12-16T04:00:00Z"
        # The reservation predates the morning tariff boundary.
        meter = ("2026-12-16T00:59:59Z", receipts.STAGES + stage, key)
        hold = reserved(body)
        if self.failure == stage or (self.failure == "pending" and stage == "scope-reader"):
            status = "pending" if self.failure == "pending" else "unsettled"
            execute(
                receipts.DB,
                "INSERT INTO calls VALUES(?,?,?,?,NULL,NULL,0,?)",
                (key, stage, key, status, hold),
            )
            if status != "pending":
                execute(
                    expenses.METER,
                    "INSERT INTO requests(utc,stage,digest,amount) VALUES(?,?,?,?)",
                    (*meter, hold),
                )
            raise transport.Unresolved(stage, key, status)
        content = {
            "literal-claim": dict(
                rule="returning a rented boat late adds a fee of one coin",
                topic="economy",
                mechanic="boat rental penalty",
                operation="rent the green boat",
                consequence="pay an extra coin",
            ),
            "clause-review": {"verdict": "ok"},
            "reread": dict(mode="rule", topics=["economy"]),
            "scope-reader": dict.fromkeys(entailment.CRITERIA, "yes"),
        }[stage]
        result = Completion(
            input_sha256=key,
            requested_at=datetime.fromisoformat(start),
            model=receipts.MODEL,
            fingerprint=FINGERPRINT,
            ms=14,
            finish="stop",
            usage=Usage(prompt_tokens=20, prompt_cache_hit_tokens=5, completion_tokens=3),
            content=canonical(content).decode(),
        )
        raw = result.model_dump_json()
        execute(
            receipts.DB,
            "INSERT INTO calls VALUES(?,?,?,'complete',?,?,?,?)",
            (key, stage, key, raw, digest(raw.encode()), receipts.priced(result), hold),
        )
        execute(
            expenses.METER,
            "INSERT INTO requests VALUES(?,?,?,?,?,?,20,5,3,14,'stop')",
            (*meter, charged(result), receipts.MODEL, FINGERPRINT),
        )
        self.cache[key] = result
        return result


@pytest.fixture
def sample(tmp_path, monkeypatch, request):
    monkeypatch.setattr(decision, "LEDGER", tmp_path / "account" / "test.sqlite")
    monkeypatch.setattr(receipts, "DB", tmp_path / "cache.sqlite")
    monkeypatch.setattr(expenses, "METER", tmp_path / "meter.sqlite")
    monkeypatch.setattr(inventory, "DB", tmp_path / "inventory.sqlite")
    monkeypatch.setattr(inventory, "MANIFEST", tmp_path / "inventory.json")
    monkeypatch.setattr(inventory, "PRIVATE", tmp_path)
    monkeypatch.setattr(costs.expansion, "LOCAL", tmp_path)
    monkeypatch.setattr(costs.breadth, "PRIVATE", tmp_path)
    monkeypatch.setattr(costs, "OUTPUT", tmp_path / "costs")
    decision.initialize(decision.LEDGER)
    execute(receipts.DB, receipts.SCHEMA)
    execute(
        expenses.METER,
        """CREATE TABLE requests(utc TEXT,stage TEXT,digest TEXT,amount INTEGER,
        model TEXT,fingerprint TEXT,prompt INTEGER,cached INTEGER,generated INTEGER,
        ms REAL,finish TEXT)""",
    )
    fake = Synthetic(getattr(request, "param", None))
    item = costs.Item(
        "synthetic-key",
        "When I rent the green boat, I pay an extra coin for every late return.",
    )
    source = dict(
        key=item.key,
        passage=item.passage,
        app=1,
        span=dict(sha256=digest(item.passage.encode())),
        source=dict(sha256=digest(b"document")),
    )
    line = canonical(source)
    for pool in inventory.SOURCES:
        write(inventory.data_path(pool), line)
    queues = {pool: dict(parent=costs.PARENT, queue=digest(line)) for pool in inventory.SOURCES}
    write(inventory.MANIFEST, canonical(dict(queues=queues)))
    with closing(sqlite3.connect(inventory.DB)) as db, db:
        db.row_factory = sqlite3.Row
        db.executescript(inventory.SCHEMA)
        db.execute("INSERT INTO version VALUES(?)", (costs.file_hash(inventory.MANIFEST),))
        db.execute(
            inventory.INSERT,
            (
                "fresh",
                1,
                0,
                len(line),
                digest(line),
                item.key,
                1,
                "rpg",
                "english",
                "review",
                source["source"]["sha256"],
                source["span"]["sha256"],
                0,
                0,
                "candidate",
                digest(decision_screen.message(item.passage)),
            ),
        )
        db.execute(
            "UPDATE inputs SET route='prioritize',useful=1,noise=0,tokens=7,response=?",
            (digest(reply(True)),),
        )
        ref = db.execute("SELECT * FROM inputs").fetchone()
    inventory.DB.chmod(0o600)
    row = transport.assess(fake, None, fake, ref)
    scopes = b""
    if "checked" in row:
        check = entailment.check(fake, item, costs.Card.model_validate(row["checked"]))
        scopes = canonical(dict(key=item.key, **check)) + b"\n"
    for name in ("breadth-a", "breadth-b", "reach"):
        write(costs.breadth.scope_file(name), scopes)
    folder = tmp_path / "coverage-priority"
    folder.mkdir(mode=0o700)
    write(folder / "method.json", canonical(dict(batch="group")))
    block = costs.work.output(folder, 0, False)
    write(block, canonical(row) + b"\n")
    inputs = dict(
        wave="coverage",
        method={},
        rows=1,
        outcome={row["outcome"]: 1},
        files={"priority/" + block.name: costs.file_hash(block)},
        final={row["outcome"]: 1},
        dispositions={"ok": 1},
    )
    plan = dict(groups={"priority": dict(count=1, sha256="group")})
    monkeypatch.setattr(costs, "panel", lambda name: (inputs, (("priority", 0, 1),), plan, {}))
    return row, inputs, block


def test_all_stages_and_shared_receipts(sample, capsys):
    assert costs.main(["breadth-a"]) == 0
    stdout = capsys.readouterr().out
    assert not costs.OUTPUT.exists()
    assert all(
        value not in stdout for value in (sample[0]["screen"], "green boat", "synthetic-key")
    )
    report = json.loads(stdout)
    flash, google = report["flash"], report["decision"]
    assert report["ready"] and report["scope_verdicts"] == {"ok": 1}
    assert flash["attributable"]["confirmed_cny"] == "0.00016260"
    assert flash["attributable"]["peak_calls"] == flash["attributable"]["off_peak_calls"] == 2
    assert all(v["distinct_requests"] == 1 for v in flash["stages"].values())
    assert google["attributable"]["status"] == {"ok": 2, "http-429": 1}
    assert google["attributable"]["retry_attempts"] == 1
    assert google["attributable"]["confirmed_usd"] == "0.0000014"
    assert google["attributable"]["reserved_usd"] == "0.0262144"
    assert google["additional_after_screening"]["confirmed_usd"] == "0.0000007"
    assert costs.build("reach")["receipts_sha256"] == report["receipts_sha256"]
    shared = costs.build("breadth-b", after=["breadth-a"])
    for provider in ("decision", "flash"):
        assert shared[provider]["shared_with_prior"] == report[provider]["attributable"]
        assert shared[provider]["additional_after_screening"]["attempts"] == 0


@pytest.mark.parametrize("sample", [*costs.FLASH, "pending"], indirect=True)
def test_transport_reservations_are_never_confirmed(sample, request, capsys):
    failed = request.node.callspec.params["sample"]
    pending = failed == "pending"
    assert costs.main(["breadth-a", "--write"]) == int(pending)
    report = json.loads(capsys.readouterr().out)
    assert report["ready"] is not pending and costs.OUTPUT.exists() is not pending
    stage = "scope-reader" if pending else failed
    assert report["flash"]["attributable"]["attempts"] == costs.FLASH.index(stage) + 1
    hold = report["flash"]["stages"][stage]
    assert hold["status"] == {("pending" if pending else "unsettled"): 1}
    assert hold["confirmed_cny"] == "0.00000000"
    assert hold["reserved_cny"] == hold["upper_cny"] != "0.00000000"
    if stage == "reread":
        # transport.assess drops intermediate evidence on this failure.
        assert "independent" not in sample[0]
        assert report["decision"]["stages"]["blind-index"]["attempts"] == 1


@pytest.mark.parametrize("sample", ["decision-pending", "invalid", "unsettled"], indirect=True)
def test_independent_hold_does_not_release_google_reserves(sample, capsys):
    status = sample[0]["hold"]["status"]
    assert costs.main(["breadth-a", "--write"]) == int(status != "unsettled")
    result = json.loads(capsys.readouterr().out)
    assert costs.OUTPUT.exists() == result["ready"] == (status == "unsettled")
    held = result["decision"]["stages"]["blind-index"]
    assert held["status"] == {status: 1} and held["confirmed_input_tokens"] == 0
    assert held["reserved_usd"] == "0.0262144"
    assert result["decision"]["attributable"]["reserved_usd"] == "0.0524288"
    assert result["flash"]["stages"]["reread"]["attempts"] == 0


@pytest.mark.parametrize(
    ("target", "sql"),
    [
        ("decision", "UPDATE account SET cap=cap-1"),
        ("decision", "UPDATE account SET used=0"),
        ("decision", "UPDATE calls SET stage='other' WHERE status='http-429'"),
        ("decision", "UPDATE calls SET checksum='bad'"),
        ("decision", "UPDATE calls SET units=1 WHERE status='http-429'"),
        ("decision", "UPDATE calls SET status='unsettled' WHERE status='http-429'"),
        ("decision", "DELETE FROM calls WHERE stage='blind-index'"),
        ("cache", "UPDATE calls SET body='bad'"),
        ("cache", "UPDATE calls SET stage='literal-claim'"),
        ("cache", "UPDATE calls SET reservation=reservation+1"),
        ("cache", "DELETE FROM calls WHERE stage='reread'"),
        ("meter", "UPDATE requests SET amount=0"),
        ("meter", "UPDATE requests SET stage='data05-other'"),
        ("meter", "INSERT INTO requests SELECT * FROM requests"),
        ("meter", "DELETE FROM requests"),
        ("inventory", "UPDATE inputs SET request='bad'"),
    ],
)
def test_corruption_fails_closed_without_private_diagnostics(sample, target, sql, capsys):
    paths = dict(
        decision=decision.LEDGER, cache=receipts.DB, meter=expenses.METER, inventory=inventory.DB
    )
    execute(paths[target], sql)
    assert costs.main(["breadth-a", "--write"]) == 1
    captured = capsys.readouterr()
    assert not captured.err and not costs.OUTPUT.exists()
    assert json.loads(captured.out) == dict(
        schema=costs.VERSION, ready=False, error="Reconciliation failed"
    )


def test_unbound_keys_and_orphan_scope_are_rejected(sample):
    row, inputs, block = sample
    scope = costs.breadth.scope_file("breadth-a")
    original = scope.read_bytes()
    write(scope, original + b"null\n")
    with pytest.raises(expenses.Inconsistent, match="Orphan scope"):
        costs.build("breadth-a")
    write(scope, original)
    write(block, canonical(dict(row, final_request=row["request"])) + b"\n")
    with pytest.raises(expenses.Inconsistent, match="Changed block"):
        costs.build("breadth-a")
    inputs["files"]["priority/" + block.name] = costs.file_hash(block)
    with pytest.raises(expenses.Inconsistent, match="replay mismatch"):
        costs.build("breadth-a")


def test_readonly_snapshot_bound_and_report_seal(sample, capsys):
    with costs.reader(receipts.DB) as db, pytest.raises(sqlite3.OperationalError, match="readonly"):
        db.execute("DELETE FROM calls")
    with costs.reader(receipts.DB) as db:
        keys = {row[0] for row in db.execute("SELECT key FROM calls")}
    meter = costs.meter_rows(keys)
    next(meter)
    # An active writer can commit even in DELETE journal mode.
    execute(expenses.METER, "INSERT INTO requests(stage) VALUES('unrelated')")
    assert len(list(meter)) == 3
    assert costs.main(["breadth-a", "--write"]) == 0
    path = costs.OUTPUT / "breadth-a.json"
    data = path.read_bytes()
    assert capsys.readouterr().out.encode() == data
    assert costs.main(["breadth-a", "--write"]) == 0
    execute(decision.LEDGER, "UPDATE calls SET ts=ts+1")
    assert costs.main(["breadth-a", "--write"]) == 1
    assert path.read_bytes() == data
    receipts.DB.unlink()
    assert costs.main(["breadth-a"]) == 1 and not receipts.DB.exists()
