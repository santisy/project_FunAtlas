"""The portable acquisition figures exclude wiki rules and earlier editions."""

import json
from collections import Counter

import pytest

from scripts.studio.field.yield_report import ReviewBreakdown, Sample, added, measure


def test_incremental_groups_overlap_and_thresholds():
    earlier = Sample(players=Counter({1: 9, 2: 11}), developers=Counter({3: 2}), topics={(1, "a")})
    more = Sample(
        players=Counter({1: 2, 3: 5}),
        developers=Counter({1: 2}),
        topics={(1, "a"), (1, "b"), (3, "a")},
    )
    assert added(earlier, more) == {
        "additional_games_with_player_notes": 1,
        "additional_games_with_both": 2,
        "additional_game_topic_pairs": 2,
        "additional_game_topic_pairs_on_previously_covered_games": 1,
        "games_at_ten_before": 1,
        "games_at_ten_after": 2,
        "games_reaching_ten_player_notes": 1,
    }
    assert earlier.players[1] == 9


def test_portable_sampling_join_and_rejections(tmp_path):
    plans = [
        {"stage": "steam", "app": 1, "candidates": 2, "eligible": {"en-up": 1, "en-down": 1}},
        {"stage": "supplement", "app": 1, "candidates": 0},
        {"stage": "forum", "app": 1, "candidates": 1, "eligible": {"discussion": 1}},
        {"stage": "casual", "app": 2, "depth": False, "candidates": 1, "eligible": {"patch": 1}},
    ]
    rows = [
        {
            "app": 1,
            "source": {"channel": "review", "recommended": True, "language": "english"},
            "sample": "en-up",
            "note": {"key": "a", "topics": ["shop"], "experience": {"stance": "negative"}},
        },
        {
            "app": 1,
            "source": {"channel": "discussion"},
            "sample": "discussion",
            "note": {"key": "b", "topics": ["shop", "price"], "experience": {"stance": "mixed"}},
        },
        {"app": 2, "source": {"channel": "announcement"}, "sample": "patch", "note": {"key": "c"}},
    ]
    decisions = (
        "app\tstage\tkey\tsample\toutcome\n"
        "1\tsteam\ta\ten-up\tpublished\n"
        "1\tsteam\td\ten-down\tprecision\n"
        "1\tforum\tb\tdiscussion\tpublished\n"
        "2\tcasual\tc\tpatch\tpublished\n"
    )
    for name, data in (("sampling", plans), ("observations", rows)):
        (tmp_path / (name + ".jsonl")).write_text("".join(json.dumps(r) + "\n" for r in data))
    target = tmp_path / "decisions.tsv"
    target.write_text(decisions)
    report = measure(tmp_path, tmp_path)
    summary = report["samples"]
    assert (
        summary["steam"]["recommended_negative"] == summary["steam"]["binary_stance_and_vote"] == 1
    )
    assert summary["steam"]["retained_per_1000_candidates"] == 500
    assert summary["supplement"]["retained_per_1000_candidates"] is None
    assert summary["light"]["developer_notes"] == 1
    assert summary["forum"]["reviews"] == 0
    assert report["discussions_over_all_steam"]["additional_game_topic_pairs"] == 1
    assert report["reviews"]["by_sampling_bucket"]["en-down"]["retained"] == 0
    for altered in (
        decisions.replace("en-up", "zh-up"),
        decisions.replace("published", "held"),
        decisions + "1\tsteam\te\ten-up\tinvalid\n",
    ):
        target.write_text(altered)
        with pytest.raises(ValueError):
            measure(tmp_path, tmp_path)


def test_review_yield_counts_each_game_topic_once_and_ignores_unavailable_votes():
    audit = ReviewBreakdown()
    pool = {"en-recent-down": 4, "zh-recent-up": 3, "zh-up": 3}
    audit.plan({"stage": "steam", "eligible": pool})
    audit.plan({"stage": "supplement", "eligible": pool})

    def add(app, sample, vote, topics, stance="negative"):
        language = "english" if sample.startswith("en") else "schinese"
        row = {
            "app": app,
            "source": {"channel": "review", "language": language, "recommended": vote},
            "sample": sample,
            "note": {"topics": topics, "experience": {"stance": stance}},
        }
        audit.candidate(sample)
        audit.retained(row)

    add(1, "en-recent-down", False, ["shop", "price"])
    add(1, "zh-up", True, ["shop"])
    add(1, "zh-up", True, ["shop", "amount"])
    add(2, "zh-recent-up", None, ["draw"])
    add(3, "zh-recent-up", True, ["draw"], "mixed")
    result = audit.summary()
    labels = result["by_sampling_bucket"]["zh-up"]
    assert labels["eligible_windows"] == 6
    assert labels["without_source_vote"] == 1
    assert result["schinese_over_english"]["additional_games"] == 2
    assert result["schinese_over_english"]["additional_game_topics"] == 3
    assert result["english_over_schinese"]["additional_game_topics"] == 1
    assert result["criticism_in_recommended_over_not_recommended"] == {
        "base_reviews": 1,
        "additional_reviews": 2,
        "base_games": 1,
        "additional_games": 0,
        "base_game_topics": 2,
        "additional_game_topics": 1,
        "overlapping_game_topics": 1,
    }
    with pytest.raises(ValueError, match="disagree"):
        add(1, "zh-up", False, ["shop"])
    audit.candidate("en-up")
    with pytest.raises(ValueError, match="exceed"):
        audit.summary()
