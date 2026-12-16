"""Synthetic dated changes keep the version boundary, anchors and provider checks intact."""

import json
from datetime import UTC, datetime
from types import SimpleNamespace

import pytest

from funatlas.studio.sources import Source, Span
from research.data_recovery import news_changes as changes
from research.data_recovery import news_screen
from research.data_recovery.receipts import digest
from research.data_recovery.transport import Unresolved
from scripts.studio.field.selection import Fragment

TEXT = (
    "The total number of pockets for carrying keys was increased from 2 to 4 during night shifts."
)
PROPOSAL = dict(
    topic="economy",
    phase="play",
    operator="cap",
    statement="The update raised key capacity during night shifts from 2 to 4.",
    subject_cue="carrying keys",
    change_cue="increased from 2 to 4",
)
POSITIVE = {k: "yes" for k in changes.CRITERIA}


def example():
    body = TEXT.encode()
    sha = digest(body)
    dt = datetime(2026, 1, 4, tzinfo=UTC)
    source = Source(
        key=f"g78-n{sha[:14]}",
        game="g78",
        channel="announcement",
        language="unknown",
        created=int(dt.timestamp()),
        gid="723",
        sha256=sha,
        nbytes=len(body),
        fetched=dt,
    )
    return Fragment(
        source,
        Span(start=0, end=len(body), sha256=sha),
        TEXT,
        "patch",
        1,
        "Clock Hostel",
        "Update 2.1",
    )


def screen(item, route="prioritize"):
    return dict(key=item.key, request=digest(news_screen.request(item.text)), route=route)


class Cache:
    def __init__(self, values):
        self.values = iter(values)
        self.stages = []

    def get(self, stage, body):
        self.stages.append(stage)
        packet = next(self.values)
        if packet == "hold":
            raise Unresolved(stage, "e" * 64, "unsettled")
        return SimpleNamespace(
            input_sha256=digest(stage.encode()), content=json.dumps(packet), finish="stop"
        )


def test_screening_has_no_title_and_flash_has_no_screening_hints():
    item = example()
    data = json.loads(news_screen.request(TEXT))
    assert data["input"] == TEXT
    assert set(data) == {"input", "model", "questions"}
    proposal = changes.Change.model_validate(
        {k: PROPOSAL[k] for k in ("statement", "operator", "phase", "topic")}
    )
    for card in (None, proposal):
        body = changes.request(item, card)
        supplied = json.loads(body["messages"][1]["content"])
        assert set(supplied) == (
            {"title", "headline", "passage"} | ({"proposal"} if card else set())
        )
        assert supplied["passage"] == TEXT


@pytest.mark.parametrize("field", changes.CRITERIA)
def test_any_unsupported_detail_prevents_release(field):
    item = example()
    result = changes.assess(
        Cache([PROPOSAL, dict(POSITIVE, **{field: "unclear"})]), item, screen(item)
    )
    assert result["outcome"] == field
    with pytest.raises(ValueError, match="Missing"):
        changes.observation(dict(key=item.key, prior=None), item, result)


def test_claim_is_linked_to_one_developer_source_and_no_inferred_prior():
    item = example()
    store = Cache([PROPOSAL, POSITIVE])
    result = changes.assess(store, item, screen(item, "retain"))
    assert store.stages == ["news-change", "news-review"]
    assert len(result["proof"]) == 2 and result["outcome"] == "supported"
    row = dict(
        app=78,
        key=item.key,
        prior=None,
        when="Announcement 2026-01-04",
        timing="before listed release",
    )
    value = changes.observation(row, item, result)
    assert value.transition.prior is None and value.note.kind == "change"
    assert "predates" in value.note.limit and value.note.version == row["when"]
    assert value.transition.effect == value.note.statement and value.note.experience is None
    with pytest.raises(ValueError):
        changes.observation(dict(row, prior="old"), item, result)
    with pytest.raises(ValueError):
        changes.observation(dict(row, when="Announcement 2026-01-05"), item, result)


@pytest.mark.parametrize(
    "bad",
    [
        dict(topic="other"),
        dict(phase="invented"),
        dict(operator="granting"),
        dict(extra="unsafe"),
        dict(subject_cue="coffee"),
        dict(subject_cue=PROPOSAL["change_cue"]),
        dict(statement="The update raised key capacity during night shifts to 9."),
        dict(statement=TEXT),
        dict(statement="A patch displays the name x@example.invalid in the title."),
    ],
)
def test_no_claim_with_an_invented_amount_invalid_tags_copied_text_or_unsafe_material(bad):
    assert changes.draft(TEXT, json.dumps({**PROPOSAL, **bad}))[0] is None


def test_holds_and_incomplete_grades_never_advance():
    item = example()
    assert changes.assess(Cache([]), item, screen(item, "blocked"))["outcome"] == "screen-hold"
    assert changes.assess(Cache([PROPOSAL, "hold"]), item, screen(item))["outcome"] == "transport"
    assert changes.assess(Cache([dict(skip=True)]), item, screen(item))["outcome"] == "skip"
    assert changes.review('{"implemented":"yes","implemented":"yes"}') == ("review-schema", {})
    assert changes.review(json.dumps(dict(POSITIVE, extra="yes"))) == ("review-schema", {})
