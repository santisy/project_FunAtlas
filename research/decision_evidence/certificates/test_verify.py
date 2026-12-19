"""Proof boundary, simple counterexamples, offline CLI and historical withdrawal."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from ..questions.study import BASE
from . import export
from .reduce import basis
from .verify import Invalid, Record, establish, read_json, sha, verify


def demo(key):
    return read_json(export.DEMOS / (key + ".json"))


def ledger():
    return read_json(BASE / "series-browser.json")["runs"][-1]["calls"][1:]


@pytest.mark.parametrize("kind", ["latest", "fewest"])
def test_witness_only_does_not_confirm_the_optimum(kind):
    v = demo("neighbors-" + kind)
    assert verify(v) == sha(v)
    v["records"] = v["records"][:2]
    with pytest.raises(Invalid, match="unseen branch"):
        verify(v)


def test_old_pair_unchanged_while_new_solution_exists():
    for k in ("fewest", "latest"):
        early = demo("neighbors-" + k)
        late = demo("spoon-" + k)
        assert early["scope"]["build_sha256"] == late["scope"]["build_sha256"]
        assert early["scope"]["reset_sha256"] != late["scope"]["reset_sha256"]
        assert [r["won"] for r in early["records"][:2]] == [False, True]
        assert verify(late, scope=late["scope"]) == sha(late)
        with pytest.raises(Invalid, match="Different game"):
            verify(early, scope=late["scope"])
        for row in early["records"]:
            if row["path"] == late["witness"]:
                row["won"] = True
        with pytest.raises(Invalid, match="beats"):
            verify(early)


@pytest.mark.parametrize(
    "damage",
    [
        "loss",
        "win",
        "menu",
        "short",
        "measurement",
        "alias",
        "unknown",
        "budget",
        "identifier",
        "goal",
        "value",
        "flag",
    ],
)
def test_missing_corrupt_or_ambiguous_evidence(damage):
    v = demo("spoon-2")
    left, right = v["records"][:2]
    if damage == "loss":
        left["won"] = True
    if damage == "win":
        right["won"] = False
    if damage == "menu":
        left["menus"][0].remove("slot1")
    if damage == "short":
        left["menus"] = left["menus"][:-1]
    if damage == "measurement":
        right["won"] = 1
    if damage == "alias":
        right["artifact"] = left["artifact"]
    if damage == "unknown":
        v["priority"] = "easy"
    if damage == "budget":
        v["question"] = True
    if damage == "identifier":
        v["revision"] = "N/A"
    if damage == "goal":
        v["scope"]["goal"]["value"] = 1
    if damage == "value":
        v["value"] = 1
    if damage == "flag":
        v["source"] = "other"
    with pytest.raises(Invalid):
        verify(v)


def test_manifest_expected_identity_and_goal():
    v = demo("neighbors-1")
    v["records"][0]["artifact"] = "d" * 64
    assert verify(v) == sha(v)
    with pytest.raises(Invalid, match="digest"):
        verify(v, expected=sha(demo("neighbors-1")))
    with pytest.raises(Invalid, match="Wrong brief"):
        verify(v, revision="e" * 64)


def test_unequal_lengths_may_require_a_menu_even_without_a_closer_ending():
    # The first press b can still be a one-edit answer until we learn b forces c.
    paths = [
        ("aaa", ["ab", "a", "ab"], False),
        ("aab", ["ab", "a", "ab"], False),
        ("bc", ["ab", "c"], True),
    ]
    rows = [
        Record(tuple(path), tuple(tuple(v) for v in menus), won, sha(path))
        for path, menus, won in paths
    ]
    original, winner = tuple("aaa"), tuple("bc")
    bound, subset = basis([x.path for x in rows], original, winner, "fewest")
    assert bound == 3 and len(subset) == 3
    establish(original, winner, "fewest", 3, rows)
    with pytest.raises(Invalid):
        establish(original, winner, "fewest", 3, rows[::2])


def test_different_lengths_and_forced_menus():
    # The c branch already changed its first label. Its full menu rules out a later match.
    paths = [
        ("aaa", ["abc", "a", "a"], False),
        ("bba", ["abc", "b", "a"], True),
        ("cb", ["abc", "bd"], False),
        ("cda", ["abc", "bd", "a"], False),
    ]
    rows = [
        Record(tuple(path), tuple(tuple(v) for v in menus), won, sha(path))
        for path, menus, won in paths
    ]
    original, winner = tuple("aaa"), tuple("bba")
    bound, subset = basis([x.path for x in rows], original, winner, "fewest")
    assert bound == 2 and len(subset) == 3 and subset[2] == tuple("cb")
    establish(original, winner, "fewest", 2, rows[:3])
    with pytest.raises(Invalid):
        establish(original, winner, "fewest", 2, rows[:2])


def test_past_snapshot_and_explicit_withdrawal():
    calls = ledger()
    assert export.make(calls[:-2], 3) == demo("spoon-3")
    with pytest.raises(Invalid, match="withdrawn"):
        export.make(calls, 3)


@pytest.mark.parametrize("damage", ["drop", "shift", "read", "change", "late", "unconfirmed"])
def test_corrupt_series_log(damage):
    calls = ledger()[:-2]
    if damage == "drop":
        del calls[3]
    if damage == "shift":
        calls[5]["arguments"]["request"]["scope"]["reset"] = "changed"
    if damage == "read":
        calls[-1]["result"]["report"]["fewest"]["proven"] = False
    if damage == "change":
        calls[3]["result"]["head"] = "e" * 64
    if damage == "late":
        calls[1]["arguments"]["request"]["run"]["deterministic"] = False
    if damage == "unconfirmed":
        calls = calls[:3]
    with pytest.raises(ValueError):
        export.make(calls, 1)


def test_no_hidden_imports(tmp_path):
    script = Path(__file__).with_name("verify.py")
    proof = export.DEMOS / "spoon-3.json"

    def invoke(f, *args):
        return subprocess.run(
            [sys.executable, "-I", "-S", str(script), str(f), *args],
            env={"HOME": str(tmp_path), "LANG": "C.UTF-8"},
            cwd=tmp_path,
            capture_output=True,
            timeout=10,
        )

    result = invoke(proof, "--expect", sha(demo("spoon-3")))
    assert result.returncode == 0 and b"Historically sufficient" in result.stdout
    failed = invoke(proof, "--revision", "b" * 64)
    assert failed.returncode != 0 and b"Wrong brief" in failed.stderr
    broken = tmp_path / "data.json"
    broken.write_text('{"schema":"a","schema":"b"}')
    assert b"Duplicate JSON" in invoke(broken).stderr


def test_cli_requires_current_read_and_exclusive_output(tmp_path, monkeypatch):
    f = tmp_path / "ledger.json"
    out = tmp_path / "proof.json"
    monkeypatch.setattr(
        sys, "argv", ["export", "--ledger", str(f), "--question", "3", "--out", str(out)]
    )
    calls = ledger()
    for bad in [calls, calls[:-3]]:
        f.write_text(json.dumps(bad))
        with pytest.raises(SystemExit):
            export.main()
        assert not out.exists()
    f.write_text(json.dumps(calls[:-2]))
    previous = os.umask(0)
    try:
        export.main()
    finally:
        os.umask(previous)
    assert read_json(out) == demo("spoon-3") and (out.stat().st_mode & 0o077) == 0
    with pytest.raises(SystemExit):
        export.main()
