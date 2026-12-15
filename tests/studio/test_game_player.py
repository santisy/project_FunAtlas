"""A player only sees the approved runtime and starts one job per MCP session."""

import asyncio
import json
from datetime import UTC, datetime
from pathlib import Path

import pytest
from mcp import Client

from funatlas.flash import MODEL, Completion, Usage, request_digest
from scripts.studio import game_review
from scripts.studio.game_player import Board, choose, grant, highlights, replay


def test_grant_includes_only_runtime(tmp_path):
    project = tmp_path / "build"
    project.mkdir()
    (project / "index.html").write_text("game")
    (project / "paths.json").write_text("winning solution")
    (project / ".env").write_text("private")
    files = grant(project, tmp_path / "safe")
    assert set(files) == {"index.html"}
    (project / "assets").mkdir()
    (project / "assets/cover.png").symlink_to(project / ".env")
    with pytest.raises(ValueError):
        grant(project, tmp_path / "reject")


def test_choice_is_validated_and_uses_no_hints():
    inputs = []

    def transport(stage, body):
        view = json.loads(body["messages"][1]["content"])
        inputs.append(view)
        return Completion(
            model=MODEL,
            fingerprint=None,
            ms=1,
            finish="stop",
            requested_at=datetime.now(UTC),
            usage=Usage(prompt_tokens=1, completion_tokens=2),
            input_sha256=request_digest(body),
            content=json.dumps({"pick": 10 if len(inputs) == 1 else 0, "goal": "Move ahead."}),
        )

    board = Board(
        phase="play",
        text="Choose",
        stage=1,
        turn=1,
        controls=[{"id": "secret-id", "name": "Move"}],
        digest="0" * 64,
    )
    choice, receipts = choose(transport, board, [])
    assert choice.pick == 0 and len(receipts) == 2
    assert inputs[0]["controls"] == [{"index": 0, "label": "Move"}]
    assert "digest" not in inputs[0]
    assert "No other legal" in highlights([], board, None)


def test_replay_checks_transition_hashes(monkeypatch):
    from contextlib import contextmanager

    @contextmanager
    def fake(*args):
        yield lambda move: Board(
            phase="won" if move else "play",
            stage=1,
            turn=1,
            digest=("b" if move else "a") * 64,
            controls=[] if move else [{"id": "m", "name": "Move"}],
            text="",
        )

    monkeypatch.setattr("scripts.studio.game_player.driver", fake)
    step = {"action": "m", "before": "a" * 64, "after": "b" * 64}
    assert replay(Path("unused"), 733, [step]).phase == "won"
    with pytest.raises(ValueError, match="Different outcome"):
        replay(Path("unused"), 733, [dict(step, after="0" * 64)])


@pytest.mark.db
def test_optional_access_is_explicit_and_idempotent(library, monkeypatch, tmp_path):
    game = tmp_path / "input"
    game.mkdir()
    (game / "index.html").write_text("approved")
    calls = []

    def play(game, out, *args, progress, **kwargs):
        calls.append((game / "index.html").read_text())
        progress({"step": 1, "result": {"stage": 1, "phase": "won"}})
        return dict(
            moves=[{"label": "Move"}],
            outcome="won",
            replayed=1,
            branch=None,
            traceHash="a" * 64,
            critique={},
        )

    monkeypatch.setattr(game_review, "run", play)

    async def check():
        with game_review.review_server(library, None, game, tmp_path / "result") as s:
            (game / "index.html").write_text("changed")
            async with Client(s) as client:
                read = await client.call_tool("playtest_report", {})
                assert read.structured_content["status"] == "ready"
                assert calls == []
                assert (
                    await client.call_tool("start_playtest", {"url": "https://example.org"})
                ).is_error
                assert calls == []
                for _ in range(2):
                    started = await client.call_tool(
                        "start_playtest", {"build": read.structured_content["build"]}
                    )
                    assert not started.is_error
                for _ in range(30):
                    status = (await client.call_tool("playtest_report", {})).structured_content
                    if status["status"] == "complete":
                        break
                    await asyncio.sleep(0.01)
                assert status["status"] == "complete" and status["replayed"] == 1
                assert calls == ["approved"]

    asyncio.run(check())


@pytest.mark.db
@pytest.mark.parametrize("mode", ["found", "budget_limit"])
def test_recovery_scoped_to_granted_loss(mode, library, monkeypatch, tmp_path):
    game = tmp_path / "build"
    game.mkdir()
    (game / "index.html").write_text("approved")
    launched = []

    def play(approved, out, *args, progress, **kwargs):
        out.mkdir()
        return dict(
            moves=[{"label": "Original"}],
            outcome="lost",
            replayed=1,
            traceHash="b" * 64,
            critique={},
            branch=None,
        )

    def recover(approved, report, budget, factory):
        launched.append((budget, factory, (approved / "index.html").read_text()))
        result = {"status": mode, "checked": 1}
        if mode == "found":
            result.update(step=1, moves=[{"label": "Alternative"}])
        return result

    monkeypatch.setattr(game_review, "run", play)
    monkeypatch.setattr(game_review, "analyze", recover)

    async def exercise():
        with game_review.review_server(
            library, None, game, tmp_path / "results", search_budget=1
        ) as mcp:
            async with Client(mcp) as client:
                report = (await client.call_tool("playtest_report", {})).structured_content
                args = {"build": report["build"]}
                assert (await client.call_tool("find_recovery", {"build": "incorrect"})).is_error
                assert (await client.call_tool("find_recovery", args)).structured_content[
                    "status"
                ] == "awaiting_playtest"
                assert launched == []
                (game / "index.html").write_text("changed")
                await client.call_tool("start_playtest", args)
                for _ in range(40):
                    result = (await client.call_tool("find_recovery", args)).structured_content
                    if result["status"] == mode:
                        break
                    await asyncio.sleep(0.01)
                assert result["status"] == mode
                assert result.get("alternative") == (["Alternative"] if mode == "found" else None)
                assert (await client.call_tool("find_recovery", args)).structured_content == result
                assert launched == [(1, None, "approved")]

    asyncio.run(exercise())
