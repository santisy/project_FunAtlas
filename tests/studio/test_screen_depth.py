"""Use only synthetic Steam queues and a disposable offline Decision ledger."""

import csv
import json
import sqlite3
from collections import Counter
from contextlib import closing
from itertools import count

import pytest

from research.data_recovery import inventory, older_queue, routing
from research.data_recovery import screen_depth as report
from research.data_recovery.queue import PARENT, file_hash
from research.data_recovery.receipts import canonical, digest
from scripts.studio.field import decision_ledger as ledger
from scripts.studio.field import decision_screen as screen

GAMES = {
    app: dict(genre="arcade" if app % 2 else "puzzle", retained_docs=depth)
    for app, depth in enumerate((0, 1, 0, 9, 0, 10, 3), 101)
}
POOLS = {
    "fresh": [
        (101, "en-up", "prioritize"),
        (104, "zh-down", "hold"),
        (106, "en-down", "prioritize"),
    ],
    "recover": [(102, "en-recent-down", "retain")],
    "extension": [(103, "zh-up", "audit"), (103, "en-up", "defer")],
    "older": [
        (101, "zh-up", "prioritize"),
        (102, "zh-down", "prioritize"),
        (105, "en-up", "prioritize"),
    ],
}


def _source(pool, rank, app, sample, route):
    # Hit both sides of the deterministic audit split under the revised low-tail rule.
    for number in count():
        text = f"Invented private example {pool} round {rank} turn {number}"
        request = digest(screen.message(text))
        if (
            route not in ("audit", "defer")
            or routing.scheduling(
                dict(request=request, action="retain", probabilities=dict(noise=0.6, useful=0.05))
            )
            == route
        ):
            break
    span = digest(text.encode())
    key = f"private-key-{pool}-{rank}"
    return dict(
        key=f"{key}-{span[:10]}",
        app=app,
        sample=sample,
        genre=GAMES[app]["genre"],
        rank=rank,
        passage=text,
        starting=GAMES[app]["retained_docs"],
        span=dict(sha256=span),
        source=dict(
            key=key,
            language="english" if sample.startswith("en") else "schinese",
            recommended=sample.endswith("up"),
            sha256=digest((text + ".").encode()),
        ),
    )


def _reply(route):
    obj = dict(
        model=screen.MODEL,
        usage=dict(total_tokens=20, total_input_tokens=20, total_output_tokens=0),
    )
    if route == "hold":
        obj["prompt_feedback"] = {"blocked": True}
    else:
        useful, noise = {"prioritize": (0.8, 0.1), "retain": (0.35, 0.1)}.get(route, (0.05, 0.6))
        p = dict(useful=useful, noise=noise, uncertain=1 - useful - noise)
        obj["answers"] = dict(
            screen=dict(
                probabilities=p, confidence=max(p.values()), choice=max(p, key=p.get), type="choice"
            )
        )
    return canonical(obj)


def _save(path, *rows):
    path.write_bytes(b"".join(canonical(row) + b"\n" for row in rows))
    path.chmod(0o600)
    return file_hash(path)


def _edit(path, *queries):
    with closing(sqlite3.connect(path)) as db, db:
        for query in queries:
            db.execute(query)


