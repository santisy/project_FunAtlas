"""The faster facet scan must reproduce the original search and every indexed body."""

import re

import pytest

from funatlas.studio import mechanics
from funatlas.studio.indexing import material
from funatlas.studio.service import select_pack


def reference(text):
    return frozenset(k for k, p in mechanics.FACETS.items() if re.search(p, text, re.I))


def test_ascii_fast_path_pattern_assumptions():
    # Lowercasing and combining expressions requires lowercase literals, no
    # captures or inline flag changes, and no escaped character codes.
    for pattern in mechanics.FACETS.values():
        assert pattern.isascii() and pattern == pattern.lower()
        assert not re.compile(pattern).groups
        assert not re.search(r"\(\?(?!:)|\\(?![bw])", pattern)


@pytest.mark.parametrize(
    "text",
    [
        "",
        "NO MATCH.",
        "Initial ENERGY refund hand, every copy",
        "OPENING opportunities re-roll CARDs order of play!",
        "PAY BACK_1? REFUND! Undo. Preview: +3 POINTS.",
        "skip waiting guests, noodleS, a slot, a REPLAY",
        "hand\nstart",
        "energy_2 1energy energy3 overenergy",
        "energyÅ energy\u754c",
        "İNİTİAL HAND, locK, ſcoring, fıxed",
        "Café — energy / reroll",
        "z" * 30_000 + " -- MANA",
        "opening reroll hand " * 1_000,
        "no feedback, energy " * 2_000,
    ],
)
def test_facets_match_case_insensitive_reference(text):
    assert mechanics.facets(text) == reference(text)


def test_all_labels_can_coexist_even_inside_a_longer_match():
    # "First ... hand" encloses matches for both the resource and shop labels.
    text = (
        "First ENERGY re-roll hand. Always refund. Undo, skip, wait for noodles. "
        "Preview the order of scoring on the grid. Replay."
    )
    assert reference(text) == mechanics.facets(text) == frozenset(mechanics.FACETS)


def test_ascii_word_boundaries_and_phrase_windows():
    for code in range(128):
        for text in (chr(code) + "ENERGY", "MANA" + chr(code)):
            assert mechanics.facets(text) == reference(text)
    for left, right, limit in [("OPEN", "Hand", 36), ("HAND", "Start", 22)]:
        for width in [limit - 1, limit, limit + 1]:
            text = left + "." * width + right
            assert ("opening hand" in mechanics.facets(text)) == (width <= limit)


@pytest.mark.parametrize("invalid", [None, 42, b"energy"])
def test_facets_preserve_invalid_input_errors(invalid):
    with pytest.raises(TypeError) as expected:
        reference(invalid)
    with pytest.raises(TypeError) as received:
        mechanics.facets(invalid)
    assert received.value.args == expected.value.args


@pytest.mark.parametrize("options", [{}, {"current": True}, {"expanded": True}])
def test_all_edition_projections_match_reference(monkeypatch, options):
    monkeypatch.delenv("FUNATLAS_UPDATE", raising=False)
    pack = select_pack(**options)

    def projection():
        return [(row.key, row.text, row.body_hash) for row in material(pack)]

    actual = projection()
    monkeypatch.setattr(mechanics, "facets", reference)
    assert projection() == actual
