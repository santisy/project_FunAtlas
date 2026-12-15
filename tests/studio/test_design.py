"""Protocol checks use a scripted transport. Only the opt-in evaluation measures model behavior."""

import asyncio
import json
import sqlite3
from collections import deque
from contextlib import closing
from datetime import UTC, datetime

import httpx
import pytest
from mcp import Client

from funatlas.flash import MODEL, Completion, Usage, payload, request_digest
from funatlas.studio.billing import FINGERPRINT, charged, reserved
from funatlas.studio.design_mcp import server
from funatlas.studio.design_model import DesignModel
from funatlas.studio.design_search import Search, sources
from funatlas.studio.desk import dispatch
from funatlas.studio.engine import Plan, Prior, Request, _calculate, advise
from funatlas.studio.mcp import TOOLS
from scripts.studio import arena_site, workbench

KEY = "spire-en11-2"
PLAN = {"searches": ["player story card combinations"], "memory": "A narrative deckbuilder."}
REPLY = {"status": "explanation", "answer": "Check the story before adding more combos."}


def reply(body, content):
    return Completion(
        input_sha256=request_digest(body),
        requested_at=datetime.now(UTC),
        model=MODEL,
        fingerprint=FINGERPRINT,
        ms=1,
        finish="stop",
        usage=Usage(prompt_tokens=4, completion_tokens=5, prompt_cache_hit_tokens=1),
        content=json.dumps(content),
    )


class Script:
    def __init__(self, *data):
        self.responses = deque(data)
        self.calls = []

    def __call__(self, stage, body):
        self.calls.append((stage, json.loads(body["messages"][1]["content"])))
        return reply(body, self.responses.popleft())


@pytest.mark.db
def test_search_does_not_index_fixed_plans(library, monkeypatch):
    from funatlas.studio import retrieval

    monkeypatch.setattr(retrieval, "cues", lambda *a: pytest.fail("Study router used"))
    rows = sources(library, Search(query="card story", kind="report"))
    assert all(r.kind == "report" and r.key in library.pack.apps for r in rows)
    assert not set(library.pack.studies).intersection(r.key for r in rows)
    selected = sources(library, Search(query="unmatched-xyz"), pins=[KEY])
    assert selected[0].key == KEY
    with pytest.raises(ValueError):
        sources(library, Search(query="story", app=1811990), pins=[KEY])


@pytest.mark.db
def test_grounded_followup_rejects_substitution_and_preserves_context(library):
    note = dispatch(library, None, "evidence", {"keys": [KEY]})["records"][0]
    ref = {"key": KEY, "connection": "An example only.", "excerpt": note["statement"][:40]}
    model = Script(
        PLAN,
        {**REPLY, "references": [{**ref, "excerpt": "fabricated evidence"}]},
        {**REPLY, "references": [ref]},
        {"issue": "Unsupported detail", "replacement": "Try a story beat."},
        PLAN,
        {**REPLY, "revision": "Change the constraint."},
    )
    q = Request(question="Why is my game boring?", pins=[KEY], observation="One player left.")
    one = advise(library, model, q, experimental_review=True)
    assert one.turn == 1 and len(one.receipts) == 4 and one.sources[0].key == KEY
    assert one.answer == "Try a story beat." and one.source_correction == "Unsupported detail"
    assert model.calls[0][1]["playtest"] == q.observation
    assert all("studies" not in row for row in model.calls[1][1]["evidence"])
    two = advise(
        library, model, Request(question="What if actions are free?"), [one.prior(q.question)]
    )
    assert two.turn == 2 and two.revision
    assert model.calls[4][1]["recent"][0]["reply"] == one.answer
    assert model.calls[4][1]["memory"] == one.memory


@pytest.mark.db
def test_invalid_turn_does_not_commit(library):
    bad = dict(REPLY, references=[{"key": "unseen", "connection": "bad", "excerpt": "unverified"}])
    model = Script(PLAN, bad, bad)
    prior = [Prior(question="First?", answer="First", memory="Old")]
    with pytest.raises(RuntimeError, match="invalid answer"):
        advise(library, model, Request(question="New?", pins=[KEY]), prior)
    assert len(prior) == 1 and prior[0].memory == "Old"
    with pytest.raises(ValueError):
        advise(library, model, Request(question="New?", pins=["unknown-key"]))
    assert len(model.calls) == 3


