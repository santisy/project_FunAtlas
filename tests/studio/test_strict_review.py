"""Exercise the stricter review gate without any private inputs or provider calls."""

from copy import deepcopy

import pytest

from research.data_recovery import review_census
from research.data_recovery import strict_review as review
from research.data_recovery.receipts import canonical

YES = (1, 1, 1, 1, 1)
NO = (1, 1, 0, 1, 0)


def population():
    rows = {f"{i:016x}": dict(group="passed" if i < 900 else "held") for i in range(1200)}
    prior = {k: (YES, NO) for i, k in enumerate(rows) if i < 100 or i >= 1130}
    return rows, prior


def test_no_previous_grade_is_drawn_and_original_aliases_are_unlinkable_without_salt():
    entries, prior = population()
    salt = bytes(32)
    aliases, panels = review.membership("depth", entries, prior, salt)
    assert len(aliases) == 900 and not entries.keys() & aliases.keys()
    assert len(panels) == 4 and max(map(len, panels.values())) <= 240
    assert set(aliases.values()).isdisjoint(prior)
    assert sum(entries[key]["group"] == "passed" for key in aliases.values()) == 800
    changed, shuffled = review.membership("depth", entries, prior, b"z" * 32)
    assert set(aliases.values()) == set(changed.values())
    assert aliases.keys().isdisjoint(changed)
    assert shuffled != panels
    assert review.membership("depth", dict(reversed(list(entries.items()))), prior, salt) == (
        aliases,
        panels,
    )
    assert {k for panel in panels.values() for k in panel} == aliases.keys()


def test_no_duplicate_missing_or_rescued_rows():
    approved = {"k": 1, "l": 1, "m": 1}
    prior = {"k": (YES, NO), "n": (YES, YES)}
    fresh = {"l": (YES, YES), "m": (NO, NO), "o": (YES, YES)}
    assert review.combine(approved, prior, fresh) == {
        "k": (YES, NO),
        "l": (YES, YES),
        "m": (NO, NO),
    }
    for bad in (dict(fresh, k=(YES, YES)), dict(m=(YES, YES))):
        with pytest.raises(ValueError):
            review.combine(approved, prior, bad)


def test_public_audit_replays_commitments_and_all_votes(tmp_path, monkeypatch):
    entries, prior = population()
    origin = tmp_path / "frozen"
    origin.write_bytes(b"fixed")
    salt = b"x" * 32
    approved = {k: v for k, v in entries.items() if v["group"] == "passed"}
    aliases, panels = review.membership("depth", entries, prior, salt)
    monkeypatch.setattr(review, "AUDITS", tmp_path)
    monkeypatch.setattr(review.single_audit, "paths", lambda w: (origin,) * 4)

    def frame(w, s):
        return approved, prior, *review.membership(w, entries, prior, s)

    monkeypatch.setattr(review, "frame", frame)
    draw, grades, report = review.paths("depth")
    exports = {n: dict(count=len(keys), packet="a" * 64) for n, keys in panels.items()}
    hashes = {f"{n}-{side}": "f" * 64 for n in panels for side in ("a", "b")}
    draw.write_bytes(canonical(review.proof("depth", salt, exports)) + b"\n")
    votes = {k: (YES, YES) for k in aliases}
    grades.write_bytes(review_census.table(votes))
    result = review.results("depth", salt, grades.read_bytes(), hashes)
    report.write_bytes(canonical(result[0]) + b"\n")
    assert review.public("depth") == result
    assert result[0]["groups"]["combined"]["all_three"]["both_yes"] == 800
    assert result[0]["groups"]["held"]["all_three"]["both_yes"] == 100
    with pytest.raises(ValueError):
        review.results("depth", bytes(32), grades.read_bytes(), hashes)
    with pytest.raises(ValueError):
        review.results("depth", salt, grades.read_bytes(), {})
    bad = deepcopy(votes)
    bad.pop(next(iter(votes)))
    with pytest.raises(ValueError):
        review.results("depth", salt, review_census.table(bad), hashes)
    grades.write_bytes(review_census.table({k: (NO, YES) for k in votes}))
    with pytest.raises(ValueError):
        review.public("depth")


def test_release_must_reject_mixed_approvals_and_incomplete_grades(monkeypatch):
    from research.data_recovery import single_stage as stage

    def mock_results(wave):
        return (
            {"groups": {"combined": {"all_three": {"n": 3, "both_yes": 1}}}},
            dict.fromkeys(["a", "b", "c"]),
            dict(a=(YES, YES), b=(YES, NO), c=(NO, NO)),
        )

    monkeypatch.setattr(review, "public", mock_results)
    monkeypatch.setattr(stage, "proof", lambda w, complete=False: {"paired": complete})
    manifest = dict(
        stage="depth",
        format=stage.FORMAT,
        admission=stage.STRICT,
        individual=True,
        proof={"paired": True},
        counts=dict(held=2, passed=1, repeated_claim=0),
    )
    assert len(stage.public("depth", manifest)[0]) == 3
    for bad in (
        dict(individual=False),
        dict(counts=dict(held=1, passed=2, repeated_claim=0)),
        dict(proof={"paired": False}),
    ):
        with pytest.raises(ValueError):
            stage.public("depth", dict(manifest, **bad))
    audit, eligible, votes = mock_results("depth")
    votes.pop("b")
    with pytest.raises(ValueError, match="Every approval"):
        stage.select("depth", [], (audit, eligible, votes), set())
