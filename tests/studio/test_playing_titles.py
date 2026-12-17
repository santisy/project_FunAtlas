"""Ordinary prepositions after 'playing' can collide with titles in the tail catalog."""

from types import SimpleNamespace

import pytest

from funatlas.studio.snapshot_titles import SnapshotNames


@pytest.fixture
def catalog():
    terms = ("AGAINST", "With", "After", "Tumble", "Play Island")
    return SnapshotNames(
        {i: SimpleNamespace(title=t) for i, t in enumerate(terms, 1)}, {}, broad=True
    )


@pytest.mark.parametrize(
    "text",
    [
        "Two experiences of playing against a timer in tabletop party games",
        "I'm playing with my friends.",
        "Why did they keep playing after losing?",
        "Playing against a clock is different from going AGAINSTTIME.",
    ],
)
def test_conditions_are_not_games(catalog, text):
    assert catalog.match(text) == []


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("playing AGAINST after work", 1),
        ('playing "against" this evening', 1),
        ("They meant the game called against for sure", 1),
        ("against", 1),
        ("playing ‘with’ for the first time", 2),
        ("playing after", 3),
        ("playing tumble with friends", 4),
        ("playing play island on a timer", 5),
    ],
)
def test_quoted_explicit_and_ordinary_catalog_titles_still_bind(catalog, text, expected):
    assert catalog.match(text) == [expected]


def test_replay_titles_and_current_snapshot_are_separate():
    from funatlas.studio.names import Names

    sample = {101: SimpleNamespace(title="AGAINST")}
    query = "A player recalls playing against the timer."
    assert Names(sample, {}, broad=True).match(query) == [101]
    assert SnapshotNames(sample, {}, broad=True).match(query) == []
    assert SnapshotNames(sample, {}, broad=True).match("I was playing AGAINST with a friend") == [
        101
    ]
