"""Check identity, coverage, source pairing, omissions and portable offline data."""

import json
from collections import Counter
from dataclasses import replace
from hashlib import sha256

import pytest

from research.companion import audit, review
from research.companion.meter import HERE
from scripts.companion import export, reviewed
from scripts.studio.snapshot_tables import TableError


def test_repeat_sample_and_local_reading(book, knowledge):
    assert audit.audit(book, audit.sample(book)) == json.loads((HERE / "audit.json").read_bytes())
    assert reviewed.REVIEW.read_bytes() == review.decisions(book)
    visible = reviewed.restored(book)
    assert len(visible) == 405
    assert visible.isdisjoint(book.allowed)
    assert visible | book.allowed == knowledge.index.keys()
    assert all(knowledge.index[k].admission == "local_review" for k in visible)
    assert not set(book.pack.proposals).intersection(knowledge.index)
    with pytest.raises(ValueError, match="citation"):
        knowledge.inspect("obelisk-patch05-b")


def test_fail_closed_on_changed_decisions(tmp_path, book, monkeypatch):
    copy = tmp_path / "review.tsv"
    copy.write_bytes(reviewed.REVIEW.read_bytes().replace(b"hold", b"show", 1))
    monkeypatch.setattr(reviewed, "REVIEW", copy)
    with pytest.raises(ValueError, match="Unexpected"):
        reviewed.restored(book)


def test_cohorts_and_structure(knowledge):
    report = export.census(knowledge)
    assert report == json.loads((HERE / "census.json").read_bytes())
    assert report["records"] == report["references"] + report["store_leads"] + report["withheld"]
    assert set().union(*knowledge.by_app.values()) == knowledge.index.keys()
    assert sum(c["games"] for c in report["cohorts"].values()) == report["titles"]
    assert sum(c["references"] for c in report["cohorts"].values()) == report["references"]
    assert sum(report["experience_fields"].values()) == report["roles"]["player"]
    for key, item in knowledge.index.items():
        assert item.tradeoffs
        assert all(q in knowledge.questions for q in item.tradeoffs)
        assert key in knowledge.by_app[knowledge.pack.apps[key]]


def test_each_pair_is_two_documents_and_can_be_withdrawn(knowledge):
    p = knowledge.pack
    available = set(knowledge.index)
    for link in knowledge.links:
        a, b = link.first, link.second
        assert a != b and link.other(a) == b and link.other(b) == a
        assert p.apps[a] == p.apps[b]
        assert p.notes[a].digest != p.notes[b].digest
        assert knowledge.related([a, b], available).count(link) == 1
        assert link not in knowledge.related([a, b], available - {a})
        assert link not in knowledge.related([b], available - {b})
        with pytest.raises(ValueError):
            link.other("absent")
        record = knowledge.inspect(a, knowledge.index[a].receipt)
        assert record["evidence"]["digest"] == p.notes[a].digest
        assert record["evidence"]["statement"] == p.notes[a].statement
        assert record["evidence"]["url"].startswith("https://")
        with pytest.raises(ValueError, match="different edition"):
            knowledge.inspect(b, knowledge.index[a].receipt)


def test_exports_are_referentially_complete_and_public_only(knowledge):
    blobs = export.files(knowledge)
    checksums = blobs.pop("CHECKSUMS.sha256").decode().splitlines()
    assert len(checksums) == len(blobs)
    for line in checksums:
        digest, name = line.split()
        assert sha256(blobs[name]).hexdigest() == digest

    def rows(stem):
        return (json.loads(line) for line in blobs[stem + ".jsonl"].splitlines())

    all_keys = Counter(k for game in rows("games") for k in game["note_keys"] + game["lead_keys"])
    assert set(all_keys.values()) == {1}
    assert all_keys == Counter(row["key"] for row in rows("evidence"))
    assert set(all_keys) == set(knowledge.pack.apps)
    assert [r["key"] for r in rows("references")] == list(knowledge.index)
    assert [r["key"] for r in rows("questions")] == list(knowledge.questions)
    assert [r["receipt"] for r in rows("links")] == [v.receipt for v in knowledge.links]
    assert json.loads(blobs["version.json"])["companion"] == export.census(knowledge)
    with pytest.raises(ValueError, match="checked base"):
        export.files(replace(knowledge, pack=replace(knowledge.pack)))


def test_export_does_not_overwrite_unrelated_files(tmp_path):
    data = {"file": b"first"}
    path = tmp_path / "tables"
    export.publish(path, data)
    export.publish(path, data, check=True)
    with pytest.raises(TableError):
        export.publish(path, {"file": b"replacement"})
    assert (path / "file").read_bytes() == b"first"
    (path / "extra").write_bytes(b"other")
    with pytest.raises(TableError):
        export.publish(path, data)
    link = tmp_path / "fake"
    link.symlink_to(path)
    with pytest.raises(ValueError):
        export.publish(link / "nested", data)
    with pytest.raises(ValueError):
        export.publish(tmp_path / "outside", {"../bad": b""})
    assert not (tmp_path / "bad").exists()


def test_a_summary_cannot_authorize_a_supplemental_source(book, monkeypatch):
    monkeypatch.setattr(book, "pack", None)
    with pytest.raises(ValueError, match="full snapshot"):
        reviewed.restored(book)
