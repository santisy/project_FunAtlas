"""The private queue index uses synthetic reviews and no provider, score or receipt."""

import json
import sqlite3
import sys
from contextlib import closing
from types import SimpleNamespace

import pytest

from research.data_recovery import expansion, inventory, older_queue
from research.data_recovery import lead_index as leads
from research.data_recovery.queue import PARENT, file_hash
from research.data_recovery.receipts import canonical, digest
from scripts.studio.field import older_capture as capture
from tests.studio import test_source_validation as samples

archive = samples.archive


def _save(path, *rows):
    path.write_bytes(b"".join(canonical(r) + b"\n" for r in rows))
    path.chmod(0o600)
    return file_hash(path)


def _record(text, chinese=False):
    doc = digest(("Prefix " + text).encode())
    span = digest(text.encode())
    key = f"g18-r{doc[:14]}"
    return dict(
        key=f"{key}-{span[:10]}",
        app=18,
        genre="arcade",
        title="Bell Shift",
        passage=text,
        sample="zh-down" if chinese else "en-down",
        rank=1,
        starting=0,
        source=dict(key=key, sha256=doc, language="schinese" if chinese else "english"),
        span=dict(sha256=span),
    )


def _older(tmp_path, monkeypatch, archive):
    monkeypatch.setattr(capture, "ROOT", capture.folder(tmp_path / "pages"))
    stream = SimpleNamespace(
        ordinal=1,
        app=17,
        language="english",
        genre="puzzle",
        depth=1,
        min_created=samples.TIME,
        page_sha256=file_hash(archive.path),
        recent_path=lambda: archive.path,
    )
    archive.streams.append(stream)
    text = "A flock of gulls arrives when I ring the harbor bell in the morning."
    payload = capture.encode({"response": {"reviews": [samples.raw(text, 3)]}})
    page = capture.normalized(stream, 1, "*", payload, capture.CUTOFF)
    path = capture.page_path(capture.ROOT, stream, 1)
    capture.exclusive(path, capture.encode(page))
    row = samples.candidate(page["records"][0], page["fetched"])
    del row["origin_key"]
    row["score"] = older_queue._score(text, False)
    row["locator"] = dict(ordinal=1, page=1, record=1, page_sha256=file_hash(path))
    return row


def _inventory(rows, controls, older, **plan):
    path = inventory.OLDER_DB if older else inventory.DB
    seal = inventory.OLDER_MANIFEST if older else inventory.MANIFEST
    pools = plan["queues"] = {}
    with closing(sqlite3.connect(path)) as db, db:
        db.executescript(inventory.SCHEMA)
        for pool in ("older",) if older else inventory.SOURCES:
            queue = inventory.data_path(pool)
            info = pools[pool] = dict(
                parent=PARENT, queue=_save(queue, *rows[pool]), eligible=len(rows[pool])
            )
            if older:
                info.update(
                    format="funatlas-older-queue-1",
                    through=older_queue.TOTAL,
                    streams=older_queue.TOTAL,
                    inventory_sha256=older_queue.INVENTORY_SHA256,
                    frame_sha256=leads.pagination.FRAME_SHA256,
                    tsv_sha256=_save(older_queue.PUBLIC.with_suffix(".tsv"), {}),
                )
                _save(older_queue.PUBLIC, info)
            db.executemany(inventory.INSERT, inventory.input_rows(pool, queue, *controls))
        plan["cohorts"] = dict(db.execute("SELECT cohort,count(*) FROM inputs GROUP BY cohort"))
        db.execute("INSERT INTO version VALUES(?)", (_save(seal, plan),))
        db.execute("UPDATE inputs SET route='defer',useful=0 WHERE pool='recover'")
        db.execute("UPDATE inputs SET route='hold' WHERE pool='extension'")
    path.chmod(0o600)


