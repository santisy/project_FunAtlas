"""Synthetic, offline tests for the opt-in project evidence inbox."""

import asyncio
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
from unittest.mock import Mock

import pytest
from mcp import Client
from mcp.server import MCPServer
from pydantic import ValidationError

from funatlas.studio.design_mcp import server as design_server
from funatlas.studio.evidence_requests import EvidenceRequests, Inquiry, Receipt, register
from funatlas.studio.fieldwork import EXPANDED
from funatlas.studio.genres import LABELS
from funatlas.studio.mcp import QUEUE, READ
from funatlas.studio.revisions import Project, Submission
from funatlas.studio.service import Library

QUESTION = "When would a café queue hide the exit?"
ASK = Inquiry(genre="management", question=QUESTION)


@pytest.fixture
def local() -> Library:
    pack = Mock(apps={"example": 1}, plan=Mock(pack=EXPANDED))
    return Library(pack=pack, edition="a" * 64, encoder=None, pool=Mock())


def test_input_bounds_and_normalization() -> None:
    for genre in LABELS:
        item = Inquiry.model_validate(
            {"genre": genre, "question": "  When\twould a cafe\u0301\nqueue hide the exit? "}
        )
        assert item.question == QUESTION
    for changes in (
        {"genre": "unknown"},
        {"genre": ["arcade", "idle"]},
        {"question": " " * 8},
        {"question": "short    "},
        {"question": "x" * 501},
        {"question": "\u0344" * 300},
        {"question": QUESTION + "\x00"},
        {"question": QUESTION + "\u202e"},
        {"path": "../../private.sqlite3"},
        {"status": "approved"},
    ):
        with pytest.raises(ValidationError):
            Inquiry.model_validate(ASK.model_dump() | changes)


def test_concurrent_retries_and_isolation(local: Library, tmp_path: Path) -> None:
    queue = EvidenceRequests(Project(local, "cafe", tmp_path))
    repeat = Inquiry(genre=ASK.genre, question=" " + QUESTION.replace(" ", "\t "))
    with ThreadPoolExecutor(max_workers=6) as pool:
        tickets = list(pool.map(queue.submit, [ASK, repeat] * 12))
    ticket = tickets[0]
    assert all(t == ticket for t in tickets)
    assert ticket.status == "pending" and ticket.step == 1
    assert len(queue.entries(history=True)) == 1
    assert queue.submit(Inquiry(genre="puzzle", question=QUESTION)).id != ticket.id
    approved = queue.decide(ticket.id, ticket.step, "approve")
    assert EvidenceRequests(Project(local, "cafe", tmp_path)).submit(ASK) == approved
    for project in (
        Project(local, "bakery", tmp_path),
        Project(replace(local, edition="b" * 64), "cafe", tmp_path),
    ):
        other = EvidenceRequests(project)
        assert other.entries() == []
        with pytest.raises(ValueError, match="Unknown"):
            other.status(ticket.id)
        with pytest.raises(ValueError, match="Unknown"):
            other.decide(ticket.id, approved.step, "revoke")
        with pytest.raises(ValueError, match="not approved"):
            other.approved(ticket.id)
        assert other.submit(ASK).id != ticket.id
    assert queue.status(ticket.id) == approved


def test_operator_decisions_never_change_evidence(local: Library, tmp_path: Path) -> None:
    project = Project(local, "cafe", tmp_path)
    report = project.submit(
        Submission(evidence="example", category="scope", observation="A separate note.")
    )
    project.decide(report.id, report.step, "attach", share=True)
    before = project()
    queue = EvidenceRequests(project)
    ticket = queue.submit(ASK)
    with pytest.raises(ValueError, match="not approved"):
        queue.approved(ticket.id)
    with pytest.raises(ValueError, match="invalid"):
        queue.decide(ticket.id, ticket.step, "revoke")

    def approve(_: int) -> Receipt | None:
        try:
            return queue.decide(ticket.id, ticket.step, "approve")
        except ValueError as exc:
            assert "Stale" in str(exc)
            return None

    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(approve, range(4)))
    assert sum(r is not None for r in results) == 1
    assert queue.approved(ticket.id) == ASK
    assert project() == before and len(project.entries()) == 1
    with pytest.raises(ValueError, match="Stale"):
        queue.decide(ticket.id, ticket.step, "revoke")
    revoked = queue.decide(ticket.id, queue.status(ticket.id).step, "revoke")
    assert [r.status for r in queue.entries(history=True)] == ["pending", "approved", "revoked"]
    rejected = queue.submit(Inquiry(genre="idle", question=QUESTION))
    rejected = queue.decide(rejected.id, rejected.step, "reject")
    assert queue.submit(ASK) == revoked
    for closed in (revoked, rejected):
        with pytest.raises(ValueError, match="not approved"):
            queue.approved(closed.id)
        with pytest.raises(ValueError, match="invalid"):
            queue.decide(closed.id, closed.step, "approve")
    assert project() == before and len(project.entries()) == 1


