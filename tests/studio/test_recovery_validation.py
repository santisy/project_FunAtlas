"""Synthetic examples for source fidelity, masked indexing and precommitted thresholds."""

import json

import pytest

from research.data_recovery import audit_table as audit
from research.data_recovery import blind_index as blind
from research.data_recovery import verified_account as verified
from research.data_recovery.cards import Card
from research.data_recovery.reading import Item

ITEM = Item("private-id", "When I reroute the tram, riders already on board must pay twice.")
CARD = Card(
    statement="One player reports that changing a tram route costs current passengers a second fare.",
    mode="played",
    topics=["economy"],
    mechanic="tram rerouting",
)


def test_hidden_labels_notes_and_keys_do_not_enter_index_prompt():
    original = blind.body(ITEM, CARD)
    alternative = CARD.model_copy(
        update={"topics": ["agency"], "mode": "opinion", "mechanic": "fare change"}
    )
    assert blind.body(ITEM, alternative) == original
    data = json.loads(original)
    assert json.loads(data["input"]) == {"passage": ITEM.passage, "statement": CARD.statement}
    assert ITEM.key not in original.decode()


def answers():
    data = {}
    for k, q in blind.TESTS.items():
        labels = list(q["criteria"])
        p = dict.fromkeys(labels, 0)
        p[labels[0]] = 1
        data[k] = {"type": "choice", "choice": labels[0], "confidence": 1, "probabilities": p}
    return {"answers": data}


@pytest.mark.parametrize(
    "fault",
    [
        "missing",
        "blocked",
        "extra",
        "unknown",
        "tie-error",
        "bool",
        "infinite",
        "confidence",
        "none",
    ],
)
def test_incomplete_or_inconsistent_decisions_never_supply_a_topic(fault):
    data = answers()
    v = data["answers"]["topic"]
    p = v["probabilities"]
    assert blind.unpack(json.dumps(data))["topic"] == p
    match fault:
        case "missing":
            p.pop("loss")
        case "extra":
            p["unknown"] = 0
        case "unknown":
            v["choice"] = "unknown"
        case "blocked":
            data["promptFeedback"] = {"block": True}
        case "tie-error":
            p["loss"] = 0.5
        case "bool":
            p[v["choice"]] = True
        case "infinite":
            p[v["choice"]] = float("inf")
        case "confidence":
            v["confidence"] = 0
        case "none":
            v["probabilities"] = None
    assert blind.unpack(json.dumps(data)) is None


@pytest.mark.parametrize("name", list(verified.MINIMUM))
def test_failing_one_observation_cannot_be_averaged_away(name):
    raw = dict(verified.MINIMUM)
    assert verified.gate(raw) == "review"
    raw[name] -= 0.00001
    assert verified.gate(raw) == "low-" + name
    raw[name] = True
    assert verified.gate(raw) == "no-scores"
    del raw[name]
    assert verified.gate(raw) == "no-scores"


@pytest.mark.parametrize(
    "n,core,all_fields,qualified",
    [(80, 72, 68, True), (79, 79, 79, False), (80, 71, 69, False), (160, 147, 135, False)],
)
def test_precommitted_source_audit_needs_both_thresholds(n, core, all_fields, qualified):
    votes = {
        i: (
            (1, 1, 1, 1, 1),
            (int(i < core), 1, int(i < all_fields), int(i < core), int(i < all_fields)),
        )
        for i in range(n)
    }
    result = audit.by_group(list(votes), votes)
    assert result["all_three"]["both_yes"] == all_fields
    assert audit.test_rule(result) is qualified
    assert audit.interval(0, n)[0] == 0
    assert audit.interval(n, n)[1] == 1
    with pytest.raises(ValueError):
        audit.interval(n + 1, n)
