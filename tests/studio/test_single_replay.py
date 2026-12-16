"""Exercise complete primary-screen waves with synthetic, locally generated provider receipts."""

import json
import sqlite3
from collections import Counter
from contextlib import closing
from itertools import batched

import pytest

from research.data_recovery import cohort_expenses as costs
from research.data_recovery import (
    expansion,
    expenses,
    inventory,
    receipts,
    single_replay,
    single_screen,
)
from research.data_recovery.queue import file_hash
from research.data_recovery.receipts import canonical, digest
from scripts.studio.field import decision_ledger as decision
from tests.studio import test_cohort_expenses as samples


def seed_inventory(pool):
    """Supply three shuffled priority rows and an unrepresented game's coverage control."""
    historical = pool == "older"
    database, manifest = (
        (inventory.OLDER_DB, inventory.OLDER_MANIFEST)
        if historical
        else (inventory.DB, inventory.MANIFEST)
    )
    answer = json.loads(samples.reply(True))
    screen = answer["answers"]["screen"]
    screen["choice"] = "noise" if historical else "uncertain"
    screen["probabilities"] = {k: int(k == screen["choice"]) for k in screen["probabilities"]}
    answers = {"priority": samples.reply(True), "control": canonical(answer)}
    lines = []
    for app in (3, 1, 4, 2):
        # The dock 15 request falls in the fixed low-tail audit sample.
        dock = 15 if app == 4 and historical else app
        text = (
            f"At dock {dock} when I rent the green boat, I pay an extra coin for every late return."
        )
        if app == 3:
            text = "The dock was closed for the winter."  # No literal cues for the proposal.
        span = digest(text.encode())
        key = f"synthetic-{app}"
        source = dict(key=key, language="english", sha256=digest(key.encode()))
        row = dict(
            key=f"{key}-{span[:10]}",
            source=source,
            span=dict(sha256=span),
            passage=text,
            app=app,
            genre="rpg",
            rank=1,
            sample="review",
            starting=0,
        )
        lines.append(canonical(row) + b"\n")
    path = inventory.data_path(pool)
    samples.write(path, b"".join(lines))
    queue = dict(parent=expansion.PARENT, queue=file_hash(path), eligible=len(lines))
    plan = dict(queues={pool: queue}, routing=file_hash(inventory.PUBLIC / "thresholds.json"))
    samples.write(manifest, canonical(plan))
    with closing(sqlite3.connect(database)) as db, db:
        db.executescript(inventory.SCHEMA)
        db.execute("INSERT INTO version VALUES(?)", (file_hash(manifest),))
        db.executemany(inventory.INSERT, inventory.input_rows(pool, path, {}, set()))
        db.execute(
            """UPDATE inputs SET route='prioritize', useful=1, noise=0, tokens=7, response=?""",
            (digest(answers["priority"]),),
        )
        db.execute(
            "UPDATE inputs SET route=?, useful=0, noise=?, response=? WHERE app=4",
            ("audit" if historical else "retain", int(historical), digest(answers["control"])),
        )
    database.chmod(0o600)
    return answers


@pytest.fixture
def population(request):
    return getattr(request, "param", "depth")


@pytest.fixture
def wave(tmp_path, monkeypatch, request, population):
    pool = {"depth": "fresh", "tail": "extension", "earlier": "older"}[population]
    monkeypatch.setattr(decision, "LEDGER", tmp_path / "account" / "ledger.sqlite")
    monkeypatch.setattr(receipts, "DB", tmp_path / "flash.sqlite")
    monkeypatch.setattr(expenses, "METER", tmp_path / "meter.sqlite")
    monkeypatch.setattr(inventory, "PRIVATE", tmp_path)
    monkeypatch.setattr(inventory, "PUBLIC", tmp_path)
    monkeypatch.setattr(inventory, "DB", tmp_path / "inventory.sqlite")
    monkeypatch.setattr(inventory, "MANIFEST", tmp_path / "inventory.json")
    monkeypatch.setattr(inventory, "OLDER_DB", tmp_path / "older.sqlite")
    monkeypatch.setattr(inventory, "OLDER_MANIFEST", tmp_path / "older.json")
    monkeypatch.setattr(inventory, "register", lambda: None)
    monkeypatch.setattr(expansion, "PUBLIC", tmp_path / "plans")
    monkeypatch.setattr(expansion, "SEGMENTS", {population: {pool: (1, None)}})
    monkeypatch.setattr(expansion, "WIDTH", 2)
    monkeypatch.setattr(expansion, "HOLDOUTS", ())
    monkeypatch.setattr(expansion, "exclusions", set)
    monkeypatch.setattr(single_screen, "DIRECTORY", tmp_path / "primary-screen")
    monkeypatch.setattr(single_screen, "method", lambda: dict(policy=digest(b"synthetic")))
    monkeypatch.setattr(single_replay, "OUTPUT", tmp_path / "costs")
    decision.initialize(decision.LEDGER)
    samples.execute(receipts.DB, receipts.SCHEMA)
    samples.execute(
        expenses.METER,
        """CREATE TABLE requests(utc TEXT,stage TEXT,digest TEXT,amount INTEGER,
        model TEXT,fingerprint TEXT,prompt INTEGER,cached INTEGER,generated INTEGER,
        ms REAL,finish TEXT)""",
    )
    for name in ("policy.json", "thresholds.json"):
        samples.write(inventory.PUBLIC / name, b"{}")
    answers = seed_inventory(pool)
    groups, plan = expansion.prepare(population, write=True)
    for kind, refs in groups.items():
        folder = single_screen.folder(population, kind)
        folder.mkdir(mode=0o700, parents=True)
        seal = single_screen.contract(population, kind, plan)
        samples.write(folder / "method.json", canonical(seal) + b"\n")
        monkeypatch.setattr(samples, "reply", lambda screen, raw=answers[kind]: raw)
        fake = samples.Synthetic(getattr(request, "param", None) if kind == "control" else None)
        for i, batch in enumerate(batched(refs, expansion.WIDTH)):
            rows = [single_screen.assess(fake, fake, ref) for ref in batch]
            path = single_screen.output(population, kind, i)
            samples.write(path, b"".join(canonical(row) + b"\n" for row in rows))
    stage = "older-15" if pool == "older" else pool
    samples.execute(decision.LEDGER, "UPDATE calls SET stage=?", (stage,))
    return single_replay.OUTPUT / f"primary-{population}.json"


