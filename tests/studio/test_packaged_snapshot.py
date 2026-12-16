"""The wheel carries the complete projection, never the private extraction cache."""

import asyncio
import gzip
import json
from collections import Counter
from dataclasses import replace
from hashlib import sha256
from uuid import uuid4

import pytest
from mcp import Client
from psycopg import sql

from funatlas.config import Settings
from funatlas.db import database
from funatlas.studio import cli, interactions, release, snapshot
from funatlas.studio.design_mcp import server
from funatlas.studio.fieldwork import expanded_pack
from funatlas.studio.updates import initial


@pytest.fixture(scope="module")
def field():
    return expanded_pack()


@pytest.fixture(scope="module")
def restored(field):
    return snapshot.load(base=field)


def test_packaged_additions_are_offline_typed_and_disjoint(field, restored):
    pack, doc = restored.pack, restored.manifest
    assert doc.base == field.revision and doc.revision == pack.revision
    assert pack.plan.cutoff == field.plan.cutoff and not initial(pack).high_water
    assert len(pack.apps) == doc.searchable == len(field.apps) + doc.additions
    assert set(restored.grades) == pack.notes.keys() - field.notes.keys()
    assert set(field.notes).issubset(pack.notes)
    assert all(field.notes[k] == pack.notes[k] for k in field.notes)
    assert Counter(restored.grades.values()) == doc.grades
    assert set(doc.grades) == {"paired", "cohort", "earlier"}
    assert set(doc.new_games) == pack.games.keys() - field.games.keys()
    assert len(pack.changes) > len(field.changes)
    assert len(pack.screening) > len(field.screening)
    assert pack.timeline == field.timeline and pack.views == field.views
    assert pack.catalog == field.catalog
    for key, grade in restored.grades.items():
        note = pack.notes[key]
        channel = pack.sources[note.source].channel
        if channel == "announcement":
            assert grade == "paired" and key in pack.changes and key not in pack.screening
        else:
            assert channel == "review" and key not in pack.changes
            assert key in pack.screening and note.experience.review == "model-checked"


def test_cohort_is_not_an_individual_endorsement(restored):
    from research.data_recovery import edition
    from research.data_recovery.snapshot import review_grades

    doc = restored.manifest
    meta, order = edition.read(doc.reviews)
    grades = review_grades(order)
    assert Counter(grades.values()) == {"paired": meta["direct"], "cohort": meta["unsampled"]}
    assert all(restored.grades[k] == v for k, v in grades.items())


def test_version_is_explicit_and_isolated(monkeypatch, restored):
    monkeypatch.setenv("FUNATLAS_EDITION", "v05")
    assert release.configured_version() == "v05"
    original = Settings(schema="my_trial")
    assert release.isolated(original) == replace(original, schema="my_trial_v05")
    assert original.schema == "my_trial"
    monkeypatch.setattr(snapshot, "load", lambda: restored)
    monkeypatch.delenv("FUNATLAS_UPDATE", raising=False)
    assert release.snapshot_pack() is restored.pack
    monkeypatch.setenv("FUNATLAS_UPDATE", "not-an-approved-update")
    with pytest.raises(ValueError, match="approved update"):
        release.snapshot_pack()


def test_cli_cannot_silently_use_another_edition(monkeypatch, restored, capsys):
    monkeypatch.setattr(cli, "snapshot_pack", lambda: restored.pack)
    monkeypatch.setenv("FUNATLAS_EDITION", "v03")
    monkeypatch.setattr("sys.argv", ["funatlas", "--v05", "stats", "--by-genre"])
    cli.main()
    result = json.loads(capsys.readouterr().out)
    assert result["dataset"] == result["snapshot"]["revision"] == restored.pack.revision
    assert result["searchable"] == len(restored.pack.apps)
    assert sum(g["reviews"] for g in result["by_genre"].values()) == result["steam_reviews"]
    assert 0 < result["titles_with_steam_reviews"] < result["catalog"]


