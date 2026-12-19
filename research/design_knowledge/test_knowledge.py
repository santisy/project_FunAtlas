"""Evidence integrity and abstention. These tests cannot certify a natural-language entailment."""

from copy import deepcopy
from hashlib import sha256
from itertools import combinations

import pytest

from funatlas.studio.sources import Span

from . import audit, casebook, passages


@pytest.fixture(scope="module")
def pack():
    return audit.library()


@pytest.fixture(scope="module")
def book(pack):
    return casebook.build(pack)


def test_strata_and_roles(pack, book):
    counts = audit.census(pack)
    assert counts["records"] == 20114
    assert counts["player_and_rule"] == 184
    assert counts["rule_change_player"] == 63
    assert counts["player_and_change"] == 949
    assert counts["player_change_same_topic"] == 429
    assert counts["player_titles"] == 4584
    draw = audit.sample(audit.strata(pack))
    assert len(draw) == 240
    assert len(book["source_comparison"]) == 14
    assert all(sum(t.values()) == 48 for t in audit.report(pack)["sample"].values())


def test_grades_must_match_the_original_order(pack):
    draw = audit.sample(audit.strata(pack))
    rows = [(key, "O") for key in draw]
    for bad in (rows[:-1], rows[::-1], rows + rows[:1], [(rows[0][0], "X"), *rows[1:]]):
        with pytest.raises(ValueError):
            audit.tabulate(draw, bad)


def test_no_bare_promotions(book):
    for row in book["source_comparison"]:
        assert row["addition"]["anchor"]["key"] == row["id"]
        assert row["addition"]["measured_effect"] is None
    for row in book["decision_examples"]:
        assert row["measured_effect_in_target_game"] is None
        assert row["hypothesis"]["depends_on"] == [v["id"] for v in row["evidence"]]
        assert row["unresolved"]


def test_all_strict_subsets_suspend_synthesis(book):
    for c in book["decision_examples"]:
        keys = c["hypothesis"]["depends_on"]
        record_map = {s["id"]: s for s in c["evidence"]}
        inp = dict(
            id=c["id"],
            title=c["title"],
            question=c["question"],
            sources=keys,
            missing=c["unresolved"],
            distinction=c["hypothesis"]["distinction"],
            hypothesis=c["hypothesis"]["proposal"],
            check=c["hypothesis"]["check"],
        )
        assert casebook.join(inp, record_map) == c
        for size in range(1, len(keys) + 1):
            for lost in combinations(keys, size):
                res = casebook.join(inp, record_map, set(lost))
                assert res["hypothesis"] is res["unresolved"] is None
                assert {f["id"] for f in res["evidence"]} == set(keys) - set(lost)
                assert res["measured_effect_in_target_game"] is None
        for broken in [[*keys, keys[0]], [*keys, "unseen"]]:
            with pytest.raises(ValueError):
                casebook.join({**inp, "sources": broken}, record_map)


def test_withdrawal_reaches_both_views(pack, book):
    key = "g1622400-n4d09dae7cd9205-6ef8fabe31"
    new = casebook.build(pack, {key})
    assert key not in {v["id"] for v in new["source_comparison"]}
    for old, row in zip(book["decision_examples"], new["decision_examples"], strict=True):
        if key in old["hypothesis"]["depends_on"]:
            assert row["withheld"] == [key]
            assert row["hypothesis"] is None
        else:
            assert row == old
    with pytest.raises(ValueError):
        casebook.build(pack, {"made-up-source"})


def test_two_same_title_observations_do_not_become_one_player(book):
    case = next(c for c in book["decision_examples"] if c["id"] == "undo")
    same = [row for row in case["evidence"] if row.get("app") == 1147890]
    assert {s["role"] for s in same} == {"player", "rule"}
    assert len({s["document"] for s in same}) == 2
    assert any(s.get("attribution") for s in same)
    assert "different dates" in case["unresolved"]


@pytest.mark.parametrize(
    "delta",
    [
        {"role": "player"},
        {"role": "success"},
        {"measured_effect": True},
        {"url": "file:///tmp/sample"},
        {"limit": ""},
    ],
)
def test_links_do_not_supply_unscoped_facts(book, delta):
    base = deepcopy(book["decision_examples"][0]["evidence"][0])
    with pytest.raises(ValueError):
        casebook.external([{**base, **delta}])


def test_digest_boundary_across_multibyte_text():
    raw = "π • left. Input. Right 🧭".encode()
    a, b = raw.index(b"Input"), raw.index(b" Right")
    span = Span(start=a, end=b, sha256=sha256(raw[a:b]).hexdigest())
    evidence = dict(
        start=a,
        end=len(raw),
        intro_end=a,
        intro_sha256=sha256(raw[:a]).hexdigest(),
        sha256=sha256(raw[a:]).hexdigest(),
    )
    passages.verify_extent(raw, span, evidence)
    # The original sentence survives both errors. Evidence beyond it must still be checked.
    for changed in [b"!" + raw[1:], raw[:-1] + b"!"]:
        assert span.check(changed)
        with pytest.raises(ValueError):
            passages.verify_extent(changed, span, evidence)


def test_unconfirmed_motive_and_test_scope(pack, book):
    rows = passages.grade(pack)
    selected = {r["title"]: r["addition"] for r in book["source_comparison"]}
    assert "public test" in selected["Monster Train"]["scope"]
    assert "prototype" in selected["Cook Serve Forever"]["scope"]
    assert "box must be empty" in selected["Factory Outlet Simulator"]["claim"]
    assert selected["Coffee Shop Tycoon"]["role"] == "previous"
    assert not any(
        r["role"] == "rationale" and rows[r["anchor"]["key"]][2] == "na" for r in selected.values()
    )
    assert sum(loc in {"span", "context"} for _, loc, *_ in rows.values()) == 12
    assert sum(ret == "omitted" for _, _, ret, _ in rows.values()) == 9