def test_exact_replay_and_read_only_connections(wave, monkeypatch, capsys):
    connect = sqlite3.connect
    opened = Counter()

    def readonly(database, **options):
        assert options["uri"] and database.endswith("?mode=ro")
        opened[database] += 1
        return connect(database, **options)

    monkeypatch.setattr(sqlite3, "connect", readonly)
    pairs, report = single_replay.run("depth")
    assert not wave.parent.exists()
    assert opened == {
        expenses.uri(inventory.DB): 1,
        expenses.uri(decision.LEDGER): 1,
        expenses.uri(receipts.DB): 1,
        expenses.uri(expenses.METER): 2,
    }
    assert report["ready"] and report["wave"] == "depth"
    assert report["manifest"] == file_hash(expansion.PUBLIC / "depth.json")
    assert report["protocol"] == single_screen.method()
    assert report["files"] == {
        f"{kind}/result-{i:05d}.jsonl": file_hash(single_screen.output("depth", kind, i))
        for kind, i in (("priority", 0), ("priority", 1), ("control", 0))
    }
    assert [ref["app"] for ref, _ in pairs["priority"]] == [1, 2, 3]
    assert [ref["route"] for ref, _ in pairs["control"]] == ["retain"]
    for rows in pairs.values():
        assert all(ref["item"] == row["key"] and "independent" not in row for ref, row in rows)
    priority, control = (report["by_kind"][kind] for kind in expansion.KINDS)
    assert (priority["rows"], priority["proposed"]) == (3, 2)
    assert priority["outcomes"] == {"supported": 2, "witness": 1}
    assert priority["decision"]["stages"].keys() == {"screen"}
    google = priority["decision"]["attributable"]
    assert google["status"] == {"ok": 3, "http-429": 3}
    assert google["confirmed_usd"] == "0.0000021" and google["reserved_usd"] == "0.0786432"
    assert priority["decision"]["additional_after_screening"]["attempts"] == 0
    assert priority["flash"]["attributable"]["attempts"] == 9
    assert control["outcomes"] == {"supported": 1} and not control["holds"]
    assert control["flash"]["additional_after_screening"]["confirmed_cny"] == "0.00016260"
    assert all(stage["attempts"] == 1 for stage in control["flash"]["stages"].values())
    for _ in range(2):
        assert single_replay.main(["depth", "--write"]) == 0
        assert capsys.readouterr().out.encode() == wave.read_bytes() == canonical(report) + b"\n"
    assert not any(x in wave.read_text() for x in ("green boat", "synthetic-", "blind-index"))
    assert all(row["screen"] not in wave.read_text() for rows in pairs.values() for _, row in rows)


@pytest.mark.parametrize(
    "population,pool,route",
    [("tail", "extension", "retain"), ("earlier", "older", "audit")],
    indirect=["population"],
)
def test_extension_and_historical_screen_receipts(wave, population, pool, route):
    pairs, report = single_replay.run(population, write=True)
    assert report["ready"] and wave.read_bytes() == canonical(report) + b"\n"
    assert [ref["route"] for ref, _ in pairs["control"]] == [route]
    assert all(ref["pool"] == pool for rows in pairs.values() for ref, _ in rows)
    assert report["by_kind"]["control"]["decision"]["attributable"]["retry_attempts"] == 1


