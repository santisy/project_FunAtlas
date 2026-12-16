"""A historical sample never reuses rejected texts or the clocks of newer evidence."""

import sqlite3
from contextlib import closing
from datetime import UTC, datetime
from types import SimpleNamespace

import pytest

from funatlas.flash import MODEL
from funatlas.studio.billing import FINGERPRINT, SCALE
from scripts.studio.field import backfill as b
from scripts.studio.field import backfill_audit as audit
from scripts.studio.field.backfill_run import BackfillModel, mask_order


def test_masked_judgments_keep_original_identity_and_require_complete_reason(tmp_path):
    path = tmp_path / "review.tsv"
    header = "id\tdecision\treason\n"
    proposals = {"a": 2, "b": 1}
    first, second = mask_order(proposals)
    yes = "m0001\tpass\tThe same delay appears in the source.\n"
    no = "m0002\thold\tThe cause is an inference about the player.\n"
    path.write_text(header + yes + no)
    assert audit.reviewed(path, proposals) == {first}
    assert second not in audit.reviewed(path, dict(reversed(proposals.items())))
    for rows in (no + yes, yes, yes + yes, yes + "m0002\thold\tWeak\n"):
        path.write_text(header + rows)
        with pytest.raises(ValueError, match="judgments"):
            audit.reviewed(path, proposals)


def test_backfill_distinguishes_shared_bills_new_topics_and_held_records():
    receipt = dict(
        model=MODEL,
        fingerprint=FINGERPRINT,
        requested_at="2026-12-15T22:00:00Z",
        finish="stop",
        input_sha256="a" * 64,
        usage=dict(prompt_tokens=100, completion_tokens=25, prompt_cache_hit_tokens=0),
    )
    calls = audit.checked_receipts([receipt])
    with pytest.raises(ValueError, match="historical receipt"):
        audit.checked_receipts([receipt, receipt])

    def pack(extra):
        ids = list(range(9 + extra))
        return SimpleNamespace(
            anchors={1: ids, 2: []},
            sources={i: SimpleNamespace(sha256=str(i), channel="review") for i in ids},
            notes={i: SimpleNamespace(source=i, topics=[i % 2 if i < 9 else 2]) for i in ids},
            genres={1: "arcade", 2: "arcade"},
        )

    plan = {"rules": {"gap": {"arcade": [1]}, "popularity": {"arcade": [1, 2]}}}
    proposals = {"first": (1, {}), "held": (2, {})}
    other = audit.checked_receipts([{**receipt, "input_sha256": "b" * 64}])
    result = audit.compare(
        pack(0), pack(1), plan, {1: calls, 2: other}, proposals, {"first": [2], "held": [3]}
    )["all"]
    assert result["overlap"] == 1
    assert result["union"]["requests"] == 2
    assert result["union"]["estimated_cny"] == pytest.approx(0.0004)
    assert result["union"]["qualifies"] == result["union"]["new_topics"] == 1
    assert result["union"]["reviews"] == 1 and result["union"]["proposed"] == 2
    assert result["gap"]["passages"] == 40 and result["popularity"]["passages"] == 80


def test_strata_rotation_without_reusing_an_old_rejection():
    def fragment(i, rank=3, updated=2):
        s = SimpleNamespace(
            sha256=str(i) * 64,
            created=2,
            updated=updated,
            fetched=datetime.fromtimestamp(3, UTC),
            channel="review",
        )
        return SimpleNamespace(
            key=str(i), source=s, span=SimpleNamespace(sha256=f"span{i}"), rank=rank
        )

    strata = {
        "zh-up": [fragment(3), fragment(4, 1), fragment(6, updated=3)],
        "en-up": [fragment(1), fragment(5, 4), fragment(7, 4), fragment(8), fragment(9)],
        "en-recent-up": [fragment(2, 4), fragment(5, 4)],
    }
    batch = b.remaining(strata, 3, {"7" * 14}, {"span9"})
    assert [r.key for r in batch] == ["2", "3", "5", "1", "8"]
    assert not b.remaining(strata, 4, set(), set())


def test_equal_per_group_budgets_and_same_title_only_processed_once():
    titles = [b.Package(i, 200 - i, 1, 32, i, 4, 40) for i in range(1, 10)]
    titles.append(b.Package(10, 1, 1, 32, 3, 3, 40))
    groups = {p.app: ("puzzle" if p.app < 10 else "arcade") for p in titles}
    rankings = b.slots(titles, groups)
    assert rankings["gap"]["puzzle"] == list(range(9, 1, -1))
    assert rankings["popularity"]["puzzle"] == list(range(1, 9))
    for lists in rankings.values():
        assert lists["arcade"] == [10] and not lists["management"]
    assert b.selected(rankings) == list(range(1, 11))
    assert b.slots(titles[::-1], groups) == rankings


def test_masked_review_is_stable_and_does_not_name_a_title():
    candidates = ["q9", "q4", "q6"]
    assert mask_order(candidates) == mask_order(reversed(candidates))
    assert list(mask_order(candidates).values()) == ["m0001", "m0002", "m0003"]


def test_backfill_and_daily_limits_apply_to_the_same_reservation(tmp_path):
    with closing(sqlite3.connect(tmp_path / "test.db")) as db:
        model = BackfillModel(None, tmp_path / "test.db", daily_limit=100 * SCALE)
        allowed = datetime(2026, 12, 16, 0, 5, tzinfo=UTC)
        model.check_reservation(db, allowed, 1)
        with pytest.raises(RuntimeError, match="off-peak"):
            model.check_reservation(db, allowed.replace(hour=1), 1)
        with pytest.raises(RuntimeError, match="off-peak"):
            model.check_reservation(db, allowed.replace(minute=58), 1)
        with pytest.raises(RuntimeError, match="Daily Flash"):
            model.check_reservation(db, allowed, 101 * SCALE)
        db.execute(
            "INSERT INTO requests (id,utc,stage,digest,amount) VALUES(?,?,?,?,?)",
            ("ticket", "2026-12-15T23:01:22Z", "backfill04-stage", "a" * 64, 29 * SCALE),
        )
        model.check_reservation(db, allowed, SCALE)
        with pytest.raises(RuntimeError, match="Historical review budget"):
            model.check_reservation(db, allowed, SCALE + 1)
