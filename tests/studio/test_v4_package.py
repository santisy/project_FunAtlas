"""Private material stays outside the deterministic public archives."""

import csv
import io
from zipfile import ZipFile

import pytest
from pydantic import Field

from funatlas.studio.sources import Record
from scripts.studio.package import BLOCK, archive, tabulate


class Sparse(Record):
    label: str
    annotation: str | None = Field(default=None, exclude_if=lambda v: v is None)


def test_data_guide_links_point_at_bundled_files():
    from scripts.studio.v4_release import archive_guide

    sample = "[Rules](../../src/funatlas/data/field/rules.jsonl) [Credit](wiki-notice.md)"
    files = {"wiki/rules.jsonl": b"", "wiki/NOTICE.md": b""}
    assert archive_guide(sample, files) == b"[Rules](wiki/rules.jsonl) [Credit](wiki/NOTICE.md)"
    with pytest.raises(ValueError, match="Missing data link"):
        archive_guide(sample, {})


def test_protocol_context_resolves_links_without_rewriting_sealed_files(monkeypatch):
    from scripts.studio.field import reading

    plan = "docs/v04/depth-search-plan.md"
    text = b"[Evidence](../../eval/v04/field/batch.tsv) [Web](https://example.com)"
    monkeypatch.setattr(reading, "CONTEXT", (plan,))
    monkeypatch.setattr(reading, "read", lambda _: text)
    entries = {"audit/batch.tsv": b"reviewed", "audit/extra.tsv": b"unused"}
    reading.add_context(entries)
    assert entries["context/" + plan] == text
    assert entries["context/eval/v04/field/batch.tsv"] == b"reviewed"
    assert not any("context/" in k and k.endswith("extra.tsv") for k in entries)


def test_data_links_cannot_authorize_collecting_unlisted_files(monkeypatch):
    from scripts.studio.field import reading

    seen = []

    def load(path):
        seen.append(path.name)
        return b"[Local](../../private/notes.tsv)"

    monkeypatch.setattr(reading, "CONTEXT", ("docs/v04/plan.md",))
    monkeypatch.setattr(reading, "read", load)
    with pytest.raises(ValueError, match="Missing data context"):
        reading.add_context({})
    assert seen == ["plan.md"]


def test_archive_guards_preserve_scoped_evidence_keys(tmp_path):
    key = "obelisk-r" + "c" * 14 + "-" + "e" * 10
    assert not BLOCK.search(key)
    pem_header = " ".join(["-----BEGIN", "PRIVATE", "KEY-----"])
    for value in ["sk-" + "x" * 32, "Bearer " + "sk-" + "A" * 54, pem_header]:
        assert BLOCK.search(value)
    for i, path in enumerate([".env", "../notes", "raw/.cache/meta", "logs/unknown.png"]):
        with pytest.raises(ValueError):
            archive(tmp_path, str(i), {path: b"content"})


def test_sparse_csv_and_byte_stable_archive(tmp_path):
    entries = {}
    tabulate(entries, "sparse", [Sparse(label=" =WEBSERVICE()"), Sparse(label="ok")], Sparse)
    rows = list(csv.reader(io.StringIO(entries["sparse.csv"].decode())))
    assert rows == [["label", "annotation"], ["' =WEBSERVICE()", ""], ["ok", ""]]
    x = archive(tmp_path, "example", entries)
    other = tmp_path / "repeat"
    other.mkdir()
    y = archive(other, "example", dict(reversed(list(entries.items()))))
    assert x.read_bytes() == y.read_bytes()
    with ZipFile(x) as f:
        assert any(k.endswith("/CHECKSUMS.sha256") for k in f.namelist())


def test_portable_data_export_is_independent_of_the_game_demo(monkeypatch, tmp_path):
    from scripts.studio import v4_release

    calls = []
    for fn in ("verify", "verify_admission", "verify_refinement"):
        monkeypatch.setattr(v4_release, fn, lambda name=fn: calls.append(name))
    monkeypatch.setattr(v4_release, "audit", lambda: {"revision": "demo"})
    monkeypatch.setattr(v4_release, "dataset", lambda: {"version.json": b"{}"})
    monkeypatch.setattr(v4_release, "trial_artifacts", lambda *_: pytest.fail("No game required"))
    out = tmp_path / "export"
    v4_release.release(out, data_only=True)
    assert calls == ["verify", "verify_admission", "verify_refinement"]
    assert sorted(f.suffix for f in out.iterdir()) == [".txt", ".zip"]
    with pytest.raises(FileExistsError):
        v4_release.release(out, data_only=True)
