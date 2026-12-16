"""Synthetic proof of passage and speaker binding in the individual supplement."""

from datetime import UTC, datetime
from types import SimpleNamespace

import pytest

from funatlas.studio import interactions as public
from research.data_recovery import episode_revision, personal_audit
from research.data_recovery import personal_stage as stage
from research.data_recovery.receipts import canonical, digest


@pytest.fixture
def account():
    text = "进入雨季，木桥不能用了，我改走索道。"
    raw = text.encode()
    passage = digest(raw)
    document = digest(b"prelude " + raw)
    doc = dict(
        key=f"g42-r{document[:14]}",
        game="g42",
        channel="review",
        language="schinese",
        created=1730000000,
        updated=1730000000,
        sha256=document,
        nbytes=len(raw) + 8,
        fetched=datetime(2025, 1, 1, tzinfo=UTC),
    )
    key = f"{doc['key']}-{passage[:10]}"
    source = dict(
        key=key,
        source=doc,
        app=42,
        sample="zh-up",
        genre="management",
        passage=text,
        span=dict(start=8, end=8 + len(raw), sha256=passage),
    )
    ref = dict(
        cohort="candidate",
        route="retain",
        item=key,
        app=42,
        document=document,
        span=passage,
        language="schinese",
        sample="zh-up",
        genre="management",
    )
    draft = dict(
        statement="One player took the cable car when the footbridge closed for the rainy season.",
        condition="when the footbridge closed for the rainy season",
        response="took the cable car",
        source_action="我改走索道",
        source_trigger="进入雨季，木桥不能用了",
        mechanic="seasonal bridge closures",
    )
    result = episode_revision.parse(text, canonical(draft).decode())
    result.update(key=key, request="1" * 64, review="2" * 64, topic="position", outcome="supported")
    uid = personal_audit.mask("coverage", key)
    binding = personal_audit.binding(
        key,
        42,
        document,
        passage,
        result["proposal"],
        result["topic"],
        result["request"],
        result["review"],
    )
    entry, line = stage.convert(uid, ref, result, source)
    return entry, line, {uid: dict(binding=binding)}, (uid, ref, result, source)


def test_consistent_binding_keeps_two_phrases_in_one_note_and_no_source_body(account):
    entry, line, readings, _ = account
    output = stage.export("coverage", [entry], [line], readings)
    link = public.Link.model_validate(output[line["key"]]["link"])
    record = entry.observation
    assert entry.grade == "paired" and record.note.experience.stance == "unassessed"
    assert (
        link.type == "behavior"
        and record.note.statement[slice(*link.result)] == "took the cable car"
    )
    assert "进入雨季".encode() not in canonical(entry.model_dump(mode="json"))
    for change in (
        dict(mask="a" * 16),
        dict(request="4" * 64),
        dict(review="3" * 64),
        dict(key="elsewhere"),
    ):
        with pytest.raises(ValueError):
            stage.check_entry("coverage", entry, line | change, readings)
    with pytest.raises(ValueError):
        stage.export("coverage", [entry], [line], {})


def test_changing_agency_or_topic_cannot_reuse_votes(account):
    entry, line, readings, _ = account
    record = entry.observation
    exp = record.note.experience
    for change in (
        dict(topics=["tempo"]),
        dict(experience=exp.model_copy(update=dict(stance="positive"))),
        dict(experience=exp.model_copy(update=dict(condition=exp.response))),
    ):
        note = record.note.model_copy(update=change)
        edited = entry.model_copy(
            update=dict(observation=record.model_copy(update=dict(note=note)))
        )
        with pytest.raises(ValueError):
            stage.check_entry("coverage", edited, line, readings)


def test_changed_source_and_duplicate_witness_rejected(account):
    *_, (uid, ref, result, source) = account
    for change in (dict(route="prioritize"), dict(document="1" * 64), dict(language="english")):
        with pytest.raises(ValueError):
            stage.convert(uid, ref | change, result, source)
    with pytest.raises(ValueError):
        stage.convert(uid, ref, result | dict(anchors=[result["anchors"][0]] * 2), source)


def test_bundle_cannot_replace_preexisting_action_with_game_effect(account):
    entry, line, readings, _ = account
    key = line["key"]
    row = entry.observation
    pack = SimpleNamespace(
        notes={key: row.note},
        sources={row.source.key: row.source},
        apps={key: 42},
        games={42: SimpleNamespace(app_id=42, key="g42")},
        screening={key: entry.screening},
        topics={"position": None},
        plan=SimpleNamespace(languages=["schinese"], cutoff=row.source.fetched),
    )
    link = public.Link.model_validate(stage.check_entry("coverage", entry, line, readings)["link"])
    assert public.bind(pack, key, link).key == key
    for change in (
        dict(type="system"),
        dict(type="feeling"),
        dict(result=link.cue, cue=link.result),
    ):
        with pytest.raises(ValueError, match="disagree"):
            public.bind(pack, key, link.model_copy(update=change))