def write_payload(folder, entries, *, revision=None):
    payload = b"".join(entries)
    m = snapshot.manifest()
    values = dict(sha256=sha256(payload).hexdigest(), nbytes=len(payload), additions=len(entries))
    if revision:
        values["base"] = revision
    record = m.model_copy(update=values)
    (folder / "manifest.json").write_bytes(snapshot.encode(record))
    (folder / "observations.jsonl.gz").write_bytes(gzip.compress(payload, mtime=0))


@pytest.fixture(scope="module")
def entry():
    with gzip.open(snapshot.BUNDLE / "observations.jsonl.gz", "rb") as stream:
        return stream.readline()


def test_reordering_or_tampering_does_not_pass_digest(tmp_path, entry):
    write_payload(tmp_path, [entry])
    path = tmp_path / "observations.jsonl.gz"
    path.write_bytes(gzip.compress(entry[:-1] + b" "))
    with pytest.raises(ValueError, match="digest"):
        snapshot.load(tmp_path)
    path.write_bytes(gzip.compress(entry)[:-1])
    with pytest.raises(ValueError, match="Unreadable"):
        snapshot.load(tmp_path)
    path.write_bytes(gzip.compress(entry + b"ignored"))
    with pytest.raises(ValueError, match="size"):
        snapshot.load(tmp_path)


def test_wrong_parent_and_repeated_sources_are_rejected_even_if_rehashed(field, tmp_path, entry):
    write_payload(tmp_path, [entry], revision="a" * 64)
    with pytest.raises(ValueError, match="original field"):
        snapshot.load(tmp_path, base=field)
    write_payload(tmp_path, [entry, entry])
    with pytest.raises(ValueError, match="repeated"):
        snapshot.load(tmp_path, base=field)
    write_payload(tmp_path, [entry])
    with pytest.raises(ValueError, match="count"):
        snapshot.load(tmp_path, base=field)


@pytest.mark.parametrize("property_name", ["screening", "raw_review", "grade"])
def test_invalid_metadata_is_rejected_without_echoing_payload(
    field, tmp_path, entry, property_name
):
    record = json.loads(entry)
    record[property_name] = "untrusted test input"
    write_payload(tmp_path, [json.dumps(record).encode() + b"\n"])
    with pytest.raises(ValueError, match=r"^Invalid snapshot observation$"):
        snapshot.load(tmp_path, base=field)


def test_manifest_links_and_unexpected_json_are_rejected(tmp_path, entry):
    path = tmp_path / "manifest.json"
    path.symlink_to(snapshot.BUNDLE / path.name)
    with pytest.raises(ValueError, match="manifest"):
        snapshot.manifest(tmp_path)
    path.unlink()
    write_payload(tmp_path, [entry])
    path.write_bytes(path.read_bytes() + b"\n")
    with pytest.raises(ValueError, match="Noncanonical"):
        snapshot.manifest(tmp_path)


def test_pin_survives_a_consistent_rewrite_of_data_and_manifest(tmp_path, entry, monkeypatch):
    write_payload(tmp_path, [entry])
    monkeypatch.setattr(snapshot, "BUNDLE", tmp_path)
    with pytest.raises(ValueError, match="match this release"):
        snapshot.load(tmp_path)


def test_missing_and_noncanonical_records_are_rejected(field, tmp_path, entry):
    with pytest.raises(ValueError, match="manifest"):
        snapshot.load(tmp_path)
    altered = b'{"grade":"earlier",' + entry[1:]
    write_payload(tmp_path, [altered])
    with pytest.raises(ValueError, match="Noncanonical snapshot record"):
        snapshot.load(tmp_path, base=field)
    (tmp_path / "observations.jsonl.gz").unlink()
    with pytest.raises(ValueError, match="payload"):
        snapshot.load(tmp_path)


def test_public_artifacts_fully_reproduce_the_projected_wheel_data():
    from research.data_recovery.snapshot import prepare

    doc = snapshot.manifest()
    result = prepare(doc.reviews, doc.news, snapshot.BUNDLE)
    assert doc.sha256 == result["sha256"]


