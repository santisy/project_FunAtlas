"""Recompute masked decisions independently of private source text or a provider."""

from copy import deepcopy

import pytest

from research.data_recovery import news_assessment as study
from research.data_recovery import news_draw, public_audit

YES = (1, 1, 1, 1, 1)
NO = (1, 1, 0, 1, 0)


def cohort(part, size=230, disputed=1):
    results = [
        dict(
            key=f"key-{i}",
            route="prioritize",
            proposal={"topic": "draw"},
            screen="a" * 64,
            request="b" * 64,
            final_request="c" * 64,
            proof=[],
            outcome="supported" if i < size else "limits",
        )
        for i in range(size + 50)
    ]
    choices = {news_draw.identifier(part, r["key"]): r["outcome"] == "supported" for r in results}
    draw = news_draw.groups(part, choices)
    votes = {}
    for packet in draw.values():
        for uid in packet:
            if choices[uid] and disputed:
                votes[uid] = (YES, NO)
                disputed -= 1
            else:
                votes[uid] = (YES, YES)
    tab = study.table(part, results, votes, {r["key"]: {} for r in results})
    return public_audit.parse_table(tab, study.FIELDS)


@pytest.mark.parametrize("part,checks", [("pilot", 229), ("confirmation", 199)])
def test_every_known_negative_and_every_held_proposal_is_withheld(part, checks):
    rows = cohort(part)
    _, votes, report = study.assess(part, rows)
    assert report["qualified"]
    truth = set(study.eligible(part, rows, votes, qualified=True, prior=False))
    assert len(truth) == checks
    qualified = study.eligible(part, rows, votes, qualified=True, prior=True)
    assert len(qualified) == 229
    assert all(rows[k]["outcome"] == "supported" for k in qualified)
    for k in qualified.keys() - truth:
        assert k not in votes and qualified[k] == "unsampled"


def test_insufficient_field_grade_allows_direct_review_only():
    rows = cohort("confirmation", disputed=31)
    _, votes, report = study.assess("confirmation", rows)
    assert not report["qualified"]
    admitted = study.eligible("confirmation", rows, votes, qualified=False, prior=True)
    assert len(admitted) == 169 and set(admitted.values()) == {"paired"}


def test_cohort_too_small_and_registration_cannot_be_changed():
    rows = cohort("pilot", size=60, disputed=0)
    assert not study.assess("pilot", rows)[2]["qualified"]
    uid = next(iter(rows))
    for attr, val in [
        ("binding", "-"),
        ("id", "wrong"),
        ("proposal", "0"),
        ("a_fields", "2"),
        ("route", "blocked"),
    ]:
        wrong = deepcopy(rows)
        wrong[uid][attr] = val
        with pytest.raises(ValueError):
            study.assess("pilot", wrong)


def test_missing_held_rating_is_fatal():
    rows = cohort("confirmation")
    control = next(v for v in rows.values() if v["outcome"] == "limits" and v["a_support"] == "1")
    for key in study.FIELDS[-6:]:
        control[key] = "-"
    with pytest.raises(ValueError, match="draw"):
        study.assess("confirmation", rows)