@pytest.mark.parametrize("wave", [*costs.FLASH, "pending"], indirect=True)
def test_transport_stops_and_pending_holds_prevent_sealing(wave, request, capsys):
    failure = request.node.callspec.params["wave"]
    pending = failure == "pending"
    stage = "scope-reader" if pending else failure
    assert single_replay.main(["depth", "--write"]) == int(pending)
    report = json.loads(capsys.readouterr().out)
    assert wave.exists() == report["ready"] == (not pending)
    control = report["by_kind"]["control"]
    assert control["proposed"] == int(stage != "literal-claim")
    assert control["outcomes"] == {"transport": 1, "supported": 0}
    assert control["holds"] == {stage: 1}
    assert control["flash"]["attributable"]["attempts"] == costs.FLASH.index(stage) + 1
    charge = control["flash"]["stages"][stage]
    assert charge["status"] == {("pending" if pending else "unsettled"): 1}
    assert charge["confirmed_cny"] == "0.00000000"
    assert charge["reserved_cny"] == charge["upper_cny"] != "0.00000000"


@pytest.mark.parametrize(
    "damage",
    [
        "wrong method",
        "missing control",
        "extra block",
        "reordered",
        "missing row",
        "extra row",
        "forged classifier",
        "noncanonical",
        "unsafe permissions",
        "linked output",
        "missing policy",
        "changed queue",
        "changed inventory",
        "changed manifest",
        "missing receipt",
        "unbalanced",
        "meter mismatch",
    ],
)
def test_no_partial_or_damaged_wave_and_no_private_diagnostics(wave, damage, capsys):
    path = single_screen.output("depth", "priority", 0)
    first, last = path.read_bytes().splitlines(keepends=True)
    match damage:
        case "wrong method":
            (path.parent / "method.json").write_bytes(b"{}\n")
        case "missing control":
            single_screen.output("depth", "control", 0).unlink()
        case "extra block":
            samples.write(single_screen.output("depth", "control", 1), first)
        case "reordered":
            path.write_bytes(last + first)
        case "missing row":
            path.write_bytes(first)
        case "extra row":
            path.write_bytes(first + last + first)
        case "forged classifier":
            path.write_bytes(canonical(dict(json.loads(first), independent={})) + b"\n" + last)
        case "noncanonical":
            path.write_bytes(b" " + first + last)
        case "unsafe permissions":
            path.chmod(0o644)
        case "linked output":
            wave.parent.mkdir()
            wave.symlink_to(path.parent / "absent")
        case "missing policy":
            (inventory.PUBLIC / "policy.json").unlink()
        case "changed queue":
            inventory.data_path("fresh").write_bytes(b"{}\n")
        case "changed inventory":
            samples.execute(inventory.DB, "UPDATE inputs SET noise=0.1 WHERE app=4")
        case "changed manifest":
            (expansion.PUBLIC / "depth.json").write_bytes(b"{}\n")
        case "missing receipt":
            samples.execute(receipts.DB, "DELETE FROM calls WHERE stage='reread'")
        case "unbalanced":
            samples.execute(decision.LEDGER, "UPDATE account SET used=0")
        case "meter mismatch":
            samples.execute(expenses.METER, "UPDATE requests SET amount=0")
    assert single_replay.main(["depth", "--write"]) == 1
    captured = capsys.readouterr()
    assert not captured.err and not wave.exists()
    assert json.loads(captured.out) == dict(
        schema=single_replay.VERSION, ready=False, error="Reconciliation failed"
    )


def test_seal_covers_receipt_metadata_even_on_read(wave):
    single_replay.run("depth", write=True)
    before = wave.read_bytes()
    samples.execute(decision.LEDGER, "UPDATE calls SET ts=ts+1")
    for write in (False, True):
        with pytest.raises(expenses.Inconsistent, match="Changed primary-screen report"):
            single_replay.run("depth", write=write)
        assert wave.read_bytes() == before


def test_cannot_seal_a_new_protocol_over_old_results(wave, monkeypatch):
    assess = single_screen.assess

    def change_during_replay(ledger, cache, ref):
        monkeypatch.setattr(single_screen, "method", lambda: dict(policy=digest(b"changed")))
        return assess(ledger, cache, ref)

    monkeypatch.setattr(single_screen, "assess", change_during_replay)
    with pytest.raises(expenses.Inconsistent, match="Registration changed"):
        single_replay.run("depth", write=True)
    assert not wave.exists()


def test_forbid_old_or_partial_waves_and_live_options(capsys):
    for args in (["coverage"], ["depth-fresh-1-10"], ["depth", "--live"]):
        assert single_replay.main(args) == 1
        assert not json.loads(capsys.readouterr().out)["ready"]
