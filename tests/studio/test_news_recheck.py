"""Exercise binding and publication with synthetic receipts and no private source data."""

from collections import Counter

import pytest

from funatlas.studio.fieldwork import Observation
from research.data_recovery import news_census
from research.data_recovery import news_recheck_draw as draw
from research.data_recovery import news_recheck_release as release
from research.data_recovery.receipts import canonical, digest
from tests.studio.test_news_edition import sample

YES = (1, 1, 1)


def synthetic():
    frozen, _, _, state = sample()
    event = Observation.model_validate(frozen["evidence"])
    prior = draw.prior_id("development", event.note.key)
    uid = draw.identifier(prior)
    initial = dict(
        id=frozen["id"],
        outcome="review-schema",
        proposal="1",
        route="retain",
        a_support="-",
    )
    grades = dict.fromkeys(news_census.FIELDS[-6:], "1")
    previous = dict(grades, id=prior, outcome="supported")
    reading = dict(grades, id=uid)
    receipt = {k: v for k, v in frozen.items() if k != "reading"}
    receipt.update(id=uid, original="1" * 64, capture="2" * 64)
    first, repair = release.model_records(event, receipt, "retain")
    receipt.update(first_result=digest(canonical(first)), repair_result=digest(canonical(repair)))
    mask = dict(
        id=uid,
        prior=prior,
        initial=frozen["id"],
        part="development",
        unclear="0",
        claim=draw.claim_key(event.note.statement),
        binding=digest(canonical([receipt, previous])),
    )
    return receipt, (mask, previous, initial), reading, state


def test_four_readers_authorize_only_the_original_evidence():
    receipt, entry, reading, state = synthetic()
    event = release.validate(receipt, entry, reading, state)
    assert event.model_dump(mode="json") == receipt["evidence"]
    assert not state.high_water and not state.pack.changes
    for key in (*release.REQUESTS, "capture", "first_result", "repair_result"):
        with pytest.raises(ValueError):
            release.validate(dict(receipt, **{key: "0" * 64}), entry, reading, state)


@pytest.mark.parametrize(
    "attack",
    [
        "prior-negative",
        "second-negative",
        "truncated",
        "graded",
        "wrong-cohort",
        "route",
        "claim",
        "date",
        "caveat",
        "prior",
        "proof",
        "duplicate-cue",
        "request",
        "reuse",
        "unexpected",
        "source",
        "actor",
        "game",
        "precision",
    ],
)
def test_rejected_even_after_partial_resealing(attack):
    receipt, entry, reading, state = synthetic()
    mask, previous, initial = entry
    evidence = receipt["evidence"]
    note = evidence["note"]
    if attack == "prior-negative":
        previous["b_fields"] = "0"
    elif attack == "second-negative":
        reading["a_useful"] = "0"
    elif attack == "truncated":
        initial["outcome"] = "review-truncated"
    elif attack == "graded":
        initial["a_support"] = "1"
    elif attack == "wrong-cohort":
        mask["part"] = "confirmation"
    elif attack == "route":
        initial["route"] = "defer"
    elif attack == "claim":
        note["statement"] = evidence["transition"]["effect"] = note["statement"].replace(
            "wool", "salt"
        )
        mask["claim"] = draw.claim_key(note["statement"])
    elif attack == "date":
        evidence["source"]["created"] += 86400
    elif attack == "caveat":
        note["limit"] = "Unrestricted claim with no caveat."
    elif attack == "prior":
        evidence["transition"]["prior"] = "inferred"
    elif attack == "proof":
        receipt["proof"][0]["end"] += 1
    elif attack == "duplicate-cue":
        receipt["proof"][1] = receipt["proof"][0]
    elif attack == "request":
        receipt["original"] = "0" * 64
    elif attack == "reuse":
        receipt["final_request"] = receipt["original"]
    elif attack == "unexpected":
        receipt["extra"] = 0
    elif attack == "source":
        evidence["source"]["language"] = "english"
    elif attack == "actor":
        note["kind"] = "reaction"
    elif attack == "game":
        evidence["app"] = "12"
    else:
        note["span"]["end"] = float(note["span"]["end"])
    mask["binding"] = digest(canonical([receipt, previous]))
    with pytest.raises(ValueError):
        release.validate(receipt, entry, reading, state)


def test_prior_disagreements_controls_and_subject_checks_are_permanent():
    approved = draw.public()
    votes = {k: (YES, YES) for k in approved}
    signatures = {
        f"{p}-{r}": digest((p + r).encode()) for p in draw.groups(approved) for r in ("a", "b")
    }
    report, _, grades = release.audit(news_census.table(votes), signatures)
    assert sum(r["eligible"] for r in report["agreement"].values()) == 451
    kept, excluded = release.selection(approved, grades, set())
    assert Counter(excluded.values())["prior-pair"] == 89
    assert len(kept) + len(excluded) == 540
    a, b, c, d, e = kept[:5]
    grades[a]["b_support"] = "0"
    approved[b][0]["unclear"] = "1"
    approved[d][0]["claim"] = approved[c][0]["claim"]
    prior_claim = approved[e][0]["claim"]
    selected, reasons = release.selection(approved, grades, {prior_claim})
    assert a not in selected and reasons[a] == "second-pair"
    assert b not in selected and reasons[b] == "unclear-subject"
    assert c in selected and d not in selected and reasons[d] == "repeated-claim"
    assert e not in selected and reasons[e] == "repeated-claim"
    assert all(reasons[k] == v for k, v in excluded.items())


@pytest.mark.parametrize("attack", ["missing", "duplicate", "vote", "reader", "repeat", "order"])
def test_incomplete_repeated_or_noncanonical_vote_fails(attack):
    approved = draw.public()
    signs = {
        f"{p}-{r}": digest((p + r).encode()) for p in draw.groups(approved) for r in ("a", "b")
    }
    votes = {k: (YES, YES) for k in approved}
    raw = news_census.table(votes)
    if attack == "missing":
        raw = raw.rsplit(b"\n", 2)[0] + b"\n"
    elif attack == "duplicate":
        raw += raw.splitlines(keepends=True)[-1]
    elif attack == "vote":
        raw = raw.replace(b"\t1", b"\t2", 1)
    elif attack == "reader":
        signs.popitem()
    elif attack == "repeat":
        signs["news-recheck-1-b"] = signs["news-recheck-1-a"]
    else:
        lines = raw.splitlines(keepends=True)
        lines[1], lines[2] = lines[2], lines[1]
        raw = b"".join(lines)
    with pytest.raises(ValueError):
        release.audit(raw, signs)