def _make_inventory(older, sources, masks, provider):
    path, seal = (
        (inventory.OLDER_DB, inventory.OLDER_MANIFEST)
        if older
        else (inventory.DB, inventory.MANIFEST)
    )
    controls = ({}, set()) if older else inventory.controls()
    plan = dict(queues={}, routing=file_hash(inventory.PUBLIC / "thresholds.json"))
    with closing(sqlite3.connect(path)) as db, db:
        db.executescript(inventory.SCHEMA)
        for pool in ("older",) if older else inventory.SOURCES:
            raw = inventory.data_path(pool)
            apps = {r["app"] for r in sources[pool]}
            info = plan["queues"][pool] = dict(
                parent=PARENT,
                queue=_save(raw, *sources[pool]),
                eligible=len(sources[pool]),
                games=len(apps),
                zero_start=sum(GAMES[a]["retained_docs"] == 0 for a in apps),
                distribution=dict(Counter(r["source"]["language"] for r in sources[pool])),
            )
            if older:
                info.update(
                    format="funatlas-older-queue-1",
                    through=older_queue.TOTAL,
                    streams=older_queue.TOTAL,
                    frame_sha256=report.pagination.FRAME_SHA256,
                    inventory_sha256=older_queue.INVENTORY_SHA256,
                    tsv_sha256=_save(older_queue.PUBLIC.with_suffix(".tsv"), {"synthetic": True}),
                )
                _save(older_queue.PUBLIC, info)
            else:
                plan.update(masks)
            for row, (_, _, route) in zip(
                inventory.input_rows(pool, raw, *controls), POOLS[pool], strict=True
            ):
                db.execute(inventory.INSERT, row)
                key = row[-1]
                if pool == "recover":
                    provider.execute(
                        """INSERT INTO calls(digest,stage,ts,status,units,elapsed_ms)
                              VALUES(?, 'earlier', 1, 'http-429', ?, 10)""",
                        (key, ledger.MAX_INPUT),
                    )
                reply = _reply(route)
                provider.execute(
                    """INSERT INTO calls(digest,stage,ts,status,units,elapsed_ms,content,checksum)
                        VALUES(?, 'replay', 2, 'ok', 20, 5, ?, ?)""",
                    (key, reply, digest(reply)),
                )
                _, p = screen.parse(reply)
                db.execute(
                    """UPDATE inputs SET response=?,route=?,useful=?,noise=?,tokens=20
                    WHERE request=?""",
                    (digest(reply), route, p and p["useful"], p and p["noise"], key),
                )
        plan.update(
            cohorts=dict(db.execute("SELECT cohort,count(*) FROM inputs GROUP BY cohort")),
            titles=db.execute("SELECT count(distinct app) FROM inputs").fetchone()[0],
            zero_start=db.execute(
                "SELECT count(distinct app) FROM inputs WHERE depth=0"
            ).fetchone()[0],
        )
        db.execute("INSERT INTO version VALUES(?)", (_save(seal, plan),))
    path.chmod(0o600)


@pytest.fixture
def setup(tmp_path, monkeypatch):
    root = tmp_path / "private"
    root.mkdir(mode=0o700)
    for key, value in dict(
        LOCAL=root,
        PRIVATE=root,
        DB=root / "original.sqlite",
        OLDER_DB=root / "older.sqlite",
        MANIFEST=tmp_path / "inventory.json",
        OLDER_MANIFEST=tmp_path / "older.json",
    ).items():
        monkeypatch.setattr(inventory, key, value)
    monkeypatch.setattr(older_queue, "PUBLIC", tmp_path / "older-queue.json")
    monkeypatch.setattr(ledger, "LEDGER", root / "fake.sqlite")
    monkeypatch.setattr(report, "PUBLIC", tmp_path / "screen-depth.json")
    monkeypatch.setattr(report, "BATCH", 2)
    monkeypatch.setattr(report.pagination, "_games", lambda: GAMES)
    sources = {
        pool: [_source(pool, j, *row) for j, row in enumerate(rows, 1)]
        for pool, rows in POOLS.items()
    }
    masks = dict(
        study=_save(
            root / "mapping.jsonl",
            dict(source=sources["fresh"][0]["source"]["sha256"]),
            *(dict(source=f"m{i}") for i in range(719)),
        ),
        confirmation=_save(
            root / "confirm.jsonl",
            sources["recover"][0],
            *(dict(source=dict(sha256=f"c{i}")) for i in range(1079)),
        ),
        relabel=_save(
            root / "relabel-draw.jsonl",
            dict(key=sources["extension"][0]["key"]),
            *(dict(key=f"r{i}") for i in range(359)),
        ),
    )
    with closing(sqlite3.connect(ledger.LEDGER)) as provider, provider:
        provider.executescript(ledger.SCHEMA)
        provider.execute(
            "INSERT INTO account VALUES(1,?,?,?,0)",
            (ledger.VERSION, ledger.LIMIT, ledger.MAX_INPUT + 180),
        )
        _make_inventory(False, sources, masks, provider)
        monkeypatch.setattr(older_queue, "INVENTORY_SHA256", file_hash(inventory.MANIFEST))
        _make_inventory(True, sources, masks, provider)
    ledger.LEDGER.chmod(0o600)
    return sources


