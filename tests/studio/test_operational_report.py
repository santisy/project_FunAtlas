"""Synthetic proposal checks and public totals for the single-topic audit."""

import json

import pytest

from research.data_recovery.operational_report import (
    AUDIT,
    AUDITS,
    ENDPOINTS,
    PUBLIC,
    READERS,
    RULE,
    SCREEN,
    Item,
    cards,
    digest,
    draw,
    fidelity,
    request_digest,
    specific,
    verify_claim,
)


def example():
    item = Item("x", "I waited for rain, then I planted rice.")
    card, reason, proof = cards.parse(
        item,
        json.dumps(
            dict(
                statement="One player planted rice after the rain arrived.",
                mode="played",
                topics=["tempo"],
                mechanic="planting delay",
                condition="after the rain arrived",
                response="planted rice",
                operation="waited for rain",
                consequence="planted rice",
            )
        ),
    )
    assert reason == "proposed"
    scores = dict(
        play=0.65,
        support=0.62,
        mechanic=0.60,
        mode=0.40,
        tag_tempo=0.25,
        condition=0.70,
        response=0.69,
    )
    row = dict(
        key=item.key,
        screen="test",
        route="retain",
        draft=reason,
        proof=proof,
        request=request_digest(specific.write_request(item)),
        proposal=card.model_dump(),
        independent=dict(key=item.key, request=digest(fidelity.body(item, card)), scores=scores),
    )
    return item, row, card


def test_only_the_exact_scored_topic_and_first_veto_are_allowed():
    item, row, _ = example()
    scores = row["independent"]["scores"]
    scores["tag_tempo"] = 0.24
    row["outcome"] = "low-tag"
    verify_claim(item, row)
    scores["play"] = 0.64
    with pytest.raises(ValueError, match="veto"):
        verify_claim(item, row)
    row["outcome"] = "low-play"
    verify_claim(item, row)
    scores["tag_goals"] = scores.pop("tag_tempo")
    with pytest.raises(ValueError, match="independent"):
        verify_claim(item, row)


def test_reconstruct_proof_critic_and_exact_optional_phrases():
    item, row, card = example()
    row.update(
        final_request=request_digest(specific.check_request(item, card)),
        verdict="supported",
        outcome="supported",
        index={"condition": True, "response": True},
        checked={**row["proposal"], "response": None},
    )
    verify_claim(item, row)
    row["index"]["condition"] = False
    with pytest.raises(ValueError, match="Filtered"):
        verify_claim(item, row)
    row["checked"]["condition"] = None
    verify_claim(item, row)
    row["final_request"] = "wrong"
    with pytest.raises(ValueError, match="Critic"):
        verify_claim(item, row)
    row["proof"][0]["sha256"] = "wrong"
    with pytest.raises(ValueError, match="evidence"):
        verify_claim(item, row)


def test_draw_all_final_cards_and_only_held_proposals():
    rows = {
        "a": {"proposal": {"response": "before"}, "checked": {"response": None}},
        "b": {"proposal": {"response": "held"}},
        "c": {"draft": "skipped"},
    }
    passages = {"a": "first", "b": "second"}
    mapping, packet = draw(rows, passages, {"passed": 1, "held": 1})
    assert {r["key"]: r["group"] for r in mapping} == {"a": "passed", "b": "held"}
    assert {r["passage"]: r["response"] for r in packet} == {"first": None, "second": "held"}
    with pytest.raises(ValueError, match="Incomplete"):
        draw(rows, passages, {"passed": 0, "held": 1})


def test_public_confirmation_results_reconcile():
    data = json.loads((AUDITS / "operational-results.json").read_bytes())
    seal = (AUDITS / "operational.json").read_bytes()
    assert digest(seal) == AUDIT
    assert digest((PUBLIC / "confirm-seal.json").read_bytes()) == SCREEN
    assert data["sha256"] == dict(screen=SCREEN, rule=RULE, audit=AUDIT, readers=READERS)
    stages = data["stages"]
    labels = data["passage_labels"]
    assert sum(stages["draft"].values()) == sum(labels["draft"].values()) == 1080
    assert (
        sum(stages["gate"].values())
        == sum(labels["proposal"].values())
        == stages["draft"]["proposed"]
        == 347
    )
    assert (
        sum(stages["critic"].values())
        == sum(labels["verdict"].values())
        == stages["gate"]["review"]
        == 187
    )
    assert stages["critic"]["supported"] == sum(labels["checked"].values()) == 120
    assert labels["checked"] == {"useful": 119, "uncertain": 1}
    audit = data["audit"]
    for name, n in json.loads(seal)["counts"].items():
        group = audit[name]
        assert set(group["agreement"]) == set(ENDPOINTS)
        for test, stats in group["agreement"].items():
            assert stats["agree"] == stats["both_yes"] + stats["both_no"]
            assert (
                stats["agree"] + stats["primary_only"] + stats["secondary_only"] == n == stats["n"]
            )
            for by in ("outcome", "mode", "passage_label"):
                slices = group["both_yes_by_" + by].values()
                assert sum(part["n"] for part in slices) == n
                assert sum(part[test] for part in slices) == stats["both_yes"]
        conditional = group["fields_given_both_claim"]
        assert conditional["n"] == group["agreement"]["supported_and_useful"]["both_yes"]
        assert conditional["both_yes"] == group["agreement"]["all_three"]["both_yes"]
    assert audit["passed"]["agreement"]["all_three"]["both_yes"] == 83
    assert audit["held"]["agreement"]["all_three"]["both_yes"] == 14
