"""One-round regression checks. No live clients, credentials or personal ballots."""

import json
import shutil

import pytest

from scripts.studio.arena_site import SLOTS, read
from scripts.studio.diner_audit import inputs
from scripts.studio.diner_run import QUICK
from scripts.studio.diner_site import QUICK_RECORDS, TRIAL, pair, quick_pair
from scripts.studio.quick_qa import checked, short_game
from scripts.studio.quick_release import check


def test_short_study_cannot_reuse_campaign_instructions():
    fresh = read(QUICK / "trial/protocol.json")
    inputs(fresh, prompts=QUICK)
    with pytest.raises(ValueError, match="Different revision prompt"):
        inputs(fresh)
    with pytest.raises(ValueError, match="Different revision prompt"):
        inputs(read(TRIAL / "protocol.json"), prompts=QUICK)


@pytest.mark.parametrize("slot", SLOTS)
def test_each_hand_has_exactly_five_plays_and_four_viable_openers(slot):
    report = read(QUICK_RECORDS / slot / "witnesses.json")
    tree = report["tree"]
    short_game(tree)
    assert tree["lengths"] == {"5": 4**5}
    assert tree["nodes"] == sum(4**i for i in range(6))
    assert len(tree["options"]) == 4
    assert all(
        o["won"] > 0 and o["lost"] > 0 and o["won"] + o["lost"] == 4**4 for o in tree["options"]
    )
    with pytest.raises(ValueError, match="Invalid single-round"):
        short_game({**tree, "lengths": {"5": 1023, "7": 1}})
    tree["options"][0]["solution"]["path"][0] = "second-stage"
    with pytest.raises(ValueError, match="No winning continuation"):
        short_game(tree)


@pytest.mark.parametrize(
    ("key", "reason"),
    [
        ("phase", "Unexpected phase"),
        ("counter", "Input paths disagree"),
        ("hidden", "Unreachable card"),
        ("stale", "Stale browser tests"),
    ],
)
def test_reject_regressions(tmp_path, key, reason):
    slot = SLOTS[0]
    folder = tmp_path / slot
    shutil.copytree(QUICK_RECORDS / slot, folder)
    game = QUICK / "trial" / slot / "final/game"
    record = read(folder / "description.json")
    args = (folder, game, record["draft"], record["sha256"])
    checked(*args)
    path = folder / "verification.json"
    report = read(path)
    if key == "phase":
        report["walks"]["phases"].append("reward")
    elif key == "counter":
        report["routes"][0]["actions"] = 7
    elif key == "hidden":
        report["viewports"][0]["controls"][0]["topmost"] = False
    else:
        report["files"]["index.html"] = "0" * 64
    path.write_text(json.dumps(report))
    with pytest.raises(ValueError, match=reason):
        checked(*args)


def test_short_vote_and_replay_are_bound_to_tested_builds():
    html = check()
    assert "One round · 5 plays each" in html
    assert "One Round · FunAtlas Playtest" in html
    assert 'id="help" aria-label="How to play"' in html
    assert 'id="restart" aria-label="Restart"' in html
    assert "lesson-steps" in html and "lesson-target" in html
    assert "allow-same-origin" not in html
    online, current = quick_pair(online=True)
    assert 'sandbox="allow-scripts"' in online
    _, previous = pair(online=True)
    assert not current.keys() & previous.keys()
    games = next(iter(current.values()))
    assert sorted(g["successfulCalls"] for g in games) == [0, 6]
    assert all(g["experiment"].endswith("One Round") for g in games)


def test_differentiate_accepted_loss_from_rejected_input(tmp_path):
    from scripts.studio.game_player import public_critique
    from scripts.studio.quick_review import checked as decision_check

    slot = next(s for s in SLOTS if (QUICK / "trial" / s / "final/player").exists())
    folder = QUICK / "trial" / slot
    final = read(folder / "final/player/report.json")
    draft = read(folder / "draft/player/report.json")
    assert public_critique(draft) == draft["critique"]
    decision = read(QUICK_RECORDS / slot / "decision-check.json")
    disputed = public_critique(final)
    assert disputed["status"] == "withheld"
    assert disputed["experiment"] is None and "4 legal actions" in disputed["answer"]
    assert "only legal option" in final["critique"]["answer"]
    path = tmp_path / "decision.json"
    path.write_text(json.dumps(decision))
    assert decision_check(folder, final, path)["conflict"]
    decision["choices"][0]["phase"] = "rejected"
    path.write_text(json.dumps(decision))
    with pytest.raises(ValueError, match="Missing legal option"):
        decision_check(folder, final, path)


def test_branch_prompt_distinguishes_loss_and_rejection():
    from scripts.studio.game_player import Board, highlights

    last = Board(
        phase="lost", stage=1, turn=6, digest="b" * 64, text="No servings left", controls=[]
    )
    review = highlights(
        [{"legal": 4}],
        last,
        {
            "step": 1,
            "screen": "Choose an ingredient",
            "observed": {"label": "One", "phase": "lost", "screen": "Order incomplete"},
            "alternative": {"label": "Four", "phase": "won", "screen": "Order complete"},
        },
    )
    assert "4 legal actions" in review
    assert "observed click accepted, phase lost" in review
    assert "alternative click accepted, phase won" in review