@pytest.fixture
def queues(tmp_path, monkeypatch, archive):
    root = tmp_path / "private"
    root.mkdir(mode=0o700)
    for name, value in dict(
        PRIVATE=root,
        DB=root / "inventory.sqlite",
        OLDER_DB=root / "older.sqlite",
        LOCAL=root,
        MANIFEST=tmp_path / "inventory.json",
        OLDER_MANIFEST=tmp_path / "older.json",
    ).items():
        monkeypatch.setattr(inventory, name, value)
    catalog = tmp_path / "catalog.tsv"
    catalog.write_text("app\tgenre\ttitle\n17\tpuzzle\tFerry Tales\n18\tarcade\tBell Shift\n")
    monkeypatch.setattr(leads.passages, "BY_GAME", catalog)
    monkeypatch.setattr(older_queue, "PUBLIC", tmp_path / "older-queue.json")
    first, recovered = archive.rows
    recovered.update(
        statement="ForbiddenClaim", author="ForbiddenAuthor", claims=["ForbiddenAlias"]
    )
    masked = [
        _record(f"Withheld material {i} stays in this closed reading room.") for i in range(4)
    ]
    rows = dict(
        fresh=[first, *masked],
        recover=[recovered],
        extension=[
            _record("In this game the bells ring once more after the dock closes."),
            _record("河岸的钟声，蓝色的小船在正午回到了安静的港口。", True),
        ],
        older=[_older(tmp_path, monkeypatch, archive)],
    )
    controls = (
        {
            r["source"]["sha256"]: k
            for r, k in zip(masked[:2], ("development", "confirmation"), strict=True)
        },
        {masked[2]["key"]},
    )
    monkeypatch.setattr(inventory, "controls", lambda: controls)
    monkeypatch.setattr(expansion, "HOLDOUTS", ())
    monkeypatch.setattr(expansion, "exclusions", lambda: {masked[3]["source"]["sha256"]})
    _inventory(
        rows,
        controls,
        False,
        study=_save(root / "mapping.jsonl", {}),
        confirmation=_save(root / "confirm.jsonl", {}),
        relabel=_save(root / "relabel-draw.jsonl", {}),
    )
    monkeypatch.setattr(older_queue, "INVENTORY_SHA256", file_hash(inventory.MANIFEST))
    _inventory(rows, ({}, set()), True)
    return rows


def _edit(query):
    with closing(sqlite3.connect(inventory.DB)) as db, db:
        db.execute(query)


def test_all_candidates_live_routes_and_read_only_replay(queues, monkeypatch):
    info = leads.build()
    root = leads._root(False)
    files = [*root.iterdir(), inventory.DB]
    assert root.stat().st_mode & 0o777 == 0o700
    assert all(p.stat().st_mode & 0o777 == 0o600 for p in files)
    assert info["leads"] == 4 and info["games"] == 2
    assert info["pools"] == {"fresh": 1, "recover": 1, "extension": 2}
    assert info["languages"] == {"english": 3, "schinese": 1}
    assert leads.search("withheld ForbiddenClaim ForbiddenAuthor ForbiddenAlias") == []
    for hidden in queues["fresh"][1:]:
        with pytest.raises(ValueError, match="Unknown lead"):
            leads.resolve(hidden["key"])
    hits = leads.search("bell")
    assert [r["route"] for r in leads.search("bell", routes=True)] == [
        {"extension": "hold", "recover": "defer"}[r["pool"]] for r in hits
    ]
    assert {r["pool"] for r in hits} == {"recover", "extension"}
    assert leads.search("ferry", routes=True)[0]["route"] == "pending"
    _edit("UPDATE inputs SET useful=1,route='prioritize',response='private-grade'")
    for file in files:
        file.chmod(0o400)
    before = {p: (file_hash(p), p.stat().st_mtime_ns) for p in files}
    assert leads.audit() == info
    assert leads.search("bell") == hits
    assert [r["route"] for r in leads.search("bell", routes=True)] == ["prioritize"] * 2
    assert {p: (file_hash(p), p.stat().st_mtime_ns) for p in files} == before
    with pytest.raises(FileExistsError):
        leads.build()
    monkeypatch.setattr(inventory, "inventory", lambda **kwargs: pytest.fail("read live inventory"))
    assert leads.search("bell") == hits


def test_literal_terms_bilingual_browse_and_pagination(queues):
    leads.build()
    rows = leads.search("bells")
    assert all(r["kind"] == "lead" and "route" not in r for r in rows)
    assert leads.search('":bell*** (NOT OR -dock)') == leads.search("bell not or dock")
    assert leads.search("bel*") == []
    assert leads.search("game", genre="arcade", app=18) == leads.search("bell", title="sHiFT")
    assert leads.search("bell", title="%") == []
    assert leads.search(title="ＦＥＲＲＹ") == leads.search(app=17) == leads.search(genre="puzzle")
    assert leads.search("bell", pool="fresh") == []
    assert leads.search("bell", sample="en-recent-up") == leads.search("bell", pool="recover")
    assert leads.search("bell", sample="zh-up") == []
    assert leads.search("bell", app=17)[0]["pool"] == "recover"
    assert leads.search("bell", limit=1, offset=1) == rows[1:]
    assert leads.search("bell", limit=0) == []
    assert leads.search("蓝色") == []
    assert leads.search("声蓝", language="schinese") == []
    assert leads.search("蓝", language="schinese") == []
    (hit,) = leads.search('蓝色"*:(', language="schinese")
    assert hit["span"] == queues["extension"][1]["span"]["sha256"]
    assert hit["document"] == queues["extension"][1]["source"]["sha256"]
    assert hit["language"] == "schinese" and hit["sample"] == "zh-down"


@pytest.mark.parametrize(
    "kwargs",
    [
        {"language": "english where 1"},
        {"app": True},
        {"genre": "bad"},
        {"pool": "older"},
        {"sample": "en123"},
        {"routes": "no"},
        {"limit": -1},
        {"offset": -1},
        {"limit": True},
        {"query": "a" * 257},
        {"query": []},
    ],
)
def test_bad_scope_before_file_access(kwargs):
    with pytest.raises(ValueError):
        leads.search(**kwargs)


