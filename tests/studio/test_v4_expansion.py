"""Separate what a sampling policy knew from the later observations used to score it."""

from dataclasses import asdict, replace

import pytest

from scripts.studio.field.audit import publish_counts
from scripts.studio.field.expansion import Outcome, Package, choose, compare, load, score

POPULAR = Package(1, 1000, 0, 80, 14, 4, 900)
CLOSE = Package(2, 200, 1, 20, 9, 3, 600)
YIELD = Package(3, 150, 0, 5, 5, 1, 800)
UNSEEN = Package(4, -1, 1, 0, 0, 0, 100)
GAMES = (POPULAR, CLOSE, YIELD, UNSEEN)
RESULTS = {
    1: (POPULAR, Outcome(12, 10, 0, 100_000_000)),
    2: (CLOSE, Outcome(2, 1, 0, 50_000_000)),
    3: (YIELD, Outcome(9, 8, 1, 20_000_000)),
    4: (UNSEEN, Outcome(1, 1, 1, 10_000_001)),
}


def test_whole_packages_skip_oversize_and_distinguish_zero_from_unknown():
    assert list(choose(GAMES, 850)) == [CLOSE, UNSEEN]
    assert list(choose(GAMES, 99)) == []
    assert UNSEEN.priority("popularity") > replace(UNSEEN, volume=0).priority("popularity")
    assert min(GAMES, key=lambda r: r.priority("listing")) == CLOSE
    assert min(GAMES, key=lambda r: r.priority("yield")) == YIELD
    assert min(GAMES, key=lambda r: r.priority("gap")) == CLOSE
    assert max(GAMES, key=lambda r: r.priority("gap")) == POPULAR


def test_expanding_an_already_covered_game_or_one_topic_does_not_qualify():
    assert score(GAMES, RESULTS) == {
        "passages": 2400,
        "packages": 4,
        "retained_review_notes": 24,
        "new_game_topics": 2,
        "first_review": 1,
        "newly_qualified": 1,
        "newly_qualified_clear": 1,
        "estimated_cny": 1.80000001,
    }
    item = Outcome(5, 5, 2, 0)
    assert score([YIELD], {3: (YIELD, item)})["newly_qualified"] == 1
    assert score([YIELD], {3: (YIELD, replace(item, added_documents=4))})["newly_qualified"] == 0


def test_policy_result_replays_identically_when_table_order_changes(tmp_path):
    data = [asdict(a) | asdict(b) for a, b in RESULTS.values()]
    path = tmp_path / "expansion.tsv"
    publish_counts(data, tmp_path, path.name)
    expected = compare(path)
    publish_counts(data[::-1], tmp_path, path.name)
    assert compare(path) == expected
    cap = expected["by_cap"]["1000"]
    assert cap["popularity"]["newly_qualified"] == 0
    assert cap["gap"]["newly_qualified"] == 1
    assert cap["shuffled_newly_qualified_range"] == [0, 1]
    assert expected["by_cap"]["10000"]["gap"] == expected["full"]
    publish_counts(data + data[:1], tmp_path, path.name)
    with pytest.raises(ValueError, match="Repeated"):
        load(path)
    publish_counts([data[0] | {"units": -1}], tmp_path, path.name)
    with pytest.raises(ValueError, match="Inconsistent"):
        load(path)
