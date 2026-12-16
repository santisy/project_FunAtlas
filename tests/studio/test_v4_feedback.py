"""Run the entire project review transition through real MCP clients and a fresh ledger."""

import asyncio
import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import replace
from datetime import UTC, datetime
from types import SimpleNamespace

import pytest
from mcp import Client
from pydantic import ValidationError

from funatlas.flash import MODEL, Completion, Usage, payload, request_digest
from funatlas.studio.billing import FINGERPRINT, charged, reserved
from funatlas.studio.design_mcp import server
from funatlas.studio.design_model import DesignModel
from funatlas.studio.design_search import Search, sources
from funatlas.studio.desk import dispatch
from funatlas.studio.fieldwork import EXPANDED
from funatlas.studio.revisions import Project, Submission, enable
from funatlas.studio.service import Library

KEY = "spire-en11-2"
FIELD = {
    "category": "playtest",
    "observation": "The test build had no sign pointing to the exit.",
    "evidence": KEY,
    "build": "maze-08",
    "report_sha256": "a" * 64,
}


@pytest.fixture
def local(pack):
    return Library(
        pack=replace(pack, plan=pack.plan.model_copy(update={"pack": EXPANDED})),
        edition="b" * 64,
        encoder=None,
        pool=None,
    )


def test_no_implicit_project_or_path_control(local, tmp_path, monkeypatch):
    monkeypatch.delenv("FUNATLAS_PROJECT", raising=False)
    assert enable(local) is local
    assert not dispatch(local, None, "overview", {})["feedback"]
    with pytest.raises(ValueError, match="private"):
        dispatch(local, None, "feedback", FIELD)
    with pytest.raises(ValidationError):
        Project(local, "../escape", tmp_path)
    with pytest.raises(ValidationError):
        Submission.model_validate({**FIELD, "build": None})
    with pytest.raises(ValidationError):
        Submission.model_validate({**FIELD, "share": True})
    with pytest.raises(ValidationError):
        Submission.model_validate({**FIELD, "observation": " " * 12})
    with pytest.raises(ValueError, match="evidence"):
        Project(local, "maze", tmp_path).submit(
            Submission.model_validate({**FIELD, "evidence": "absent"})
        )


def test_private_file_and_parallel_append_only_decisions(local, tmp_path):
    root = tmp_path / "projects"
    project = Project(local, "maze", root)
    assert (project.path.stat().st_mode & 0o777) == 0o600
    item = Submission.model_validate(FIELD)
    with ThreadPoolExecutor(max_workers=8) as pool:
        receipts = list(pool.map(project.submit, [item] * 24))
    ticket = receipts[0]
    assert all(t == ticket for t in receipts)
    assert not project().revision and not project().notes
    assert len(project.entries()) == 1
    with pytest.raises(ValueError, match="Only"):
        project.decide(ticket.id, 1, "exclude", share=True)

    def decide(action):
        try:
            return project.decide(ticket.id, 1, action)
        except ValueError as e:
            assert "Stale" in str(e)
            return None

    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(decide, ["exclude"] * 4))
    assert sum(bool(r) for r in results) == 1
    assert project().excluded == [KEY]
    active = project().revision
    project.decide(ticket.id, 2, "withdraw")
    assert project().revision and project().revision != active
    assert not project().excluded
    assert [r.status for r in project.entries(history=True)] == ["pending", "exclude", "withdraw"]
    assert project.submit(item).status == "withdraw"
    assert not Project(local, "another", root).entries()
    other = Project(replace(local, edition="c" * 64), "maze", root)
    with pytest.raises(ValueError, match="Unknown"):
        other.status(ticket.id)
    assert other().revision is None
    assert other.submit(item).id != ticket.id


def test_reviewed_attachments_need_explicit_sharing(local, tmp_path):
    project = Project(local, "maze", tmp_path)
    enabled = replace(local, reviews=project)
    hidden = dispatch(enabled, None, "feedback", FIELD)
    project.decide(hidden["id"], 1, "attach")
    assert project().notes[KEY][0].text == FIELD["observation"]
    assert FIELD["observation"] not in project().disclose([KEY]).model_dump_json()
    for i in range(4):
        case = Submission.model_validate(
            {**FIELD, "observation": f"Optional release check number {i}."}
        )
        report = project.submit(case)
        project.decide(report.id, 1, "attach", share=True)
    saved = Project(local, "maze", tmp_path)()
    assert [n.text for n in saved.shared(KEY)] == [
        "Optional release check number 2.",
        "Optional release check number 3.",
    ]
    assert not saved.disclose(["unrelated"]).notes
    denied = project.submit(Submission.model_validate({**FIELD, "category": "source"}))
    project.decide(denied.id, 1, "dismiss")
    assert project() == saved
    with pytest.raises(ValueError, match="invalid"):
        project.decide(denied.id, 2, "attach")


