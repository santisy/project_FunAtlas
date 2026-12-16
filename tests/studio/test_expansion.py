"""Guard rotation, exclusions, durable progress and partial approvals using no provider."""

import json
import random

import pytest

from research.data_recovery import expansion as plan
from research.data_recovery import work


def row(i, app, route="prioritize", **edits):
    return dict(
        dict(
            item=f"k{i}",
            pool="fresh",
            ordinal=i,
            route=route,
            app=app,
            document=f"d{i}",
            request=f"r{i}",
            response=f"s{i}",
            span=f"p{i}",
            depth=0,
            rank=i,
            useful=0.8,
            genre="arcade",
            checksum=f"b{i}",
            language="english",
            cohort="candidate",
        ),
        **edits,
    )


def test_rotate_through_titles_before_revisiting_one_of_them():
    rows = [
        row(12, 8),
        row(13, 8, useful=0.96),
        row(9, 6),
        row(10, 6),
        row(11, 6),
        row(2, 4, depth=7),
    ]
    for n in range(4):
        random.Random(n).shuffle(rows)
        groups, _ = plan.classify(rows, set())
        primary = plan.ordered(groups["priority"])
        assert [r["app"] for r in primary] == [8, 6, 4, 8, 6, 6]
        assert primary[0]["item"] == "k13"
        stats = plan.stats(primary)
        assert (stats["games"], stats["zero"], stats["count"]) == (3, 2, 6)
        assert plan.stats(primary[::-1])["sha256"] != stats["sha256"]


def test_entire_trials_and_skipped_sources_are_withheld():
    rows = [
        row(1, 1),
        row(2, 1, cohort="relabel"),
        row(3, 1, cohort="development"),
        row(4, 1, cohort="confirmation"),
        row(5, 1, "hold"),
        row(6, 1, "defer"),
        row(7, 1, "audit"),
        row(8, 1, "retain"),
        row(9, 2, "retain", useful=0.35),
        row(10, 2, "retain", useful=0.41),
        row(11, 3, "retain"),
        row(12, 3, "prioritize"),
    ]
    groups, pools = plan.classify(rows, {"d1"})
    assert [r["item"] for r in plan.ordered(groups["priority"])] == ["k12"]
    assert {r["item"] for r in plan.ordered(groups["control"])} == {"k7", "k8", "k10"}
    assert pools["fresh"]["study"] == 3 and pools["fresh"]["trial"] == 1
    assert pools["fresh"].total() == len(rows)
    with pytest.raises(ValueError, match="Unknown routing"):
        plan.classify([row(1, 1, route=None)], set())


def test_coverage_ranges_cover_every_initial_position_exactly_once():
    counts = {"fresh": 52945, "extension": 187203, "recover": 12688}
    for source, end in counts.items():
        ranges = [p[source] for p in plan.SEGMENTS.values() if source in p]
        positions = [k for a, b in ranges for k in range(a, (b or end) + 1)]
        assert positions == list(range(1, end + 1))
    assert plan.SEGMENTS["earlier"] == {"older": (1, None)}
    assert work.method()["execution"]
    assert sum(json.loads(p.SEAL.read_bytes())["rows"] for p in plan.HOLDOUTS) == 8280


def test_batch_slices_include_the_last_document_and_reject_truncation(monkeypatch):
    monkeypatch.setattr(plan, "WIDTH", 2)
    rows = list(range(5))
    assert list(work.blocks(rows)) == [(0, (0, 1)), (1, (2, 3)), (2, (4,))]
    assert list(work.blocks(rows, 1, 2)) == [(1, (2, 3)), (2, (4,))]
    for start, take in ((-1, 1), (0, 0), (0, 4), (3, None), (2, 2)):
        with pytest.raises(ValueError):
            list(work.blocks(rows, start, take))


def test_strict_replay_and_no_overwrite(tmp_path):
    folder = tmp_path / "work"
    folder.mkdir(mode=0o700)
    ref = row(1, 1)
    proposal = {"x": 1}
    draft = dict(key="k1", screen="r1", outcome="review", proposal=proposal, final_request="c1")
    result = dict(
        draft,
        outcome="supported",
        checked=proposal,
        independent={"scores": {"topic": 0.5}},
        reread={"decision": "ok"},
    )
    with pytest.raises(ValueError, match="Missing offline"):
        work.store(folder, 0, [ref], [result], first=False, live=False)
    work.store(folder, 0, [ref], [draft], first=True, live=True)
    for live in (True, False):
        work.store(folder, 0, [ref], [result], first=False, live=live)
    bad = dict(result, final_request="c2")
    with pytest.raises(ValueError, match="Changed draft"):
        work.store(folder, 0, [ref], [bad], first=False, live=True)
    with pytest.raises(ValueError, match="different source"):
        work.validate(row(2, 3), result, False)
    with pytest.raises(ValueError, match="Missing affirmative"):
        work.validate(ref, result, True)
    with pytest.raises(ValueError, match="Missing independent"):
        work.validate(ref, draft, False)
    with pytest.raises(ValueError, match="Conflicting"):
        work.validate(ref, dict(result, hold=True), False)
    with pytest.raises(ValueError, match="early refusal"):
        work.require_prefix({"outcome": "strength"}, result)


def test_malformed_jobs_do_not_start():
    for opts in (
        dict(live=True),
        dict(project="test"),
        dict(first=True, live=True, project="test"),
        dict(workers=0),
        dict(workers=49),
    ):
        with pytest.raises(ValueError):
            work.run("coverage", "priority", **opts)
    with pytest.raises(ValueError):
        plan.folder("coverage", "../control")
