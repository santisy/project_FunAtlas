"""Check that archived updates cannot change source, version, attribution or update clocks."""

from copy import deepcopy
from dataclasses import replace
from datetime import UTC, datetime
from types import SimpleNamespace

import pytest

from funatlas.studio.pack import Pack
from funatlas.studio.sources import Game, Plan, Source, Span
from funatlas.studio.updates import State
from research.data_recovery import news_assessment, news_changes, news_draw, news_edition
from research.data_recovery.grounding import checked_cues
from research.data_recovery.receipts import digest
from scripts.studio.field.selection import Fragment


def sample():
    cutoff = datetime(2026, 1, 20, tzinfo=UTC)
    created = datetime(2026, 1, 4, tzinfo=UTC)
    narrative = "The crossing fee for wool shipments has decreased from 4 tokens to 2."
    raw = narrative.encode()
    key = digest(raw)
    source = Source(
        key=f"g12-n{key[:14]}",
        game="g12",
        channel="announcement",
        language="unknown",
        created=int(created.timestamp()),
        gid="100021",
        sha256=key,
        nbytes=len(raw),
        fetched=cutoff,
    )
    title = "River Fare"
    x = Fragment(
        source, Span(start=0, end=len(raw), sha256=key), narrative, "patch", 1, title, "Changes"
    )
    game = Game(key="g12", app_id=12, name=title, alias=title, news_before=cutoff.date())
    plan = Plan(
        pack="deckbuilding-v04",
        cutoff=cutoff,
        languages=["english"],
        reviews_per_language=1,
        announcements_per_game=1,
        games=[game],
    )
    pack = Pack(
        revision="f" * 64,
        plan=plan,
        games={12: game},
        topics={"economy": None},
        facets={},
        catalog={
            12: SimpleNamespace(
                title=title, release=int(cutoff.timestamp()), status="released", sha256="8" * 64
            )
        },
        fetched={},
        sources={},
        notes={},
        changes={},
        proposals={},
        studies={},
        apps={},
        candidates={},
        anchors={},
    )
    record = dict(
        key=x.key,
        route="retain",
        screen="a" * 64,
        request="b" * 64,
        final_request="d" * 64,
        proposal=dict(
            topic="economy",
            phase="play",
            operator="price",
            statement="Carrying wool across the river cost 2 tokens instead of 4.",
        ),
        proof=checked_cues(narrative, ["ok", "wool shipments", "decreased from 4 tokens to 2"])[1],
        outcome="supported",
        grades={k: "yes" for k in news_changes.CRITERIA},
    )
    row = news_changes.observation(
        dict(
            key=x.key,
            app=12,
            when="Announcement 2026-01-04",
            prior=None,
            timing="before listed release",
        ),
        x,
        record,
    )
    uid = news_draw.identifier("pilot", x.key)
    issued = {uid: "paired"}
    receipt = news_edition.receipt("pilot", row, record, issued)
    outcomes = {
        uid: dict(
            route=record["route"],
            outcome="supported",
            binding=news_assessment.binding("pilot", record, receipt["evidence"]),
        )
    }
    return receipt, issued, outcomes, State(pack, pack.revision, cutoff, {})


def test_replay_does_not_advance_a_cursor_or_write_through_to_parent():
    record, issued, outcomes, state = sample()
    event = news_edition.validate("pilot", record, issued, outcomes, state.pack)
    result = news_edition.attach(state, [event], "a" * 64)
    assert not state.pack.notes and not state.pack.anchors and not state.pack.changes
    assert event.note.key in result.pack.changes and result.pack.anchors == {12: [event.note.key]}
    assert not result.high_water and result.original_cutoff == state.original_cutoff
    assert result.pack.sources[event.source.key].gid == "100021"
    with pytest.raises(ValueError, match="Repeated"):
        news_edition.attach(result, [event], "b" * 64)
    with pytest.raises(ValueError, match="pinned"):
        news_edition.attach(
            replace(state, high_water={(12, "announcement"): state.original_cutoff}),
            [event],
            "b" * 64,
        )


@pytest.mark.parametrize(
    "attack",
    [
        "swap",
        "clock",
        "actor",
        "previous",
        "proof",
        "receipt",
        "mode",
        "phrase",
        "changed",
        "reading",
        "held",
    ],
)
def test_binding_rejects_mutated_metadata(attack):
    baseline, issued, outcomes, state = sample()
    record = deepcopy(baseline)
    source = record["evidence"]["source"]
    note = record["evidence"]["note"]
    t = record["evidence"]["transition"]
    if attack == "swap":
        source["gid"] = "100031"
    elif attack == "clock":
        source["created"] += 10
    elif attack == "actor":
        note["kind"] = "reaction"
    elif attack == "previous":
        t["prior"] = "unknown"
    elif attack == "proof":
        record["proof"][0]["end"] += 3
    elif attack == "receipt":
        record["request"] = "0" * 64
    elif attack == "mode":
        record["evidence"]["sample"] = "wiki"
    elif attack == "phrase":
        note["statement"] = t["effect"] = note["statement"].replace("wool", "bread")
    elif attack == "changed":
        note["limit"] = news_changes.WARNING
    elif attack == "reading":
        record["reading"] = "unsampled"
    else:
        issued.clear()
    with pytest.raises(ValueError):
        news_edition.validate("pilot", record, issued, outcomes, state.pack)