def test_failed_event_rolls_back_question(local: Library, tmp_path: Path) -> None:
    project = Project(local, "cafe", tmp_path)
    queue = EvidenceRequests(project)
    with project.open(write=True) as db:
        db.execute("""CREATE TRIGGER fail BEFORE INSERT ON evidence_request_events
                      BEGIN SELECT RAISE(ABORT, 'synthetic failure'); END""")
    with pytest.raises(sqlite3.IntegrityError, match="synthetic failure"):
        queue.submit(ASK)
    with project.open(write=True) as db:
        assert not db.execute("SELECT 1 FROM evidence_requests").fetchone()
        db.execute("DROP TRIGGER fail")
    assert queue.submit(ASK).status == "pending"


def test_full_queue_accepts_retries_and_frees_reviewed_slots(
    local: Library, tmp_path: Path
) -> None:
    queue = EvidenceRequests(Project(local, "cafe", tmp_path))
    ticket = queue.submit(ASK)
    for i in range(199):
        queue.submit(Inquiry(genre="puzzle", question=f"Which door opens after move {i}?"))
    assert queue.submit(ASK) == ticket
    extra = Inquiry(genre="arcade", question=QUESTION)
    with pytest.raises(ValueError, match="pending"):
        queue.submit(extra)
    queue.decide(ticket.id, ticket.step, "reject")
    assert queue.submit(extra).status == "pending"


def test_approval_does_not_cover_altered_text(local: Library, tmp_path: Path) -> None:
    project = Project(local, "cafe", tmp_path)
    queue = EvidenceRequests(project)
    ticket = queue.submit(ASK)
    queue.decide(ticket.id, ticket.step, "approve")
    with project.open(write=True) as db:
        db.execute(
            "UPDATE evidence_requests SET question=? WHERE id=?",
            ("A different question?", ticket.id),
        )
    with pytest.raises(ValueError, match="changed"):
        queue.approved(ticket.id)


def test_mcp_is_opt_in_and_never_returns_questions(local: Library, tmp_path: Path) -> None:
    project = Project(local, "cafe", tmp_path)
    enabled = replace(local, reviews=project, evidence_preview=True)

    def server(lib: Library) -> MCPServer[None]:
        service: MCPServer[None] = MCPServer("offline")
        register(service, lib)
        return service

    async def run() -> None:
        for disabled in (
            replace(enabled, reviews=None),
            replace(enabled, reviews=Mock()),
            replace(enabled, evidence_preview=False),
            replace(enabled, edition="c" * 64),
        ):
            assert not await server(disabled).list_tools()
        with project.open() as db:
            assert not db.execute(
                "SELECT 1 FROM sqlite_master WHERE name='evidence_requests'"
            ).fetchone()
        model = Mock(side_effect=RuntimeError("synthetic offline call"))
        ordinary = design_server(replace(enabled, evidence_preview=False), model)
        existing = {tool.name for tool in await ordinary.list_tools()}
        assert {"submit_feedback", "feedback_status"} <= existing
        async with Client(design_server(enabled, model)) as client:
            tools = {tool.name: tool for tool in (await client.list_tools()).tools}
            assert set(tools) - existing == {"request_evidence", "evidence_request_status"}
            assert tools["request_evidence"].annotations == QUEUE
            assert tools["evidence_request_status"].annotations == READ
            for invalid in (
                {"question": QUESTION},
                {"genre": "idle", "question": [QUESTION]},
                ASK.model_dump() | {"question": QUESTION + "\x00"},
                ASK.model_dump() | {"path": "elsewhere.sqlite3"},
            ):
                error = await client.call_tool("request_evidence", invalid)
                assert error.is_error and QUESTION not in error.model_dump_json()
            queue = EvidenceRequests(project)
            assert not queue.entries()
            response = await client.call_tool("request_evidence", ASK.model_dump())
            assert not response.is_error and QUESTION not in response.model_dump_json()
            ticket = Receipt.model_validate(response.structured_content)
            assert set(ticket.model_dump()) == {"id", "step", "status"}
            approved = queue.decide(ticket.id, ticket.step, "approve")
            status = await client.call_tool("evidence_request_status", {"id": ticket.id})
            assert status.structured_content == approved.model_dump()
            assert QUESTION not in status.model_dump_json()
            unknown = await client.call_tool("evidence_request_status", {"id": "q" + "0" * 32})
            assert unknown.is_error and QUESTION not in unknown.model_dump_json()
            model.assert_not_called()
            await client.call_tool("consult_design", {"question": "How do I balance the economy?"})
            model.assert_called_once()
            assert "queue hide the exit" not in str(model.call_args)

    asyncio.run(run())
