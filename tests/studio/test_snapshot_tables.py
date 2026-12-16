"""Check the public tables against the installed edition and exercise read-only replay."""

import io
import json
from collections import Counter, defaultdict
from dataclasses import replace
from hashlib import sha256
from stat import S_IMODE

import pytest

from funatlas.studio import discovery, interactions, snapshot
from scripts.studio import snapshot_tables as tables


@pytest.fixture(scope="module")
def installed():
    return snapshot.load()


@pytest.fixture(scope="module")
def files(installed):
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("FUNATLAS_UPDATE", "ignore-operator-updates")
        patch.setattr(snapshot, "load", lambda: installed)
        return tables.build()


def test_catalog_includes_games_without_notes(installed, files):
    pack = installed.pack
    rows = list(map(json.loads, io.BytesIO(files["games.jsonl"])))
    assert [r["app"] for r in rows] == sorted(pack.catalog)
    assert {
        r["app"] for r in rows if not r["note_keys"]
    } == pack.catalog.keys() - pack.anchors.keys()
    for game in rows:
        app = game["app"]
        assert game["game"] == pack.catalog[app].title
        assert game["genre"] == pack.genres[app]
        assert game["note_keys"] == sorted(pack.anchors.get(app, []))
        assert game["lead_keys"] == sorted(pack.candidates.get(app, []))


def test_catalog_rejects_missing_duplicate_and_cross_game_references(installed):
    pack = installed.pack
    app, keys = next(iter(pack.anchors.items()))
    foreign = next(k for k, owner in pack.apps.items() if owner != app and k in pack.notes)
    for altered in (keys[1:], [*keys, keys[0]], [foreign, *keys[1:]]):
        bad = replace(pack, anchors={**pack.anchors, app: altered})
        with pytest.raises(tables.TableError, match="catalog"):
            tables.catalog(bad)


def test_every_record_preserves_its_citation_checks_and_highlight(installed, files):
    pack = installed.pack
    hints = interactions.load(pack)
    version = json.loads(files["version.json"])
    assert version["dataset"] == installed.manifest.revision
    assert version["snapshot_manifest_sha256"] == snapshot.MANIFEST_SHA256
    assert version["interactions_sha256"] == interactions.BUNDLE_SHA256
    assert version["counts"] == {"catalog": len(pack.catalog), "searchable": len(pack.apps)}
    assert version["snapshot_checks"] == Counter(installed.grades.values())
    assert version["highlights"] == Counter(h.type for h in hints.values())

    expected = discovery.describe(pack, pack.revision, sorted(pack.apps)).records
    counts = Counter()
    digests = defaultdict(sha256)
    for raw, item in zip(io.BytesIO(files["evidence.jsonl"]), expected, strict=True):
        row = json.loads(raw)
        hint = hints.get(item.key)
        assert row.pop("highlight", None) == (hint.model_dump(mode="json") if hint else None)
        assert row.pop("snapshot_check", None) == installed.grades.get(item.key)
        assert row == item.model_dump(mode="json")
        counts[item.source] += 1
        digests[item.source].update(raw)
        if item.source == "wiki":
            assert row["wiki"]["license"] == "CC-BY-SA-4.0"
            assert row["wiki"]["credit"] and row["wiki"]["url"] == row["url"]
    assert set(counts) == {"store", "wiki", "discussion", "announcement", "review"}
    assert version["sources"] == {
        source: {"records": n, "sha256": digests[source].hexdigest()}
        for source, n in counts.items()
    }
    assert files["wiki-notice.md"] == (tables.ROOT / "docs/v04/wiki-notice.md").read_bytes()
    payload = {k: v for k, v in files.items() if k != "CHECKSUMS.sha256"}
    assert files["CHECKSUMS.sha256"] == tables.manifest(payload)


def test_rehashed_missing_repeated_or_changed_records_fail(files, tmp_path, monkeypatch):
    monkeypatch.setattr(tables, "PRIVATE", tmp_path)
    monkeypatch.setattr(tables, "build", lambda: files)
    tables.export()
    out = tmp_path / tables.DEFAULT
    assert S_IMODE(out.stat().st_mode) == 0o700
    assert all(S_IMODE(path.stat().st_mode) == 0o600 for path in out.iterdir())
    tables.export(check=True)
    first, _, rest = files["evidence.jsonl"].partition(b"\n")
    wrong = dict(json.loads(first), limit="Changed caveat.")
    for prefix in (b"", (first + b"\n") * 2, json.dumps(wrong).encode() + b"\n"):
        changed = prefix + rest
        (out / "evidence.jsonl").write_bytes(changed)
        payload = {k: v for k, v in files.items() if k != "CHECKSUMS.sha256"}
        payload["evidence.jsonl"] = changed
        (out / "CHECKSUMS.sha256").write_bytes(tables.manifest(payload))
        with pytest.raises(ValueError, match=r"evidence\.jsonl"):
            tables.export(check=True)
        assert (out / "evidence.jsonl").read_bytes() == changed


def test_no_overwrites_or_indirect_output(tmp_path, monkeypatch):
    monkeypatch.setattr(tables, "PRIVATE", tmp_path)
    monkeypatch.setattr(tables, "build", lambda: {"games.jsonl": b"[]\n"})
    existing = tmp_path / "existing"
    existing.mkdir()
    sentinel = existing / "games.jsonl"
    sentinel.write_bytes(b"keep")
    with pytest.raises(FileExistsError):
        tables.export("existing")
    assert sentinel.read_bytes() == b"keep"
    for name in ("", "..", "../elsewhere", str(existing)):
        with pytest.raises(ValueError):
            tables.export(name)
    (tmp_path / "link").symlink_to(existing)
    with pytest.raises(OSError):
        tables.export("link", check=True)
    with pytest.raises(FileNotFoundError):
        tables.export("missing", check=True)
    assert not (tmp_path / "missing").exists()