def test_cli_and_contentless_indexes_do_not_export_passages(queues, monkeypatch, capsys):
    leads.build()
    monkeypatch.setattr(sys, "argv", ["lead_index", "search", "ring", "--routes"])
    leads.main()
    out, err = capsys.readouterr()
    assert not err and len(json.loads(out)) == 2
    assert all("passage" not in row and "checksum" not in row for row in json.loads(out))
    raw = (leads._root(False) / "index.sqlite").read_bytes()
    for secret in (
        samples.FIRST,
        samples.SECOND,
        "ForbiddenClaim",
        "ForbiddenAuthor",
        "ForbiddenAlias",
    ):
        assert secret not in out and secret.encode() not in raw
    with leads._open(False) as (db, _):
        for name in leads.LANGUAGES:
            assert db.execute(f"SELECT count(tokens) FROM {name}").fetchone()[0] == 0
        with pytest.raises(sqlite3.OperationalError):
            db.execute("DELETE FROM leads")


def test_only_selected_source_replays_original_bytes(queues, archive, monkeypatch, capsys):
    leads.build()
    check = leads.source_validation.verify_sources
    seen = []

    def verify(rows):
        assert len(rows) == 1 and not {"statement", "author", "claims"} & rows[0].keys()
        seen.append(rows[0]["key"])
        check(rows)

    monkeypatch.setattr(leads.source_validation, "verify_sources", verify)
    item = queues["recover"][0]["key"]
    result = leads.resolve(item)
    assert seen == [item] and result.passage == samples.SECOND
    assert result.passage not in repr(result) and capsys.readouterr() == ("", "")
    with monkeypatch.context() as patch:
        patch.setattr(expansion, "exclusions", lambda: {queues["recover"][0]["source"]["sha256"]})
        with pytest.raises(ValueError, match="exclusions"):
            leads.resolve(item)
        assert seen == [item]
    archive.path.write_bytes(archive.path.read_bytes().replace(b"bell", b"ball"))
    with pytest.raises(ValueError):
        leads.resolve(item)
    _edit("UPDATE inputs SET offset=offset+1 WHERE pool='recover'")
    with pytest.raises(ValueError, match="locator"):
        leads.resolve(item)
    with pytest.raises(ValueError, match="position"):
        leads.audit()


def test_older_is_independent_and_rejects_a_prefix(queues, monkeypatch):
    monkeypatch.setattr(expansion, "exclusions", lambda: pytest.fail("used original masks"))
    assert leads.build(older=True) == leads.audit(older=True)
    (result,) = leads.search("gulls", older=True)
    assert result["pool"] == "older" and result["item"] == queues["older"][0]["key"]
    selected = leads.resolve(result["item"], older=True)
    assert selected.passage == queues["older"][0]["passage"]
    assert not leads._root(False).exists()
    info = json.loads(older_queue.PUBLIC.read_bytes())
    _save(older_queue.PUBLIC, dict(info, through=1))
    with pytest.raises(ValueError, match="historical inventory"):
        leads.audit(older=True)


@pytest.mark.parametrize("target", ["index.sqlite", "manifest.json", "root", "queue", "mask"])
def test_links_and_loose_permissions_fail_closed(queues, target):
    leads.build()
    root = leads._root(False)
    path = {
        "root": root,
        "queue": inventory.data_path("fresh"),
        "mask": inventory.PRIVATE / "confirm.jsonl",
    }.get(target, root / target)
    path.chmod(0o755 if path.is_dir() else 0o640)
    with pytest.raises(ValueError):
        leads.audit()
    path.chmod(0o700 if path.is_dir() else 0o600)
    moved = path.with_suffix(".moved")
    path.rename(moved)
    path.symlink_to(moved)
    with pytest.raises(ValueError):
        leads.audit()


def test_replay_catches_tamper_even_with_replaced_private_hash(queues):
    info = leads.build()
    root = leads._root(False)
    path = root / "index.sqlite"
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("INSERT INTO english(rowid,tokens) VALUES(12345,'forged')")
    with pytest.raises(ValueError, match="seal"):
        leads.search()
    _save(root / "manifest.json", dict(info, bytes=path.stat().st_size, sha256=file_hash(path)))
    with pytest.raises(ValueError, match="replay"):
        leads.audit()


def test_changed_inventory_mask_or_queue_cannot_create_index(queues):
    _edit("UPDATE inputs SET cohort='candidate' WHERE cohort='relabel'")
    with pytest.raises(ValueError, match="position"):
        leads.build()
    _save(inventory.data_path("fresh"), {"edited": True})
    with pytest.raises(ValueError, match="Queue changed"):
        leads.build()
    assert not leads._root(False).exists()
