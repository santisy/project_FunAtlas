"""Keep additional review positions outside the frozen evaluation inventory."""

import json
import sqlite3
from contextlib import closing

import pytest

from research.data_recovery import decision_pass, older_queue
from research.data_recovery import inventory as module
from research.data_recovery.receipts import canonical, digest


def record(number, text, store):
    span = digest(text.encode())
    source = digest((text + " Extra material.").encode())
    return dict(
        passage=text,
        key=f"row{number}-{span[:10]}",
        sample="en-up",
        app=number,
        genre="arcade",
        rank=1,
        starting=number - 1,
        source=dict(key=f"row{number}", sha256=source, language="english"),
        span=dict(sha256=span),
        store=store,
    )


def freeze(path, data):
    path.write_bytes(canonical(data) + b"\n")
    path.chmod(0o600)


@pytest.fixture
def setup(tmp_path, monkeypatch):
    root = tmp_path / "private"
    root.mkdir(mode=0o700)
    primary = root / "first.sqlite"
    for name, value in dict(
        PRIVATE=root,
        DB=primary,
        OLDER_DB=root / "later.sqlite",
        MANIFEST=tmp_path / "manifest.json",
        OLDER_MANIFEST=tmp_path / "later-manifest.json",
        PUBLIC=tmp_path,
    ).items():
        monkeypatch.setattr(module, name, value)
    monkeypatch.setattr(older_queue, "PRIVATE", root)
    monkeypatch.setattr(older_queue, "PUBLIC", tmp_path / "older-queue.json")
    monkeypatch.setattr(module, "register", lambda: None)
    route = tmp_path / "thresholds.json"
    freeze(route, dict(version=1))
    freeze(module.MANIFEST, dict(cohorts={"candidate": 1}, routing=module.file_hash(route)))
    source = root / "fresh.jsonl"
    freeze(source, record(7, "A warning light appears just before the timer reaches zero.", 1))
    with closing(sqlite3.connect(primary)) as db, db:
        db.executescript(module.SCHEMA)
        db.executemany(module.INSERT, module.input_rows("fresh", source, {}, set()))
        db.execute("INSERT INTO version VALUES (?)", (module.file_hash(module.MANIFEST),))
    primary.chmod(0o600)
    candidate = older_queue.queue_path()
    freeze(candidate, record(1, "When the flag turns red the boat can no longer dock.", 2))
    table = older_queue.PUBLIC.with_suffix(".tsv")
    table.write_bytes(b"table")
    info = dict(
        format="funatlas-older-queue-1",
        parent=module.PARENT,
        inventory_sha256=module.file_hash(module.MANIFEST),
        through=older_queue.TOTAL,
        frame_sha256=older_queue.pagination.FRAME_SHA256,
        queue=module.file_hash(candidate),
        bytes=candidate.stat().st_size,
        eligible=1,
        tsv_sha256=module.file_hash(table),
        games=1,
        zero_start=1,
    )
    freeze(candidate.with_suffix(".json"), info)
    freeze(older_queue.PUBLIC, info)
    return candidate


def test_later_reviews_use_fresh_seal_and_byte_boundaries(setup):
    old = module.file_hash(module.DB)
    module.build(older=True)
    assert old == module.file_hash(module.DB)
    with module.inventory(older=True) as new:
        info = new.execute("SELECT * FROM inputs").fetchone()
        assert info["pool"] == "older" and info["cohort"] == "candidate" and info["route"] is None
        assert module.resolve(info) == json.loads(setup.read_bytes())
        assert decision_pass.historical_queue(None) == "older"
        assert decision_pass.historical_queue(older_queue.TOTAL) == "older"
    with pytest.raises(ValueError, match="new edition"):
        module.build(older=True)
    setup.write_bytes(setup.read_bytes().replace(b"boat", b"ship"))
    with pytest.raises(ValueError, match="locator"):
        module.resolve(info)
    with pytest.raises(ValueError, match="historical screen"):
        decision_pass.historical_queue(None)


@pytest.mark.parametrize(
    "prior,later",
    [
        ("span", "document"),
        ("document", "span"),
        ("span", "span"),
        ("document", "document"),
        ("item", "item"),
        ("request", "request"),
    ],
)
def test_cross_inventory_bindings_fail_closed(setup, prior, later):
    with closing(sqlite3.connect(":memory:")) as db:
        db.executescript(module.SCHEMA)
        db.executemany(module.INSERT, module.input_rows("older", setup, {}, set()))
        db.execute("ATTACH DATABASE ? AS original", (str(module.DB),))
        module.check_collisions(db)
        db.execute(f"UPDATE inputs SET {later}=(SELECT {prior} FROM original.inputs)")
        with pytest.raises(ValueError, match="both inventories"):
            module.check_collisions(db)


@pytest.mark.parametrize("field", ["parent", "inventory_sha256", "queue", "through", "tsv_sha256"])
def test_inconsistent_extension_receipts_are_rejected(setup, field):
    path = setup.with_suffix(".json")
    info = json.loads(path.read_bytes())
    info[field] = "altered"
    freeze(path, info)
    with pytest.raises(ValueError, match="historical extension"):
        module.older_plan()
    freeze(older_queue.PUBLIC, info)
    with pytest.raises(ValueError, match="historical extension"):
        module.older_plan()


def test_unrecognized_file_and_incorrect_inventory_binding(setup):
    with pytest.raises(ValueError):
        module.data_path("../older")
    module.build(older=True)
    freeze(module.OLDER_MANIFEST, {"other": True})
    with pytest.raises(ValueError, match="seal mismatch"), module.inventory(older=True):
        pass
