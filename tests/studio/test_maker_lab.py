"""Information and grade checks for controlled decisions, with no access to private studies."""

import json
from itertools import product
from shutil import which

import pytest

from research.maker_workflows.architecture.common import digest, read, save
from research.maker_workflows.architecture.packet import root, run
from research.maker_workflows.maker_lab import (
    access,
    assessment,
    criteria,
    handoff,
    layout,
    play,
    relay,
)
from research.maker_workflows.maker_lab.games import CODES, GENRES, MORE, VISIBLE, board, observe


@pytest.mark.parametrize("genre", GENRES)
def test_builds_use_exactly_the_exposed_cases(genre):
    game = board("preflight", genre, 0)
    assert len(set(game.deals)) == VISIBLE + MORE
    for v, c in product((0, 1), CODES):
        row = play.card(game, v, "example")
        assert len(row["replays"][c]) == VISIBLE
        assert "deals" not in row and game.key not in str(row)
        if game.signals:
            assert access.translate(row, c) == play.choice_study(game, v, c)
            with pytest.raises(ValueError):
                observe(game, v, c, 0, ("unknown",))
        else:
            assert access.outcomes(row, c) == play.point_study(game, v, c)
            with pytest.raises(ValueError):
                observe(game, v, c, 0, (game.system.actions[0], "extra"))
    assert len(criteria.compare(game, 0, stress=True)[0]) == len(CODES)


def test_policy_ties_and_fixed_axis_weights():
    # A common outcome is possible with memory only. The second setup always loses.
    replay = [[0, 0, 1, 0, 0], [1, 0, 2, 0, 0]]
    assert criteria.cues(replay) == (1, 2)
    assert criteria.cues([[0, 0, 1, 0, 0], [0, 0, 2, 0, 0]]) == (1, 1)
    assert criteria.cues([[1, 1, 0, 1, 0]]) == (0, 0)
    assert criteria.points([[[5, 0], [0, 5], [3, 3]]]) == (3, 1, 430)
    assert criteria.points([[[5, 5], [5, 5], [5, 5]]]) == (0, 0, 550)


def test_paired_block_randomization():
    for diffs in ((1, 1, 1, 1, 1, 1), (0, 0, 0), (2, -3, 2, 1, -2)):
        brute = [
            abs(sum(x * s for x, s in zip(diffs, signs, strict=True)))
            for signs in product([-1, 1], repeat=len(diffs))
        ]
        assert assessment.two_sided(diffs) == sum(i >= abs(sum(diffs)) for i in brute) / len(brute)
    assert assessment.two_sided([1] * 6) == 2 / 64


@pytest.mark.parametrize("text", ["", "z|unknown", "x|ok", "x|abc|two", "x|abc\nx|def", "x|123"])
def test_reject_outside_workspace_queries(text):
    with pytest.raises(ValueError):
        relay.queries(text, {"x": "idle"})


@pytest.mark.skipif(not which("bwrap"), reason="Requires the Linux namespace reader")
def test_relay_two_turns_to_four_blind_criteria(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    home = tmp_path / "rehearse"
    seed = "role-test"
    for i in range(2):
        _, stages = layout.stimuli(seed, i)
        save(
            home / "tables" / f"{i}.json",
            [
                {x["id"]: dict(row=digest(x), values={"example": 2}) for x in stage}
                for stage in stages
            ],
        )
    sequence = layout.schedule(seed, range(2), home)
    roster = read(home / "projects.json")
    assert len(sequence) == 8

    async def fake(questions):
        return {
            k: dict(reports=dict(a=dict(statement="Fictional statement for a test.")))
            for k in questions
        }

    monkeypatch.setattr(access, "ask", fake)
    for key in sequence:
        arm = roster[key]["arm"]

        def act(*cmd, key=key, body=""):
            return relay.execute(key, list(cmd), body.encode(), home=home)

        with pytest.raises(ValueError):
            act("next")
        for version in range(2):
            act("brief")
            with pytest.raises(ValueError):
                act("show", "1", "7")
            rows = [json.loads(line) for line in act("show", "1", "6").splitlines()]
            assert all((r["rules_update"] is None) == (version == 0) for r in rows)
            if arm in layout.NUMBERS:
                assert act("calculate")
            else:
                with pytest.raises(ValueError):
                    act("calculate")
            if arm in layout.SOURCES:
                assert act("search", body=rows[0]["id"] + "|game counter")
            else:
                with pytest.raises(ValueError):
                    act("search", body=rows[0]["id"] + "|game counter")
            proposal = "Compare two variants with different testers. Log voluntary actions and delays. Faster choices might also mean more restarts and mistaken selections."
            answer = "\n".join(f"{r['id']}|A|{proposal}|-" for r in rows)
            with pytest.raises(ValueError):
                act("submit", body=answer.replace("|-", "|h"))
            assert act("submit", body=answer)
        with pytest.raises(ValueError):
            act("brief")
    handoff.judges(seed, home, 2)
    for person in ("first", "second"):
        for tk in read(home / f"{person}.json"):
            run(tk, ["brief"])
            notes = [json.loads(r) for r in run(tk, ["show", "1", "12"]).splitlines()]
            assert all(list(r["options"]) == ["A"] for r in notes)
            body = "\n".join(
                f"{r['id']}|1|1|1|All candidates make the same suggestion with identical wording."
                for r in notes
            )
            run(tk, ["submit"], body.encode())
            assert (root(tk) / "delivery.json").exists()
    handoff.read_grades(home)
    summary = assessment.report(seed, home, blocks=2)
    assert summary["n"] == 12 and all(
        t["adjusted"] == 1 and not t["large"] for t in summary["tests"].values()
    )
