"""Corrupt one item at a time, independently of the outer packet checksum."""

from __future__ import annotations

from copy import deepcopy
from io import BytesIO
from zipfile import ZipFile

import pytest

from . import metrics, package, replay


def ballot():
    a = {"order": ["selected", "unaided"], "issues": [], "choice": "selected", "conflict": False}
    return [a, {**a, "order": a["order"][::-1]}]


def compare(raw, expected=None):
    expected = metrics.resolve(ballot(), "unaided", "selected") if expected is None else expected
    return replay.reproduce_votes(
        {"q": {"unaided": expected}}, {"q": {"unaided": raw}}, ["unaided"], "selected"
    )


def test_disagreement_is_undecided():
    pair = ballot()
    assert compare(pair) == {"unaided": {"AB": 1}}
    pair[1]["choice"] = "unaided"
    with pytest.raises(ValueError, match="Ballots disagree"):
        compare(pair)
    expected = metrics.resolve(pair, "unaided", "selected")
    assert expected["outcome"] == "disagreement" and expected["delta"] == 0
    assert compare(pair, expected) == {"unaided": {"AA": 1}}


@pytest.mark.parametrize(
    "fault",
    [
        {"order": ["selected", "unaided"]},
        {"order": ["unaided", "selected", "unaided"]},
        {"choice": "other"},
        {"issues": ["other"]},
        {"issues": ["selected", "selected"]},
        {"conflict": 1},
        {"confidence": 0.7},
    ],
)
def test_invalid_vote_cannot_be_resolved(fault):
    pair = ballot()
    pair[1].update(fault)
    with pytest.raises(ValueError, match=r"Malformed ballot|Judge order"):
        compare(pair)


def test_missing_is_explicit():
    absent = metrics.resolve([], "unaided", "selected")
    assert compare([], absent) == {"unaided": {}}
    for invalid in (ballot()[:1], [*ballot(), None], [None, None], {}, ["missing"]):
        with pytest.raises(ValueError, match="Malformed ballot"):
            compare(invalid, absent)


@pytest.mark.parametrize(
    "field",
    [
        "completion",
        "pending_ceiling",
        "cached",
        "tickets",
        "unit_denominator",
        "peak_limit",
        "deployment",
    ],
)
def test_price_rejects_inconsistent_units_and_counts(monkeypatch, field):
    source = replay.load("usage")
    row = source if field in source else next(iter(source["stages"].values()))
    row[field] = "unverified" if field == "deployment" else row[field] + 1
    monkeypatch.setattr(replay, "load", lambda _: source)
    with pytest.raises(ValueError, match=r"price basis|meter|Ceiling"):
        replay.price()


def test_manifest_and_packet_are_reproducible(tmp_path):
    files = {"a.txt": b"hello", "b.txt": b"world"}
    loc = tmp_path / "SHA256SUMS"
    manifest = package.checksum(files)
    with pytest.raises(ValueError, match="--admit"):
        package.refresh(loc, manifest, ["a.txt"])
    assert not loc.exists()
    package.refresh(loc, manifest, list(files))
    for key, payload in files.items():
        (tmp_path / key).write_bytes(payload)
    assert replay.verify_manifest(tmp_path) == 2
    packed = package.pack(files)
    assert package.pack(dict(reversed(files.items()))) == packed
    with ZipFile(BytesIO(packed)) as archive:
        assert archive.testzip() is None and len(archive.namelist()) == 2
    (tmp_path / "c.txt").write_bytes(b"unreviewed")
    with pytest.raises(ValueError, match="Incomplete manifest"):
        replay.verify_manifest(tmp_path)
    with pytest.raises(ValueError, match="--admit"):
        package.refresh(loc, package.checksum({**files, "c.txt": b"unreviewed"}), [])
    assert loc.read_bytes() == manifest


@pytest.mark.parametrize(
    "fault", ["index", "linked", "traverse", "absolute", "duplicate", "content", "omitted"]
)
def test_manifest_rejects_change(tmp_path, fault):
    base = tmp_path / "packet"
    base.mkdir()
    item = base / "record"
    item.write_bytes(b"a")
    meta = base / "SHA256SUMS"
    row = package.checksum({"record": b"a"})
    meta.write_bytes(row)
    if fault == "index":
        (tmp_path / "index").write_bytes(row)
        meta.unlink()
        meta.symlink_to(tmp_path / "index")
    if fault == "linked":
        (tmp_path / "record").write_bytes(b"a")
        item.unlink()
        item.symlink_to(tmp_path / "record")
    if fault == "traverse":
        meta.write_bytes(package.checksum({"../packet/record": b"a"}))
    if fault == "absolute":
        meta.write_bytes(package.checksum({str(item): b"a"}))
    if fault == "duplicate":
        meta.write_bytes(row + row)
    if fault == "content":
        item.write_bytes(b"x")
    if fault == "omitted":
        meta.write_bytes(b"")
    with pytest.raises(ValueError):
        replay.verify_manifest(base)


def override(name, data):
    return lambda key: deepcopy(data) if key == name else replay.load(key)


def test_reviewed_example_cannot_change_its_limit():
    data = replay.load("format-examples")
    data["records"][0]["addition"]["limit"] = "All builds"
    with pytest.raises(ValueError, match="Scope changed"):
        replay.formatting.analyze(override("format-examples", data))


def test_released_overlaps_are_bound_to_their_edition():
    data = replay.load("triad-changes")
    data["links"] = "0" * 64
    with pytest.raises(ValueError, match="Edition mismatch"):
        replay.tally.analyze(override("triad-changes", data))


def test_triads_cannot_pass_on_a_core_only():
    source = replay.load("triad-source")
    record = next(iter(source["findings"].values()))
    for zone in ("study", "literal", "paragraph"):
        assert not all(record[zone]["passed"])
    record["paragraph"].update(whole=True, passed=[True] * 4)
    with pytest.raises(ValueError, match="separate scope"):
        replay.tally.analyze(override("triad-source", source))


def test_stale_member():
    data = replay.load("connections")
    data["links"][0]["player"] = "unknown"
    with pytest.raises(ValueError, match="Edition mismatch"):
        replay.tally.analyze(override("connections", data))
