"""Verify the optional profile never trusts a changed file, shared answers or a review label."""

from __future__ import annotations

import json
import os
import sys
from contextlib import closing
from copy import deepcopy
from hashlib import sha256

import pytest

from ..common import HERE, read
from . import prepared, startup_receipt
from .__main__ import main
from .acceptance import BRIEF
from .library import Inspect, Released, Search
from .session import Challenge, Session, SetBrief


@pytest.fixture(scope="module")
def body():
    with closing(Released()) as book:
        payload = prepared.serialize(book)
    assert len(payload) == prepared.SIZE
    assert sha256(payload).hexdigest() == prepared.PIN
    return payload


@pytest.fixture
def place(monkeypatch, tmp_path):
    path = tmp_path / "index" / "projection.json"
    monkeypatch.setattr(prepared, "FILE", path)
    return path


def test_exclusive_publication_and_read_only_sessions(place, body):
    prepared.install(body)
    inode = place.stat().st_ino
    prepared.install(body)
    assert place.stat().st_ino == inode
    assert not place.stat().st_mode & 0o077
    with closing(Released(prepared=True)) as library:
        assert library.pack is None and library.view is None
        one = Session(library)
        two = Session(library)
        query = Search(question="Do customers need an order terminal?", role="developer")
        before = one.search(query)
        assert before.candidates
        known = before.candidates[0].source
        one.open(Inspect(key=known.key, receipt=known.receipt))
        revision = one.set_brief(SetBrief(brief=BRIEF)).revision
        one.challenge(
            Challenge(revision=revision, source=known, objection="Different terminal layout.")
        )
        assert known not in [r.source for r in one.search(query).candidates]
        assert two.search(query) == before
        with pytest.raises(ValueError, match="withdrawn"):
            one.open(Inspect(key=known.key))
        with pytest.raises(ValueError, match="Stale"):
            two.open(Inspect(key=known.key, receipt="0" * 64))
        with pytest.raises(ValueError, match="Unknown app"):
            two.search(Search(question="Where?", app=999999999))
    assert place.read_bytes() == body


def test_no_project_data_in_file(body):
    data = json.loads(body)
    assert set(data) == {"schema", "edition", "inputs", "apps", "grades", "more", "docs", "items"}
    assert len(data["apps"]) == 7300
    assert len(data["more"]) == 24
    assert len(data["items"]) == 18924
    withheld = set(data["docs"]) - set(data["items"])
    assert "obelisk-patch05-b" in withheld and len(withheld) == 473
    assert all(data["docs"][k]["allowed"] for k in data["items"])
    assert all(not data["docs"][k]["allowed"] for k in withheld - {"obelisk-patch05-b"})


@pytest.mark.parametrize("kind", ["missing", "size", "short", "one_byte", "dir", "symlink", "fifo"])
def test_reject_before_parsing(place, body, kind, monkeypatch):
    place.parent.mkdir()
    if kind == "symlink":
        real = place.with_suffix(".real")
        real.write_bytes(body)
        place.symlink_to(real)
    elif kind == "fifo":
        os.mkfifo(place)
    elif kind == "dir":
        place.mkdir()
    elif kind == "short":
        place.write_bytes(body[:75])
    elif kind == "size":
        place.write_bytes(body + b" ")
    elif kind == "one_byte":
        place.write_bytes(b"!" + body[1:])

    monkeypatch.setattr(prepared.json, "loads", lambda *_: pytest.fail("Unverified input"))
    with pytest.raises(ValueError, match="Verify the checkout"):
        prepared.restore()


def test_changed_or_linked_directory_cannot_be_published(place, body):
    other = place.parent.with_name("other")
    other.mkdir()
    place.parent.symlink_to(other, target_is_directory=True)
    with pytest.raises(ValueError, match="Verify the checkout"):
        prepared.install(body)
    assert not list(other.iterdir())


def test_never_overwrite_unknown_data(place, body):
    place.parent.mkdir()
    old = b"owner data"
    place.write_bytes(old)
    with pytest.raises(ValueError):
        prepared.install(body)
    with pytest.raises(ValueError):
        prepared.install(b"!" + body[1:])
    assert place.read_bytes() == old


def test_check_inputs_again_at_read_time(place, body, monkeypatch):
    prepared.install(body)
    monkeypatch.setattr(prepared, "inputs", lambda root: "1" * 64)
    with pytest.raises(ValueError, match="Verify the checkout"):
        Released(prepared=True)


def test_review_and_corpus_changes_affect_binding(tmp_path, monkeypatch):
    monkeypatch.setattr(prepared, "GUARDS", ("guard.py",))
    data = tmp_path / "src/funatlas/data/field"
    data.mkdir(parents=True)
    guard = tmp_path / "guard.py"
    record = data / "example.json"
    guard.write_text("one")
    record.write_text("first")
    base = prepared.inputs(tmp_path)
    (data.parent / "unrelated.json").write_text("legacy file outside the release")
    assert prepared.inputs(tmp_path) == base
    guard.write_text("two")
    assert prepared.inputs(tmp_path) != base
    guard.write_text("one")
    record.write_text("other")
    assert prepared.inputs(tmp_path) != base
    record.unlink()
    record.symlink_to(guard)
    with pytest.raises(ValueError):
        prepared.inputs(tmp_path)


@pytest.mark.parametrize("flag", ["--hybrid", "--flash-reader"])
def test_cli_declines_nonlexical_options(flag, monkeypatch):
    monkeypatch.setattr(sys, "argv", ["lab", "--prepared", flag])
    with pytest.raises(SystemExit) as ex:
        main()
    assert ex.value.code == 2


@pytest.mark.parametrize("key", ["FUNATLAS_PROJECT", "FUNATLAS_UPDATE"])
def test_prepare_refuses_project_override(key, place, monkeypatch):
    monkeypatch.setenv(key, "private")
    with pytest.raises(ValueError):
        prepared.prepare()
    assert not place.exists()


def test_no_combined_runtime():
    with pytest.raises(ValueError, match="lexical"):
        Released(hybrid=True, prepared=True)


def test_actual_timing_is_paired_and_cannot_lose_slow_pairs():
    actual = read(HERE / "evidence/lookup-time.json")
    assert startup_receipt.summarize(actual) == actual["summary"]
    for field in ("mode", "responses", "query_ns", "trials"):
        data = deepcopy(actual)
        trial = data["trials"][3]
        if field == "mode":
            trial[field] = "prepared"
        elif field == "responses":
            trial[field][1] = "1" * 64
        elif field == "query_ns":
            trial[field].pop()
        else:
            data["trials"].pop()
        with pytest.raises(ValueError):
            startup_receipt.summarize(data)
    one_slow = deepcopy(actual)
    one_slow["trials"][1]["list_ns"] += 1_000_000_000_000
    assert not startup_receipt.summarize(one_slow)["time_passed"]
