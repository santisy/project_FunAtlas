"""Every removed passage remains visible at the last step it reached."""

import pytest

from scripts.studio.field.flow import STEPS, Flow


def record(key, sample, **changes):
    return {
        "key": key,
        "sample": sample,
        "assessment": "pass",
        "alignment": "ok",
        "entailment": "yes",
        "outcome": "published",
        **changes,
    }


def test_mixed_groups_keep_rejections_and_separate_editorial_holds():
    flow = Flow(["arcade", "puzzle"])
    flow.add("puzzle", record("p", "zh-recent-up"), {"p"}, {"p"}, {"p": "pass"})
    flow.add(
        "puzzle",
        record("f", "discussion", outcome="discussion-review"),
        {"f"},
        {"f"},
        {"f": "pass"},
    )
    flow.add("arcade", record("u", "patch", outcome="precision"), {"u"}, {"u"}, {"u": "hold"})
    flow.add("arcade", record("e", "en-down", outcome="unresolved-fields"), set(), set(), {})
    flow.add(
        "arcade",
        record("r", "en-up", assessment="weak", alignment="", entailment="", outcome="filtered"),
        set(),
        set(),
        {},
    )
    results = flow.summary()
    assert results["all"]["all"] == dict(zip(STEPS, (5, 4, 4, 4, 3, 3, 3, 2, 1), strict=True))
    assert results["arcade"]["announcement"]["precision"] == 1
    assert results["all"]["discussion"]["published"] == 0
    assert results["all"]["review"]["sampled"] == 3
    assert results["puzzle"]["all"]["published"] == 1
    assert not any(results["puzzle"]["announcement"].values())


def test_passage_cannot_skip_a_stage_or_disappear_into_unknown_source():
    flow = Flow(["puzzle"])
    with pytest.raises(ValueError, match="skipped"):
        flow.add("puzzle", record("p", "zh-recent-down"), set(), {"p"}, {"p": "pass"})
    with pytest.raises(ValueError, match="Unclassified"):
        flow.add("puzzle", record("p", "wiki"), {"p"}, {"p"}, {"p": "pass"})