def test_private_queue_has_no_mcp_approval_endpoint(local, tmp_path):
    project = Project(local, "maze", tmp_path)
    lib = replace(local, reviews=project)

    async def run():
        async with Client(server(local, None)) as client:
            assert "submit_feedback" not in {t.name for t in (await client.list_tools()).tools}
        async with Client(server(lib, None)) as client:
            names = {t.name for t in (await client.list_tools()).tools}
            assert {"submit_feedback", "feedback_status"} <= names
            assert not any("approve" in t or "decide" in t for t in names)
            receipt = await client.call_tool("submit_feedback", FIELD)
            data = receipt.structured_content
            assert data["status"] == "pending"
            assert FIELD["observation"] not in json.dumps(data)
        project.decide(data["id"], data["step"], "attach")
        async with Client(server(lib, None)) as client:
            status = await client.call_tool("feedback_status", {"id": data["id"]})
            result = status.structured_content
            assert result["status"] == "attach" and not result["shared"]
            assert FIELD["observation"] not in json.dumps(result)

    asyncio.run(run())


@pytest.mark.db
def test_review_changes_next_retrieval_and_can_be_rolled_back(library, tmp_path):
    lib = replace(
        library,
        pack=replace(library.pack, plan=library.pack.plan.model_copy(update={"pack": EXPANDED})),
    )
    project = Project(lib, "maze", tmp_path)
    active = replace(lib, reviews=project)
    q = Search(query="card", app=646570)
    before = sources(active, q)
    assert before
    key = before[0].key
    receipt = project.submit(Submission.model_validate({**FIELD, "evidence": key}))
    assert sources(active, q) == before
    project.decide(receipt.id, 1, "exclude")
    reopened = replace(lib, reviews=Project(lib, "maze", tmp_path))
    assert key not in {row.key for row in sources(reopened, q)}
    assert sources(lib, q) == before
    with pytest.raises(ValueError, match="excluded"):
        sources(reopened, q, pins=[key])
    assert dispatch(active, None, "evidence", {"keys": [key]})["records"][0]["key"] == key
    project.decide(receipt.id, 2, "withdraw")
    assert sources(reopened, q) == before


def test_parallel_meter_and_upgrade_with_open_reservations(tmp_path):
    body = payload("A controlled request", "A short passage", limit=100)
    result = Completion(
        input_sha256=request_digest(body),
        requested_at=datetime.now(UTC),
        model=MODEL,
        fingerprint=FINGERPRINT,
        ms=0.1,
        finish="stop",
        usage=Usage(prompt_tokens=21, prompt_cache_hit_tokens=7, completion_tokens=4),
        content="{}",
    )
    path = tmp_path / "ledger.sqlite3"
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("""CREATE TABLE requests(id TEXT PRIMARY KEY, utc TEXT NOT NULL, stage TEXT NOT NULL,
                digest TEXT NOT NULL, amount INTEGER NOT NULL,model TEXT,fingerprint TEXT,prompt INTEGER,
                cached INTEGER,generated INTEGER,ms REAL,finish TEXT)""")
        db.execute(
            "INSERT INTO requests(id,utc,stage,digest,amount) VALUES('old',?,'old','unknown',?)",
            (datetime.now(UTC).isoformat(), reserved(body)),
        )
    api = SimpleNamespace(complete=lambda _: result)
    client = DesignModel(api, path, daily_limit=100000000)
    with ThreadPoolExecutor(max_workers=8) as pool:
        assert all(pool.map(lambda _: client("synthetic", body), range(40)))
    limit = reserved(body) + 40 * charged(result)
    with closing(sqlite3.connect(path)) as db:
        assert db.execute("SELECT sum(used) FROM totals").fetchone()[0] == limit
        assert db.execute("SELECT sum(amount) FROM requests").fetchone()[0] == limit
    with pytest.raises(RuntimeError, match="budget"):
        DesignModel(api, path, daily_limit=limit)("no-room", body)


def test_maker_can_recover_from_expected_failures_without_private_diagnostics(local, tmp_path):
    project = Project(local, "maze", tmp_path)
    item = project.submit(Submission.model_validate(FIELD))
    project.decide(item.id, item.step, "exclude")
    enabled = replace(local, reviews=project)
    calls = []
    sentinel = "a private message that a provider returned"

    def model(stage, body):
        calls.append(stage)
        raise RuntimeError("DeepSeek network failure " + sentinel)

    async def run():
        question = {"question": "How should the route signal an exit?"}
        async with Client(server(enabled, None)) as client:
            error = await client.call_tool("consult_design", question)
            assert error.is_error and "Local search" in error.content[0].text
        async with Client(server(enabled, model)) as client:
            denied = await client.call_tool("consult_design", question | {"pins": [KEY]})
            assert denied.is_error and "Remove that pin" in denied.content[0].text
            wrong = await client.call_tool("consult_design", question | {"pins": ["unknown"]})
            assert wrong.is_error and "distinct evidence keys" in wrong.content[0].text
            assert not calls
            broken = await client.call_tool("consult_design", question)
            assert broken.is_error and "Retry later" in broken.content[0].text
            assert sentinel not in broken.content[0].text
            assert calls == ["understand"]

    asyncio.run(run())
