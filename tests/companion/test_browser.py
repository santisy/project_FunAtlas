"""Opt in with FUNATLAS_BROWSER_TESTS=1. Requires Linux, Bubblewrap, Node and Chromium."""

import asyncio
import os
from pathlib import Path

import pytest

from scripts.companion.browser import Grant, Options
from scripts.companion.report import measure
from tests.companion.test_stdio import client, use

pytestmark = pytest.mark.skipif(
    os.getenv("FUNATLAS_BROWSER_TESTS") != "1", reason="Run the offline browser suite explicitly."
)

PAGE = """<!doctype html><html lang="en"><title>Test fixture</title><body>
<p>Energy <span data-meter="energy">0</span></p>
<div><button data-action="red" data-next-phase="won">Red route</button>
<button data-action="blue">Blue route</button></div><script>
let id = "";
document.addEventListener("click",e=>{
  id=e.target.dataset.action;
  document.querySelector("div").hidden=true;
  /* meter */
});
window.gameQA={state:()=>({phase:!id?"play":id==="blue"?"won":"lost",
  stage:1, turn:id?1:0, actions:id?[]:["red","blue"], meters:{energy:id?1:0}})};
</script></body></html>"""
FIXED = PAGE.replace('data-next-phase="won"', 'data-next-phase="lost"').replace(
    "/* meter */", 'document.querySelector("span").textContent=1;'
)


def fixture(tmp_path, html):
    game = tmp_path / "game"
    game.mkdir(exist_ok=True)
    (game / "index.html").write_text(html)
    return Grant(game, settings=Options(starts=2, depth=2))


def test_game_controls_diagnostics_fresh_build_and_replay(tmp_path):
    g = fixture(tmp_path, PAGE)
    before = measure(g, g.identity())
    assert before["status"] == "complete"
    assert before["won"] == before["lost"] == 1
    assert before["issue_counts"] == {"meter_mismatch": 2, "incorrect_preview": 1}
    assert before["first_loss"]["move"] == 1
    assert before["first_loss"]["winning_example"] == ["blue"]
    fixed = fixture(tmp_path, FIXED)
    with pytest.raises(ValueError, match="changed"):
        measure(g, before["runtime"])
    after = measure(fixed, fixed.identity(), previous=before)
    assert after["retest"]["build_changed"] and not after["issue_counts"]
    assert all(
        c["comparison"] == "same outcome, different trace" for c in after["retest"]["routes"]
    )
    assert after["retest"]["before_issues"] == before["issue_counts"]
    other = Grant(fixed.game, settings=Options(seed=1))
    with pytest.raises(ValueError, match="seed"):
        measure(other, other.identity(), previous=after)


@pytest.mark.parametrize(
    ("variant", "issue"),
    [
        (
            FIXED.replace('data-action="red"', 'style="display:none" data-action="red"'),
            "missing_or_duplicate_button",
        ),
        (
            FIXED.replace('id?[]:["red","blue"]', "[]").replace("<div>", "<div hidden>"),
            "no_legal_action",
        ),
        (
            FIXED.replace("<div>", '<div><button data-action="illegal">Other</button>'),
            "unexpected_button",
        ),
    ],
)
def test_broken_legal_actions_are_visible(tmp_path, variant, issue):
    g = fixture(tmp_path, variant)
    report = measure(g, g.identity())
    assert report["issue_counts"][issue] > 0
    assert report["status"] == "partial" and report["open_branches"] > 0


@pytest.mark.parametrize(
    ("variant", "error"),
    [
        (FIXED.replace("stage:1", "stage:Math.random()"), "invalid_state"),
        (FIXED.replace("stage:1", "stage:1,nonce:Math.random()"), "unstable_state"),
        (
            FIXED.replace('let id = "";', 'let id = ""; const nonce=Math.random();').replace(
                "stage:1", "stage:1,nonce"
            ),
            "divergent_replay",
        ),
        (
            FIXED.replace("<body>", '<body><img src="https://not-a-service.invalid/blocked.png">'),
            "external_request",
        ),
        (FIXED.replace("<script>", "<script>throw new Error('PRIVATEERROR');"), "script_error"),
        (FIXED.replace("id=e.target.dataset.action", "return"), "no_progress"),
    ],
)
def test_withdraw_unreliable_results_and_do_not_echo_browser_errors(tmp_path, variant, error):
    g = fixture(tmp_path, variant)
    outcome = measure(g, g.identity())
    assert outcome["status"] == "withdrawn" and outcome["error"] == error
    assert "PRIVATEERROR" not in str(outcome)