def test_only_complete_consistent_counts_are_computed():
    values = dict(deck=10, hand=5, a=2, b=2, cost_a=1, cost_b=2, energy=3)
    result = _calculate(Plan(**PLAN, draw=values))
    assert result.payable_hands == "146" and result.equally_likely_hands == "252"
    assert _calculate(Plan(**PLAN, draw={"deck": 10})) is None
    assert _calculate(Plan(**PLAN, draw=dict(values, hand=13))) is None
    assert _calculate(Plan(**PLAN, draw=dict(values, hand=True))) is None


def test_meter_reserves_on_uncertain_failure_and_never_stores_prompt(tmp_path):
    body = payload("system", "Example that must remain private", limit=100)
    path = tmp_path / "ledger.sqlite3"

    class ClientStub:
        calls = 0

        def complete(self, body):
            self.calls += 1
            if self.calls > 1:
                raise RuntimeError("uncertain")
            return reply(body, {})

    transport = ClientStub()
    meter = DesignModel(transport, path, daily_limit=charged(reply(body, {})) + reserved(body))
    meter("answer", body)
    with pytest.raises(RuntimeError, match="uncertain"):
        meter("answer", body)
    with pytest.raises(RuntimeError, match="budget"):
        meter("answer", body)
    assert transport.calls == 2
    with closing(sqlite3.connect(path)) as db:
        assert db.execute("SELECT count(*) FROM requests").fetchone()[0] == 2
    assert b"must remain private" not in path.read_bytes()


@pytest.mark.db
def test_design_mcp_session_reset_and_local_mode(library):
    async def test():
        model = Script(PLAN, REPLY, PLAN, dict(REPLY, revision="Changed"), PLAN, REPLY)
        async with Client(server(library, model)) as client:
            tools = (await client.list_tools()).tools
            assert {t.name for t in tools} == TOOLS
            assert [t.name for t in tools if t.annotations.open_world_hint] == ["consult_design"]
            for new, expected in [(False, 1), (False, 2), (True, 1)]:
                response = await client.call_tool(
                    "consult_design", {"question": "Story first?", "new_project": new}
                )
                assert not response.is_error
                assert response.structured_content["turn"] == expected
            assert model.calls[-2][1]["recent"] == []
        async with Client(server(library, None)) as client:
            question = await client.call_tool(
                "consult_design", {"question": "How to change the first turn?"}
            )
            assert question.is_error
            assert not (await client.call_tool("browse_games", {"filters": {"limit": 1}})).is_error

    asyncio.run(test())


@pytest.mark.db
def test_private_studio_boundary(library, tmp_path, monkeypatch):
    monkeypatch.setattr(workbench, "playtest", lambda **kwargs: ("<html></html>", {}))
    model = Script(PLAN, REPLY)
    app = workbench.service(library, model, database=tmp_path / "feedback.sqlite3")

    async def test():
        base = "http://localhost:46371"
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url=base
        ) as client:
            headers = {"origin": base, "x-funatlas": "studio"}
            assert (await client.get("/studio")).status_code == 200
            for _, url, expected in arena_site.web_art():
                image = await client.get(url)
                assert image.content == expected
                assert image.headers["content-type"] == "image/webp"
                assert "private" in image.headers["cache-control"]
                assert "immutable" in image.headers["cache-control"]
                assert (
                    await client.get(url, headers={"sec-fetch-site": "cross-site"})
                ).status_code == 404
            assert (
                await client.get("/studio", headers={"Host": "external.invalid"})
            ).status_code == 404
            assert (
                await client.get("/studio", headers={"sec-fetch-site": "cross-site"})
            ).status_code == 404
            assert (
                await client.post("/api/consult", json={}, headers={"origin": base})
            ).status_code == 404
            assert (await client.get("/feedback")).status_code == 404
            assert (await client.get("/.env")).status_code == 404
            for bad in [
                {"origin": "null"},
                {"origin": "https://example.org"},
                {"sec-fetch-site": "cross-site"},
            ]:
                assert (
                    await client.post("/api/consult", json={}, headers={**headers, **bad})
                ).status_code == 404
            assert not model.calls
            assert (
                await client.post(
                    "/api/consult", json={"question": "Hi", "path": "/tmp"}, headers=headers
                )
            ).status_code == 400
            overview = (await client.post("/api/overview", json={}, headers=headers)).json()
            assert overview["coverage"]["with_evidence"] == len(set(library.pack.apps.values()))
            assert (
                await client.post(
                    "/api/consult", json={"question": "Tell me about combos"}, headers=headers
                )
            ).json()["turn"] == 1
            assert len(model.calls) == 2

    asyncio.run(test())
