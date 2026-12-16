"""Check independent reader summaries and all-or-nothing privacy rules."""

import pytest

from .readers import concordance, difference_scale, phrases, safe_note


@pytest.mark.parametrize(
    "note",
    [
        "name and summary",
        "username",
        "quoted 'sequence'",
        "Token missing",
        "a@b",
        "person12",
        "Unexpected Name",
        "/folder",
        "a.example",
        "native quote phrase",
        "Identifier",
        "title words",
        "Use\nmultiple lines",
    ],
)
def test_note_filter_discards_quotes_names_and_identifiers(note):
    assert not safe_note(
        note, "Possible Identifier here", ("title", "words"), phrases("a native quote phrase", 3)
    )


def test_note_filter_keeps_clear_generic_reasons():
    assert safe_note("The condition is omitted.", "unrelated sample", ("demo",), set())


def test_agreement_uses_same_item_within_readers():
    result = concordance([(1, 1), (1, 1), (1, 0), (0, 0)])
    assert result["agree"] == 3 and result["agreement"] == 0.75
    assert result["primary_only"] == 1 and result["secondary_only"] == 0
    assert result["kappa"] == 0.5
    assert concordance([(0, 0), (0, 0)])["kappa"] is None


def test_paired_interval_depends_on_discordant_pairs():
    narrow = difference_scale(dict(n=50, case_only=2, control_only=2))
    wide = difference_scale(dict(n=50, case_only=15, control_only=15))
    assert wide[0] < narrow[0] < 0 < narrow[1] < wide[1]
    with pytest.raises(ValueError):
        difference_scale(dict(n=50, case_only=33, control_only=32))


def test_post_hoc_depth_follows_the_unresolved_game_only():
    from .panel import CONTROL, order
    from .readers import depth_readings
    from .test_panel import item

    case, control = item(1), item(2, app=2, outcome=CONTROL)
    readings = {order("id", case.key)[0][:16]: (1, 1, 1)}
    rows = depth_readings([(case, control)], {1: 0, 2: 10}, readings, readings)
    assert {r["subset"] for r in rows} == {"all", "light", "topic"}
    assert all(r["prior_documents"] == "zero" and r["both_yes"] == 1 for r in rows)
