"""Tie a game maker's MCP nomination to an existing replay, with no paid calls."""

import asyncio
import json
import shutil
from dataclasses import replace
from pathlib import Path

import pytest
from mcp import Client

from funatlas.flash import request_digest
from funatlas.studio.fieldwork import EXPANDED
from funatlas.studio.revisions import Project, Submission
from funatlas.studio.service import Library
from scripts.studio import game_review
from scripts.studio.host import digest
from scripts.studio.playtest_feedback import measured, nominate, validate_replay
from scripts.studio.v4_feedback import final_writer

ROOT = Path(__file__).resolve().parents[2] / "eval"
DRAFT = ROOT / "quick/trial/slot-2/draft"
KEY = "spire-en11-2"


def test_feedback_replay_binds_the_last_writer_even_after_checks():
    body = {"messages": [{"content": "example"}, {"content": '{"turn":2}'}]}
    writer = {"stage": "answer", "input_sha256": request_digest(body)}
    check = {"stage": "feasibility", "input_sha256": "a" * 64}
    other = {"stage": "answer", "input_sha256": "b" * 64}
    for calls in [[writer], [writer, check], [other, check, writer, check]]:
        assert final_writer({"reply": {"receipts": calls}, "writer": body}) == {"turn": 2}
    for calls in [[], [check], [writer, check, other, check]]:
        with pytest.raises(ValueError, match="final writer"):
            final_writer({"reply": {"receipts": calls}, "writer": body})


@pytest.fixture
def checked(pack, tmp_path):
    lib = Library(
        pack=replace(pack, plan=pack.plan.model_copy(update={"pack": EXPANDED})),
        edition="f" * 64,
        encoder=None,
        pool=None,
    )
    project = Project(lib, "authorized", tmp_path / "projects")
    report = json.loads((DRAFT / "player/report.json").read_bytes())
    return replace(lib, reviews=project), project, report


def test_reviewer_identifies_a_server_observation_even_if_a_client_copies_its_text(checked):
    _, project, report = checked
    files = report["files"]
    receipt = nominate(project, DRAFT / "player", report, files, KEY, 5, report["traceHash"])
    assert receipt.receipt.status == "pending"
    assert report["moves"][4]["goal"] not in receipt.observation
    assert "legal controls" in receipt.observation and "also tried" in receipt.observation
    assert project().revision is None
    recorded = project.entries()[0]
    assert recorded.replay == receipt.replay
    assert recorded.replay.runtime == digest(files)
    copy = Submission.model_validate({k: getattr(recorded, k) for k in Submission.model_fields})
    other = project.submit(copy)
    assert other.id != receipt.receipt.id and project.entries()[1].replay is None
    project.decide(recorded.id, 1, "attach", share=True)
    assert project().shared(KEY)[0].text == recorded.observation
    project.decide(recorded.id, 2, "withdraw")
    assert not project().shared(KEY)
    with pytest.raises(ValueError, match="measured build"):
        project.submit(copy.model_copy(update={"build": "unrelated"}), replay=receipt.replay)


@pytest.mark.parametrize("changed", ["files", "report", "clicks", "access", "move", "trace"])
def test_changed_grant_or_report_cannot_enter_project(changed, checked, tmp_path):
    _, project, report = checked
    folder = tmp_path / "observed"
    shutil.copytree(DRAFT / "player", folder)
    files = dict(report["files"])
    trace = report["traceHash"]
    move = 1
    if changed == "files":
        files["assets/hero.png"] = "f" * 64
    elif changed == "move":
        move = 0
    elif changed == "trace":
        trace = "0" * 64
    elif changed == "report":
        report["moves"][1]["label"] = "False choice"
    elif changed == "clicks":
        path = folder / "clicks.jsonl"
        path.write_bytes(path.read_bytes().splitlines()[0] + b"\n")
    else:
        path = folder / "access.json"
        path.write_text(json.dumps(dict(json.loads(path.read_bytes()), seed=73)))
    with pytest.raises(ValueError):
        nominate(project, folder, report, files, KEY, move, trace)
    assert not project.entries()


def test_counterfactual_counts_must_belong_to_the_replayed_choice(checked):
    _, _, report = checked
    step = report["moves"][0]
    choices = [
        {"action": action, "winning": n, "endings": 8}
        for n, action in enumerate([step["action"], "second", "third", "fourth"])
    ]
    report["decision"] = {
        "step": 1,
        "before": step["before"],
        "played": step["action"],
        "choices": choices,
    }
    note = measured(report, 1, "f" * 64)
    assert "0/8" in note and "second 1/8" in note and "path counts" in note
    choices[2]["winning"] = 9
    with pytest.raises(ValueError, match="comparison"):
        measured(report, 1, "f" * 64)