def test_complete_offline_replay_includes_zero_games_and_controls(setup):
    paths = (inventory.DB, inventory.OLDER_DB, ledger.LEDGER)
    before = list(map(file_hash, paths))
    result = report.build(write=True)
    assert result == report.build(verify=True) == report.build(write=True)
    assert result == json.loads(report.PUBLIC.read_bytes())
    assert list(map(file_hash, paths)) == before
    total = result["total"]
    assert total["games"] == 7 and total["games_with_documents"] == 6
    assert total["documents"] == total["scored"] == 9 and total["pending"] == 0
    assert [total[k] for k in report.ROUTES] == [5, 1, 1, 1, 1]
    assert total["tokens"] == 180 and total["unjoined"] == 0
    assert [total[k] for k in report.MIX] == [5, 4, 5, 4]
    assert [total["priority_" + k] for k in report.MIX] == [3, 2, 3, 2]
    assert total["priority_games"] == 4
    assert total["parent_below_1_games"] == 3 and total["parent_below_10_games"] == 6
    assert total["priority_parent_below_1"] == 2 and total["priority_parent_below_10"] == 3
    assert total["older_first_priority_games"] == 2 and total["older_new_games_with_priority"] == 1
    assert total["older_first_priority_parent_below_1"] == 1
    assert total["older_first_priority_parent_below_10"] == 2
    assert total["distribution"]["documents"]["median"] == 1
    assert total["distribution"]["priority"]["bands"]["0"] == 3
    assert result["by_pool"]["extension"]["distribution"]["documents"]["median"] == 0
    assert result["by_genre"]["puzzle"]["hold"] == 1
    assert result["by_genre"]["puzzle"]["older_first_priority_games"] == 1
    assert result["by_parent_depth"]["10+"]["priority"] == 1
    assert result["by_parent_depth"]["0"]["priority_games"] == 2
    assert result["by_pool_and_genre"]["older"]["arcade"]["priority"] == 2
    assert result["by_cohort"]["candidate"]["documents"] == 6
    assert result["by_cohort"]["development"]["priority"] == 1
    assert result["by_cohort"]["relabel"]["audit"] == 1
    table = report.PUBLIC.with_suffix(".tsv")
    assert file_hash(table) == result["tsv_sha256"]
    with table.open() as f:
        rows = list(csv.DictReader(f, delimiter="\t"))
    assert [int(r["app"]) for r in rows] == list(GAMES)
    assert rows[-1]["documents"] == rows[-1]["priority"] == "0"
    assert rows[1]["parent_depth"] == "1" and rows[1]["older_priority"] == "1"
    public = report.PUBLIC.read_bytes() + table.read_bytes()
    for marker in (
        "Invented private",
        "private-key",
        "useful",
        "noise",
        "probabilities",
        "checksum",
        setup["fresh"][0]["source"]["sha256"],
        digest(_reply("prioritize")),
    ):
        assert marker.encode() not in public


def _clear(pool):
    _edit(
        inventory.DB,
        f"""UPDATE inputs SET response=NULL, route=NULL, useful=NULL, noise=NULL,
                tokens=NULL WHERE pool='{pool}'""",
    )


def test_partial_uses_verified_receipts_but_requires_final_joins(setup, capsys):
    _clear("fresh")
    report.main(["--partial"])
    output = json.loads(capsys.readouterr().out)
    assert output["partial"] and output["includes_older"] and output["unjoined"] == 3
    assert output["scored"] == 9 and output["priority"] == 5 and output["pending"] == 0
    assert "by_genre" not in output and "distribution" not in output
    for key in ("write", "verify"):
        with pytest.raises(ValueError, match="requires every"):
            report.build(**{key: True})
        with pytest.raises(ValueError, match="one report mode"):
            report.build(partial=True, **{key: True})
    assert not report.PUBLIC.exists() and not report.PUBLIC.with_suffix(".tsv").exists()