def test_private_feedback_does_not_erase_the_audit_status(restored, field):
    selected = {}
    for key, grade in restored.grades.items():
        kind = "announcement" if key in restored.pack.changes else grade
        selected.setdefault(kind, key)
    assert selected.keys() == {"cohort", "paired", "earlier", "announcement"}
    lib = release.SnapshotLibrary(restored.pack, "a" * 64, None, None, grades=restored.grades)
    lib = replace(lib, evidence_preview=True)
    keys = [*selected.values(), next(iter(field.notes))]

    async def check():
        async with Client(server(lib, None)) as client:
            result = await client.call_tool(
                "inspect_evidence", {"edition": lib.edition, "keys": keys}
            )
            assert not result.is_error
            data = result.structured_content
            assert data["snapshot_checks"] == {k: restored.grades[k] for k in selected.values()}
            assert "outside the sample" in data["guidance"]
            assert len(data["records"]) == len(keys)

    asyncio.run(check())


def test_inspection_exposes_only_the_requested_source_local_highlights(restored):
    hints = interactions.load(restored.pack)
    assert hints and set(hints) <= restored.grades.keys()
    k = next(k for k, pair in hints.items() if pair.type == "feeling")
    other = next(iter(restored.pack.changes))
    lib = release.SnapshotLibrary(
        restored.pack, "a" * 64, None, None, grades=restored.grades, highlights=hints
    )
    assert not release.inspect(lib, lib.edition, [other]).highlights
    hint = hints[k]
    assert hint.cue in hint.statement and hint.result in hint.statement
    assert hint.statement == restored.pack.notes[k].statement
    assert hint.limit == restored.pack.notes[k].limit
    changed = replace(lib, highlights={k: hint.model_copy(update={"statement": "Changed"})})
    with pytest.raises(ValueError, match="source note"):
        release.inspect(changed, lib.edition, [k])

    async def check():
        async with Client(server(lib, None)) as client:
            result = await client.call_tool(
                "inspect_evidence", {"edition": lib.edition, "keys": [k, other]}
            )
            assert not result.is_error
            data = result.structured_content
            assert data["highlights"] == {k: hint.model_dump(mode="json")}
            assert len(data["records"]) == 2
            assert "one source" in data["guidance"]

    asyncio.run(check())


@pytest.mark.db
def test_lexical_install_pins_only_the_snapshot_schema(restored, monkeypatch):
    settings = Settings(schema="fa_release_" + uuid4().hex)
    target = release.isolated(settings)
    monkeypatch.setattr(snapshot, "load", lambda: restored)
    monkeypatch.delenv("FUNATLAS_UPDATE", raising=False)
    with database(settings) as pool:
        try:
            assert not cli.install(settings, lexical=True, snapshot=True)["existing"]
            assert cli.install(settings, lexical=True, snapshot=True)["existing"]
            with release.open_snapshot(settings) as lib, lib.read() as conn:
                assert lib.pack.revision == restored.manifest.revision
                assert lib.highlights == interactions.load(restored.pack)
                assert conn.execute("SELECT current_schema() AS s").fetchone()["s"] == target.schema
                assert (
                    conn.execute("SHOW transaction_read_only").fetchone()["transaction_read_only"]
                    == "on"
                )
                rows = conn.execute(
                    "SELECT key, kind FROM atlas_unit WHERE edition=%s", (lib.edition,)
                ).fetchall()
                evidence = {r["key"] for r in rows if r["kind"] != "study"}
                plans = {r["key"] for r in rows if r["kind"] == "study"}
                assert evidence == lib.pack.apps.keys()
                assert len(evidence) == restored.manifest.searchable
                assert plans == lib.pack.studies.keys()
                assert not plans.intersection(evidence)
                assert (
                    conn.execute(
                        "SELECT to_regnamespace(%s) AS old", (settings.schema,)
                    ).fetchone()["old"]
                    is None
                )
        finally:
            with pool.connection() as conn:
                conn.execute(
                    sql.SQL("DROP SCHEMA IF EXISTS {} CASCADE").format(
                        sql.Identifier(target.schema)
                    )
                )
