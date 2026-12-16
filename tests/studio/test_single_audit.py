"""Single-screen review decisions stay attributable to the frozen population and both readers."""

from copy import deepcopy
from datetime import UTC, datetime

import pytest

from funatlas.studio.sources import Source, Span
from research.data_recovery import (
    entailment,
    public_edition,
)
from research.data_recovery import single_audit as audit
from research.data_recovery import single_stage as stage
from research.data_recovery.receipts import digest

YES = (1, 1, 1, 1, 1)
NO = (0, 1, 1, 0, 0)
LABEL = (1, 1, 0, 1, 0)


def population(n=850):
    return {f"{i:016x}": dict(group="passed" if i < n else "held") for i in range(n + 140)}


def graded(n=850, n_bad=40, n_fields=20):
    all_rows = population(n)
    selection = audit.selection("depth", all_rows)
    votes = {}
    for panel in selection.values():
        for uid in panel:
            secondary = YES
            if all_rows[uid]["group"] == "passed":
                if n_bad:
                    n_bad -= 1
                    secondary = NO
                elif n_fields:
                    n_fields -= 1
                    secondary = LABEL
            votes[uid] = (YES, secondary)
    return all_rows, votes


def test_reproducible_sample_includes_failed_cases_no_replacements():
    rows, votes = graded()
    draw = audit.selection("depth", rows)
    assert [len(ids) for ids in draw.values()] == [240, 240]
    assert draw == audit.selection("depth", dict(reversed(list(rows.items()))))
    assert draw != audit.selection("tail", rows)
    result = audit.score("depth", rows, votes)
    assert result["qualified"] and result["potential"] == 850
    assert result["paired"] == 340 and result["unsampled"] == 450 and result["withheld"] == 60
    assert result["groups"]["held"]["all_three"]["n"] == 80
    votes.pop(next(iter(votes)))
    with pytest.raises(ValueError, match="vote"):
        audit.score("depth", rows, votes)


@pytest.mark.parametrize("count,unsupported,fields", [(810, 41, 0), (810, 39, 22), (159, 0, 0)])
def test_any_failed_requirement_prevents_unsampled_release(count, unsupported, fields):
    rows, votes = graded(count, unsupported, fields)
    result = audit.score("depth", rows, votes)
    assert not result["qualified"] and not result["unsampled"]
    assert result["paired"] == min(count, 400) - unsupported - fields


def source_row():
    text = "The return ferry is free on Saturdays if you have booked the outward journey."
    data = text.encode()
    sha = digest(data)
    dt = datetime(2026, 1, 12, tzinfo=UTC)
    src = Source(
        key=f"g12-r{sha[:14]}",
        game="g12",
        channel="review",
        language="english",
        created=int(dt.timestamp()),
        updated=int(dt.timestamp()),
        sha256=sha,
        nbytes=len(data),
        fetched=dt,
        recommended=True,
        early_access=False,
    )
    span = Span(start=0, end=len(data), sha256=sha)
    key = src.key + "-" + sha[:10]
    row = dict(
        key=key,
        passage=text,
        app=12,
        genre="management",
        sample="en-up",
        source=src.model_dump(mode="json"),
        span=span.model_dump(mode="json"),
    )
    ref = dict(
        cohort="candidate",
        item=key,
        request="0" * 64,
        route="prioritize",
        pool="fresh",
        app=12,
        document=sha,
        language="english",
        genre=row["genre"],
        sample=row["sample"],
    )
    card = dict(
        statement="One player says that booking an outbound trip makes the Saturday return ferry free.",
        mode="rule",
        mechanic="return ferry fare",
        topics=["economy"],
        condition=None,
        response=None,
    )
    proof = []
    for word in (b"return ferry", b"free on Saturdays"):
        offset = data.index(word)
        proof.append(dict(start=offset, end=offset + len(word), sha256=digest(word)))
    result = dict(
        key=key,
        request="1" * 64,
        screen=ref["request"],
        proof=proof,
        checked=card,
        proposal=card,
        final_request="2" * 64,
        outcome="supported",
        reread=dict(decision="ok", request="3" * 64, mode="rule", topics=["economy"]),
        scope=dict(
            verdict="ok", checks=dict.fromkeys(entailment.CRITERIA, "yes"), request="4" * 64
        ),
    )
    return ref, result, row


def test_masked_receipt_seals_source_and_every_stage(monkeypatch):
    ref, result, source = source_row()
    monkeypatch.setattr(audit, "resolve", lambda r: source)
    entry = dict(zip(audit.HEAD, audit.attribute("depth", ref, result), strict=True))
    item, screening, line = stage.convert("depth", ref, result, True, source)
    metadata = dict(zip(stage.FIELDS, line, strict=True))
    assert "classification" not in metadata
    public_edition.binding(
        "depth", item.note.key, metadata, (YES, YES), individual=False, primary=True
    )
    fingerprint = public_edition.observation(item, screening, metadata)
    assert fingerprint == entry["card"]
    stage.verify_entry(item, metadata, entry, fingerprint)
    for name in stage.FIELDS[6:]:
        with pytest.raises(ValueError, match="Modified"):
            stage.verify_entry(item, dict(metadata, **{name: "f" * 64}), entry, fingerprint)
    bad = item.model_copy(update={"app": 13})
    with pytest.raises(ValueError, match="Modified"):
        stage.verify_entry(bad, metadata, entry, fingerprint)
    with pytest.raises(ValueError, match="receipt type"):
        public_edition.binding(
            "depth",
            item.note.key,
            dict(metadata, classification="5" * 64),
            (YES, YES),
            individual=False,
            primary=True,
        )
    with pytest.raises(ValueError, match="disagreement"):
        public_edition.binding(
            "depth", item.note.key, metadata, (YES, LABEL), individual=False, primary=True
        )


def test_control_or_malformed_anchors_cannot_enter_the_new_stage():
    ref, result, source = source_row()
    bad = deepcopy(result)
    bad["proof"][1]["start"] -= 1
    with pytest.raises(ValueError, match="anchors"):
        stage.convert("depth", ref, bad, True, source)
    with pytest.raises(ValueError, match="population"):
        stage.convert("depth", dict(ref, route="retain"), result, True, source)
    with pytest.raises(ValueError, match="Unbound"):
        stage.convert("depth", dict(ref, language="schinese"), result, True, source)


def test_incomplete_aggregate_never_creates_review_packets(monkeypatch):
    from research.data_recovery import single_replay

    monkeypatch.setattr(single_replay, "run", lambda *a, **k: ({}, {"ready": False}))
    monkeypatch.setattr(audit, "draw", lambda *a, **k: pytest.fail("Revealed unfinished data"))
    with pytest.raises(ValueError, match="Unsettled"):
        audit.run("depth", packet=True, write=True)
