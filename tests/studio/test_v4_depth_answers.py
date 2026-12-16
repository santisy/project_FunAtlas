"""Public masks, study scope and scoring on synthetic consultations without a provider."""

import asyncio
import json

import pytest

from scripts.studio.field import depth_answers as live
from scripts.studio.field import depth_answers_score as score


def question(label="d01"):
    return dict(id=label, question="How many turns did it take?", key="target-key", app=42)


def example():
    return dict(
        edition="edition-token",
        answer="One player reported three turns in review-key.",
        question=None,
        retrieved=["review-key", "uncited-key"],
        sources=[
            dict(
                key="review-key",
                game="Clockwork",
                app=42,
                statement="One player reported three turns.",
                version=None,
                limit="Unverified build",
            )
        ],
        status="explanation",
    )


def rating(support="direct", grounded="1"):
    return dict(
        pair="1", side="left", support=support, grounded=grounded, reason="Specific count supplied."
    )


def test_pairs_only_send_question_filter_and_reset():
    slots = list(live.requests([question(), question("d02")]))
    assert [r["arm"] for r in slots] == ["base", "update", "update", "base"]
    for r in slots:
        assert r["request"] == dict(
            question=question()["question"], channel="review", new_project=True
        )
    for extra in (
        {"new_project": False},
        {"app": 42},
        {"pins": ["target-key"]},
        {"channel": "players"},
    ):
        spec = slots[0]
        row = dict(spec, failure="invalid", request=spec["request"] | extra)
        with pytest.raises(ValueError, match="Changed question"):
            score.validate_turn(None, spec, row)


def test_panels_keep_missing_side_and_hide_search_and_edition():
    rows = {("d01", "base"): dict(failure="invalid"), ("d01", "update"): dict(response=example())}
    panels, labels = score.mask([question()], rows, "study")
    assert (panels, labels) == score.mask([question()], rows, "study")
    panel = panels[0]
    assert set(panel) == {"question", "left", "right"}
    for token in (
        "d01",
        "target-key",
        "review-key",
        "uncited-key",
        "edition-token",
        "status",
        "app",
    ):
        assert token not in json.dumps(panel)
    for (_, side), (_, arm) in labels.items():
        if arm == "base":
            assert panel[side] is None
        else:
            assert panel[side]["answer"].endswith("[review].")
            assert panel[side]["sources"][0]["limit"] == "Unverified build"


def test_complete_alternative_requires_grounding_and_successful_inspection():
    row = dict(response=example(), inspection="proof")
    hit = score.decision(question(), row, rating())
    assert hit["passed"] and hit["alternative"] and not hit["cited"]
    assert not score.decision(question(), row, rating("partial"))["passed"]
    assert not score.decision(question(), row, rating(grounded="0"))["passed"]
    assert not score.decision(question(), dict(response=example()), rating())["passed"]
    with pytest.raises(ValueError, match="Missing answer rated"):
        score.decision(question(), dict(failure="invalid"), rating())


def test_first_evidence_and_final_citations_remain_distinct():
    body = example()
    body["source_review"] = dict(
        original_keys=["target-key"], original_citations=[], outcome="new_citation"
    )
    result = score.decision(question(), dict(response=body, inspection="proof"), rating())
    assert result["first"] and not result["first_cited"] and not result["selected"]
    assert result["alternative"] and not result["explanation"]
    missing = score.decision(question(), dict(failure="transport"), rating("none", "0"))
    comparison = score.summarize([dict(id="d01", base=missing, update=result)])
    assert comparison["gains"] == ["d01"]
    assert comparison["base"]["failure"] == {"transport": 1}


def test_no_retry_or_sensitive_error_text_after_inspection_failure(monkeypatch):
    calls = []

    async def broken(client, tool, **args):
        calls.append(tool)
        if tool == "consult_design":
            return dict(edition="version", references=[{"key": "review-key"}])
        raise RuntimeError("private exception")

    monkeypatch.setattr(live, "call", broken)
    row = asyncio.run(live.attempt(None, next(live.requests([question()]))))
    assert calls == ["consult_design", "inspect_evidence"]
    assert row["failure"] == "inspection" and "response" in row
    assert "private" not in json.dumps(row)


def test_guard_stops_after_provider_error_and_keeps_both_denominators(tmp_path, monkeypatch):
    from types import SimpleNamespace

    clients, calls = [], []

    def fake_stdio(*, live):
        assert live
        return SimpleNamespace(env={"FUNATLAS_SCHEMA": "parent"})

    async def connect(stack, params):
        clients.append(params.env)
        return len(clients), {}

    async def fail(client, tool, **request):
        calls.append((client, tool))
        raise RuntimeError("unavailable")

    for k in ("FUNATLAS_DAILY_CNY", "FUNATLAS_UPDATE", "FUNATLAS_SCHEMA"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr(live, "stdio", fake_stdio)
    monkeypatch.setattr(live, "connect", connect)
    monkeypatch.setattr(live, "call", fail)
    monkeypatch.setattr(live, "committed_today", lambda _: 0)
    update = tmp_path / "child.json"
    update.touch()
    registration = dict(datasets=["parent", "child"])
    items = [question(), question("d02")]
    path = tmp_path / "turns.jsonl"

    def collect():
        asyncio.run(live.collect(path, items, "seed", registration, "separate", update))

    collect()
    _, *rows = score.lines(path)
    assert clients == [
        {"FUNATLAS_SCHEMA": "parent"},
        {"FUNATLAS_SCHEMA": "separate", "FUNATLAS_UPDATE": str(update)},
    ]
    assert [row["failure"] for row in rows] == ["provider", "stopped", "stopped", "stopped"]
    with pytest.raises(FileExistsError):
        collect()
    assert calls == [(1, "consult_design")]


@pytest.mark.parametrize("tool", ["submit_feedback", "feedback_status", "playtest_report"])
def test_exclude_project_or_playtest_tools(tool):
    info = dict(
        server="FunAtlas",
        version="0.4.0",
        transport="stdio",
        tools=["consult_design", "inspect_evidence"],
    )
    live.check_session(info)
    info["tools"].append(tool)
    with pytest.raises(ValueError, match="private tools"):
        live.check_session(info)