def test_real_mcp_client_can_nominate_only_after_matching_replay(checked, tmp_path, monkeypatch):
    lib, project, report = checked
    result = tmp_path / "result"

    def verified_fixture(_game, out, *args, **kwargs):
        shutil.copytree(DRAFT / "player", out)
        validate_replay(out, report, report["files"])
        return report

    monkeypatch.setattr(game_review, "run", verified_fixture)

    async def exercise():
        for allowed in (False, True):
            scope = lib if allowed else replace(lib, reviews=None)
            with game_review.review_server(
                scope, None, DRAFT / "game", result, assets=ROOT / "diner/assets"
            ) as server:
                async with Client(server) as client:
                    names = {t.name for t in (await client.list_tools()).tools}
                    assert ("submit_playtest_step" in names) == allowed
                    if not allowed:
                        continue
                    selection = dict(evidence=KEY, move=3, trace=report["traceHash"])
                    params = {"selection": selection}
                    assert (await client.call_tool("submit_playtest_step", params)).is_error
                    build = (await client.call_tool("playtest_report", {})).structured_content[
                        "build"
                    ]
                    assert not (await client.call_tool("start_playtest", {"build": build})).is_error
                    for _ in range(50):
                        ready = await client.call_tool("playtest_report", {})
                        if ready.structured_content["status"] == "complete":
                            break
                        await asyncio.sleep(0.01)
                    assert ready.structured_content["status"] == "complete"
                    assert (
                        await client.call_tool(
                            "submit_playtest_step",
                            {"selection": {**selection, "observation": "forged"}},
                        )
                    ).is_error
                    for _ in range(2):
                        nominated = await client.call_tool("submit_playtest_step", params)
                        assert not nominated.is_error
                        assert nominated.structured_content["receipt"]["status"] == "pending"
                    assert len(project.entries()) == 1
                    assert project.entries()[0].replay.move == 3

    asyncio.run(exercise())


def test_branch_reports_include_the_alternative_result_and_check_the_observed_one(checked):
    _, _, report = checked
    step = report["branch"]["step"]
    observed = report["moves"][step - 1]["result"]["phase"]
    report["branch"]["observed"]["phase"] = observed
    report["branch"]["alternative"]["phase"] = "won"
    text = measured(report, step, "a" * 64)
    assert "led to phase won" in text and f"led to phase {observed}" in text
    report["branch"]["observed"]["phase"] = "play"
    with pytest.raises(ValueError, match="branch"):
        measured(report, step, "a" * 64)


def recovery_fixture(report):
    """An abstract reachable win with the original prefix and a new ending."""
    moves = report["moves"]
    played = moves[2]["action"]
    solution = [dict(m) for m in moves[:2]]
    solution.append(
        {
            "step": 3,
            "action": "escape",
            "label": "A different choice",
            "before": moves[2]["before"],
            "after": "d" * 64,
        }
    )
    assert played != "escape"
    return {
        "status": "found",
        "outcome": "won",
        "seed": report["seed"],
        "traceHash": report["traceHash"],
        "sha256": report["files"]["index.html"],
        "moves": solution,
        "solution": [p["action"] for p in solution],
        "clicks": 3,
        "step": 3,
        "endDigest": "d" * 64,
        "checked": 19,
        "rows": [
            {
                "step": 5,
                "played": moves[4]["action"],
                "alternatives": ["a", "b", "c"],
                "checked": 3,
                "losses": 3,
            },
            {
                "step": 4,
                "played": moves[3]["action"],
                "alternatives": ["a", "b", "c"],
                "checked": 15,
                "losses": 12,
            },
            {
                "step": 3,
                "played": played,
                "alternatives": ["escape", "b", "c"],
                "checked": 1,
                "losses": 0,
            },
        ],
    }


def test_recovery_is_bound_to_the_exact_replayed_game_and_step(checked, tmp_path):
    from scripts.studio.playtest_feedback import losing_endings

    _, project, report = checked
    folder = tmp_path / "run"
    shutil.copytree(DRAFT / "player", folder)
    win = recovery_fixture(report)
    proof = folder / "recovery.json"
    proof.write_text(json.dumps(win))

    def submit(step=3):
        return nominate(
            project, folder, report, report["files"], KEY, step, report["traceHash"], win
        )

    for status in ("budget_limit", "exhausted", "running", "not_a_loss"):
        assert losing_endings({**win, "status": status}) is None
    assert losing_endings(win) == 16
    with pytest.raises(ValueError, match="selected move"):
        submit(4)
    nominee = submit()
    assert nominee.receipt.status == "pending" and nominee.replay.recovery
    assert "(16 total)" in nominee.observation
    assert "winning branch began at move 3" in nominee.observation
    assert project.entries()[0].replay == nominee.replay
    proof.write_text(json.dumps({**win, "checked": 24}))
    with pytest.raises(ValueError, match="selected move"):
        submit()
    win["moves"][2]["before"] = "f" * 64
    proof.write_text(json.dumps(win))
    with pytest.raises(ValueError, match="discontinuous"):
        submit()
    assert len(project.entries()) == 1