def test_browser_mcp_build_binding_and_retest(tmp_path):
    g = fixture(tmp_path, PAGE)
    home = tmp_path / "private-home"
    (home / ".cache").mkdir(parents=True)
    (home / ".cache/ms-playwright").symlink_to(
        Path.home() / ".cache/ms-playwright", target_is_directory=True
    )
    options = ["--game", str(g.game), "--project", "build", "--starts", "2", "--depth", "2"]

    async def steps():
        async with client(home, *options) as c:
            assert (await c.call_tool("playtest_game", {"game": "another-path"})).is_error
            state = await use(c, "project_history")
            await use(
                c,
                "set_project_brief",
                revision=state["revision"],
                brief={
                    "goal": "Explain the next choice.",
                    "rules": ["Keep both route outcomes fixed."],
                },
            )
            report = await use(c, "playtest_game")
            old = report["observed"]
            assert old["status"] == "complete" and old["issue_counts"]["meter_mismatch"] == 2
            assert report["interpretation"]["topic"] == "clarity"
            assert report["possible_analogies"]
            query = await use(c, "consult_design", question="How can I show a changing counter?")
            assert query["current_playtest"]["report"] == old["report"]
            decision = dict(
                change="Update the preview and counter when the button is clicked.",
                rationale="The displayed state disagrees with the action.",
                test="Play each of the two route choices again.",
                reconsider_if="Either counter or outcome is still wrong.",
            )
            saved = await use(c, "record_decision", turn=query["turn"], decision=decision)
            fixture(tmp_path, FIXED)
            assert not (await use(c, "project_history"))["browser"]
            updated = await use(c, "playtest_game", compare_to=old["report"])
            assert updated["observed"]["retest"]["build_changed"]
            assert not updated["observed"]["issue_counts"]
            assert (await use(c, "project_history"))["browser"]["report"] == updated["observed"][
                "report"
            ]
            reopened = await use(c, "project_history", revisit=saved["id"])
            details = reopened["requested_proposal"]
            assert details["maker_proposal"]["test"] == decision["test"]
            assert details["repeated_prior_routes"] and details["prior_report"] == old["report"]
            assert not reopened["maker_proposals"]
            follow = await use(
                c,
                "consult_design",
                previous=query["turn"],
                question="Can both routes still show a wrong counter?",
            )
            assert follow["earlier_context_changed"] and not follow["prior_maker_proposals"]
            step = dict(
                previous=saved["id"],
                action="keep",
                reason="No mismatch on either tested input. Comprehension remains unknown.",
                report=old["report"],
            )
            decision.update(change="Keep the immediate counter update.", reflection=step)
            invalid = await c.call_tool(
                "record_decision", {"turn": follow["turn"], "decision": decision}
            )
            assert invalid.is_error
            step["report"] = updated["observed"]["report"]
            current = await use(c, "record_decision", turn=follow["turn"], decision=decision)
        async with client(home, *options) as fresh:
            final = await use(fresh, "project_history", revisit=saved["id"])
            assert final["requested_proposal"]["latest_followup"] == current["id"]
            assert final["maker_proposals"][0]["reflection"] == step
            assert final["invalidated"] == 1
            result = await use(fresh, "playtest_game", goal="last_chance", start=["red"])
            replay = result["observed"]
            assert replay["first_loss"]["move"] == 1 and replay["recovery"]["winning_buttons"] == [
                "Blue route"
            ]
            assert result["interpretation"]["topic"] == "recovery"

    asyncio.run(steps())