def test_missing_outstanding_and_failures_never_routed(setup):
    _clear("fresh")
    _edit(
        ledger.LEDGER,
        "DELETE FROM calls WHERE id=1",
        f"""UPDATE calls SET status='pending', units={ledger.MAX_INPUT}, content=NULL,
            checksum=NULL, elapsed_ms=NULL WHERE id=2""",
        f"""UPDATE calls SET status='http-429', units={ledger.MAX_INPUT}, content=NULL,
            checksum=NULL WHERE id=3""",
    )
    total = report.build(partial=True)["total"]
    assert total["scored"] == 6 and total["pending"] == 3 and total["tokens"] == 120
    assert [total[k] for k in report.PENDING] == [1, 1, 1]
    assert total["hold"] == 0 and total["defer"] == 1
    with pytest.raises(ValueError, match="requires every"):
        report.build(write=True)


def test_partial_accepts_missing_older_inventory_only(setup):
    inventory.OLDER_DB.unlink()
    original = report.build(partial=True)
    assert not original["includes_older"] and original["total"]["documents"] == 6
    assert "older" not in original["by_pool"]
    for key in ("write", "verify"):
        with pytest.raises(ValueError, match="historical inventory"):
            report.build(**{key: True})
    assert not report.PUBLIC.exists()


@pytest.mark.parametrize(
    "change",
    [
        "DELETE FROM inputs WHERE id=1",
        "UPDATE inputs SET depth=99",
        "UPDATE inputs SET route='audit'",
        "UPDATE inputs SET tokens=NULL",
        "UPDATE inputs SET response='untrusted'",
        "UPDATE inputs SET noise=0.0",
        "UPDATE inputs SET useful=0.0",
        "UPDATE inputs SET cohort='relabel'",
        "UPDATE inputs SET sample='en-up'",
        "UPDATE inputs SET request='private request' WHERE id=1",
        "UPDATE inputs SET offset=1",
        "UPDATE version SET manifest='stale'",
    ],
)
def test_inventory_drift_is_rejected_even_for_partial(setup, change):
    _edit(inventory.DB, change)
    with pytest.raises(ValueError):
        report.build(partial=True)


@pytest.mark.parametrize(
    "change",
    [
        "DELETE FROM calls WHERE id=1",
        "UPDATE calls SET checksum='private response' WHERE id=1",
        "UPDATE calls SET content=X'01' WHERE id=1",
        "UPDATE calls SET units=21 WHERE id=1",
        "UPDATE calls SET status='bogus' WHERE id=1",
        "UPDATE calls SET status='pending' WHERE id=1",
        "UPDATE account SET version='other'",
        "UPDATE calls SET status='unsettled' WHERE status='http-429'",
    ],
)
def test_receipt_drift_is_rejected_even_for_partial(setup, change):
    _edit(ledger.LEDGER, change)
    with pytest.raises(ValueError):
        report.build(partial=True)


def test_changed_queue_or_stale_public_files_never_overwritten(setup):
    with pytest.raises(ValueError, match="Missing or stale"):
        report.build(verify=True)
    report.PUBLIC.write_bytes(b"stale")
    with pytest.raises(ValueError, match="Missing or stale"):
        report.build(write=True)
    assert report.PUBLIC.read_bytes() == b"stale" and not report.PUBLIC.with_suffix(".tsv").exists()
    inventory.data_path("older").write_bytes(b"altered")
    with pytest.raises(ValueError, match="changed queue"):
        report.build(partial=True)


def test_cli_suppresses_private_diagnostics(setup, capsys):
    inventory.MANIFEST.write_text('{"private-key":1,"private-key":2}')
    with pytest.raises(SystemExit):
        report.main(["--partial"])
    out = capsys.readouterr()
    assert not out.out and "private-key" not in out.err and "Could not verify" in out.err


def test_receipt_change_with_identical_totals_invalidates_report(setup):
    first = report.build(write=True)
    raw = _reply("prioritize") + b" "
    with closing(sqlite3.connect(ledger.LEDGER)) as db, db:
        db.execute("UPDATE calls SET content=?, checksum=? WHERE id=1", (raw, digest(raw)))
    with closing(sqlite3.connect(inventory.DB)) as db, db:
        db.execute("UPDATE inputs SET response=? WHERE id=1", (digest(raw),))
    second = report.build()
    assert first["total"] == second["total"] and first["tsv_sha256"] == second["tsv_sha256"]
    assert first["inputs"]["screen_receipts_sha256"] != second["inputs"]["screen_receipts_sha256"]
    with pytest.raises(ValueError, match="Missing or stale"):
        report.build(verify=True)


