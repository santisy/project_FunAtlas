"""The publisher and player link index must never manufacture an aligned operation."""

from itertools import product

import pytest

from research.maker_workflows.change_pairs import audit, link


def test_conservative_relation():
    assert link.category("SS") == "strict"
    assert link.category("NN") == "none"
    assert link.category("RR") == "broad"
    for a, b in product("NSR?", repeat=2):
        y = link.category(a + b)
        if "?" in a + b:
            assert y == "unavailable"
        elif (a == "N") != (b == "N"):
            assert y == "split"
        elif a != b:
            assert y == "broad"


def test_deal_without_repeating_title():
    data = {
        "groups": {
            k: dict(players=[f"{k}/{a}" for a in range((3 * k) % 25 + 1)]) for k in range(1, 50)
        }
    }
    facts = {k: {"game": k % 10} for k in data["groups"]}
    parts = list(link.blocks("x", data, "first"))
    assert max(len(p) for _, p in parts) <= 12
    bins = list(link.deal("y", parts, facts, 8, 37))
    for group in bins:
        assert len(group) == len({facts[k]["game"] for k, _ in group}) <= 8
        assert sum(len(values) for _, values in group) <= 37
    assert sorted((k, p) for batch in bins for k, v in batch for p in v) == sorted(
        (k, p) for k, t in data["groups"].items() for p in t["players"]
    )


def test_separate_audit_and_disagreement():
    tags = {"SS": "strict", "RR": "broad", "NS": "split", "NN": "none"}
    predictions = {(k, j): t for k, t in enumerate(tags) for j in range(120)}
    facts = {k: dict(game=k) for k in range(4)}
    memberships = {t: tags[x] for t, x in predictions.items()}
    assert audit.quality(predictions, memberships, predictions, facts)["recommendation"]
    altered = {t: ("RS" if t[0] == 0 and t[1] < 13 else x) for t, x in predictions.items()}
    assert not audit.quality(predictions, memberships, altered, facts)["recommendation"]
    memberships[0, 0] = "split"
    with pytest.raises(ValueError):
        audit.quality(predictions, memberships, altered, facts)
