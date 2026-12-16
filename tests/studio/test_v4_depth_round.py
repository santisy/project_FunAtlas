"""Check the two historical selections, the independent reader and the publication chain."""

import json
import sqlite3
from contextlib import closing
from datetime import UTC, datetime
from hashlib import sha256
from types import SimpleNamespace

import pytest

from funatlas.studio.billing import SCALE
from scripts.studio.field import depth_audit, depth_round
from scripts.studio.field.atlas import merged_games, overview
from scripts.studio.field.backfill import DEST, save
from scripts.studio.field.table_check import supplement


@pytest.mark.parametrize(
    ("reviews", "topics", "available", "n"),
    [
        (2, 5, 100, 0),
        (9, 2, 7, 0),
        (12, 3, 200, 0),
        (3, 2, 91, 80),
        (8, 3, 55, 32),
        (9, 5, 8, 8),
        (10, 2, 65, 22),
        (17, 1, 80, 22),
    ],
)
def test_allowance_tracks_distinct_texts_topics_and_unread_supply(reviews, topics, available, n):
    assert depth_round.allowance(reviews, topics, available) == n


def test_selection_rejects_cross_title_reuse_and_parent_changes(tmp_path, monkeypatch):
    base, parent = SimpleNamespace(revision="b"), SimpleNamespace(revision="p")
    monkeypatch.setattr(depth_round, "allocate", lambda *_: {"2": 1, "10": 1})
    monkeypatch.setattr(depth_round, "exclusions", lambda *_: {"old"})
    plan = dict(
        plan=depth_round.PLAN,
        base="b",
        parent="p",
        allocation={"2": 1, "10": 1},
        packets={"2": ["g2-rabc-1"], "10": ["g10-rdef-2"]},
    )

    def check():
        path = tmp_path / "selection.json"
        path.unlink(missing_ok=True)
        save(path, plan)
        (tmp_path / "selection.sha256").write_text(sha256(path.read_bytes()).hexdigest())
        return depth_round.confirm(base, parent, None, tmp_path)

    assert check() == plan
    for key in ("g10-rabc-2", "g10-rold-4", "g9-rdef-2"):
        plan["packets"]["10"] = [key]
        with pytest.raises(ValueError, match="out-of-scope"):
            check()
    plan["parent"] = "b"
    with pytest.raises(ValueError, match="Unbound"):
        check()


def test_earlier_or_outstanding_charges_cannot_bypass_second_cap(tmp_path):
    path = tmp_path / "meter"
    model = depth_round.ReviewBudget(None, path, daily_limit=100 * SCALE)
    with closing(sqlite3.connect(path)) as db:
        early = datetime(2026, 12, 16, 0, 9, tzinfo=UTC)
        for stage, amount in [("backfill04-test", 30), ("deepen04-test", 41)]:
            db.execute(
                "INSERT INTO requests (id,utc,stage,digest,amount) VALUES(?,?,?,?,?)",
                (stage, "2026-12-15T23:58:00Z", stage, "0" * 64, amount * SCALE),
            )
        model.check_reservation(db, early, SCALE)
        with pytest.raises(RuntimeError, match="allocation ceiling"):
            model.check_reservation(db, early, SCALE + 1)
        with pytest.raises(RuntimeError, match="off-peak"):
            model.check_reservation(db, early.replace(minute=55), 1)
        with pytest.raises(RuntimeError, match="Daily Flash"):
            model.check_reservation(db, early, 101 * SCALE)


def test_two_rounds_count_shared_games_once_and_respect_previous_topics():
    left = dict(
        app=101,
        genre="idle",
        before=6,
        topics=2,
        reviews=2,
        new_topics=1,
        proposed=3,
        qualifies=False,
    )
    right = dict(left, before=8, topics=3, reviews=2, new_topics=0, qualifies=True)
    zero = dict(left, app=102, reviews=0, new_topics=0, proposed=1)
    batch = merged_games([left], [right, zero])
    first = dict(
        games=1, passages=40, reviews=2, proposed=3, qualifies=0, new_topics=1, estimated_cny=0.1
    )
    last = dict(first, games=2, passages=64, qualifies=1, new_topics=0, proposed=4)
    combined = overview(batch, first, last)
    assert combined == dict(
        games=2,
        overlap=1,
        passages=104,
        reviews=4,
        qualifies=1,
        proposed=7,
        new_topics=1,
        estimated_cny=0.2,
    )
    assert batch == [dict(left, reviews=4, proposed=6, qualifies=True), zero]
    assert left["reviews"] == 2
    for bad in [dict(right, before=6), dict(right, topics=4), dict(right, genre="management")]:
        with pytest.raises(ValueError, match="starting point"):
            merged_games([left], [bad])
    with pytest.raises(ValueError, match="totals"):
        overview(batch, first, dict(last, reviews=3))


def test_archive_reader_checks_receipts_and_known_keys_without_model_or_database():
    summary = json.loads((DEST / "summary.json").read_bytes())
    roster = dict.fromkeys(r["app"] for r in summary["cases"])

    def reader(name):
        return (DEST.parent / name).read_bytes()

    def run(parent, known):
        return supplement(
            reader, "backfill", summary["dataset"], parent, "2026-12-15T00:00:00Z", roster, known
        )

    keys = set()
    result = run(summary["dataset"], keys)
    assert result["reviews"] == len(keys) == 299 and result["games_with_additions"] == 72
    with pytest.raises(ValueError, match="unreviewed"):
        run(summary["dataset"], keys)
    with pytest.raises(ValueError, match="chain"):
        run(result["dataset"], set())


def test_activation_requires_both_search_channels_and_original_pin(monkeypatch):
    first = SimpleNamespace(observations=[0])
    last = SimpleNamespace(observations=[1, 2])
    monkeypatch.setattr(depth_audit, "digest", lambda d: "end")
    proof = dict(
        dataset="end",
        lookups=3,
        new_vectors=3,
        parent_restored=True,
        worst_rank={"lexical": 2, "vector": 1},
    )
    depth_audit.check_activation(proof, first, last)
    depth_audit.check_activation(proof | dict(lookups=1, new_vectors=1), first)
    with pytest.raises(ValueError, match="search update"):
        depth_audit.check_activation(proof, first)
    for value in [
        dict(worst_rank={"vector": True, "lexical": 1}),
        dict(parent_restored=False),
        dict(dataset="wrong"),
        dict(lookups=2),
        dict(worst_rank={"vector": 1}),
        dict(worst_rank={"vector": 0, "lexical": 1}),
    ]:
        with pytest.raises(ValueError, match="search update"):
            depth_audit.check_activation(proof | value, first, last)