@pytest.mark.parametrize("field", ["span", "source"])
def test_overlapping_older_document_cannot_raise_depth(setup, field):
    duplicate = setup["fresh"][0][field]["sha256"]
    setup["older"][0]["source"]["sha256"] = duplicate
    plan = json.loads(inventory.OLDER_MANIFEST.read_bytes())
    info = plan["queues"]["older"]
    info["queue"] = _save(inventory.data_path("older"), *setup["older"])
    _save(older_queue.PUBLIC, info)
    version = _save(inventory.OLDER_MANIFEST, plan)
    with closing(sqlite3.connect(inventory.OLDER_DB)) as db, db:
        db.execute("UPDATE version SET manifest=?", (version,))
        db.execute(
            "UPDATE inputs SET document=?, checksum=? WHERE id=1",
            (duplicate, digest(canonical(setup["older"][0]) + b"\n")),
        )
    with pytest.raises(ValueError, match="Repeated document"):
        report.build(write=True)
    assert not report.PUBLIC.exists()


def test_rejects_prefix_even_if_sealed_as_older_inventory(setup):
    plan = json.loads(inventory.OLDER_MANIFEST.read_bytes())
    info = plan["queues"]["older"]
    info["through"] = info["streams"] = older_queue.TOTAL - 1
    _save(older_queue.PUBLIC, info)
    version = _save(inventory.OLDER_MANIFEST, plan)
    with closing(sqlite3.connect(inventory.OLDER_DB)) as db, db:
        db.execute("UPDATE version SET manifest=?", (version,))
    with pytest.raises(ValueError, match="historical inventory"):
        report.build(write=True)


def test_empty_ledger_is_pending_unless_inventory_claims_a_result(setup):
    _edit(ledger.LEDGER, "DELETE FROM calls", "UPDATE account SET used=0")
    with pytest.raises(ValueError, match="disagrees with receipt"):
        report.build(partial=True)
    for path in (inventory.DB, inventory.OLDER_DB):
        _edit(
            path,
            "UPDATE inputs SET route=NULL, tokens=NULL, useful=NULL, noise=NULL, response=NULL",
        )
    total = report.build(partial=True)["total"]
    assert total["documents"] == total["pending"] == total["missing"] == 9
    assert total["scored"] == total["tokens"] == sum(total[k] for k in report.ROUTES) == 0


def test_no_database_read_locks_while_parsing_receipts(setup, monkeypatch):
    # The disposable databases use rollback journals. An active reader would prevent
    # a second connection from taking an exclusive lock, even without changing data.
    original = report._decision
    checked = set()

    def inspect(attempts):
        path = inventory.OLDER_DB if attempts[0]["pool"] == "older" else inventory.DB
        if path not in checked:
            for target in (path, ledger.LEDGER):
                with closing(sqlite3.connect(target, timeout=0)) as db:
                    db.execute("BEGIN EXCLUSIVE")
                    db.rollback()
            checked.add(path)
        return original(attempts)

    monkeypatch.setattr(report, "_decision", inspect)
    report.build(partial=True)
    assert checked == {inventory.DB, inventory.OLDER_DB}


def test_linked_private_ledger_and_public_destination_are_rejected(setup, monkeypatch):
    linked = ledger.LEDGER.with_suffix(".link")
    linked.symlink_to(ledger.LEDGER)
    with monkeypatch.context() as patch:
        patch.setattr(ledger, "LEDGER", linked)
        with pytest.raises(ValueError, match="private ledger"):
            report.build(partial=True)
    report.PUBLIC.symlink_to(inventory.MANIFEST)
    with pytest.raises(ValueError, match="Unsafe output"):
        report.build(write=True)
    assert not report.PUBLIC.with_suffix(".tsv").exists()
