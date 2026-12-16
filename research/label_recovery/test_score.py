"""Verify paired calculations on fabricated binary values only."""

import pytest

from . import panel as p
from .score import paired, parse_ratings, summaries, wilson
from .test_panel import item


def test_uncertainty_is_a_miss_and_extra_fields_stay_private():
    ratings = parse_ratings(
        b"id\tsupport\tuseful\tcomment\nx\t1\t0\tprivate\ny\t0\t1\tprivate\n",
        {"x", "y"},
    )
    assert ratings == {"x": (0, 1, 0), "y": (0, 0, 1)}


@pytest.mark.parametrize(
    "data",
    [
        b"x\t1\t1\n",
        b"x\t1\t1\ny\t1\t2\n",
        b"x\t1\t1\nx\t1\t1\n",
        b"x\t1\t1\nz\t0\t1\n",
        b"x\t1\t1\ny\t\t0\n",
    ],
)
def test_invalid_ratings_are_never_silently_recoded(data):
    with pytest.raises(ValueError):
        parse_ratings(b"id\tsupport\tuseful\n" + data, {"x", "y"})


def test_pair_difference_is_case_minus_control():
    assert paired([(1, 1), (1, 0), (0, 1), (0, 1), (0, 0)]) == {
        "n": 5,
        "cases": 2,
        "controls": 3,
        "difference_pp": -20,
        "both": 1,
        "case_only": 1,
        "control_only": 2,
        "neither": 1,
    }
    assert wilson(0, 10) == [0.0, 0.277533]
    assert wilson(10, 10) == [0.722467, 1.0]
    with pytest.raises(ValueError):
        wilson(0, 0)


def test_group_membership_is_by_case_and_does_not_publish_identifiers():
    a, b = item(1), item(2, app=2, outcome=p.CONTROL)
    ratings = {p.order("id", a.key)[0][:16]: (1, 1, 1), p.order("id", b.key)[0][:16]: (0, 1, 0)}
    totals, table = summaries([(a, b)], ratings)
    assert totals["supported_and_useful"]["case_only"] == 1
    assert totals["support"]["both"] == 1
    assert all(token.encode() not in table for token in [a.key, b.key, *ratings])
    assert b"topic_disagreement\tyes\tsupported_and_useful\t1\t1\t0" in table
