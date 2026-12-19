"""Verify every win/loss assignment on a three-step binary tree against a brute-force oracle."""

from itertools import product

import pytest

from funatlas.studio.revisions import code
from scripts.companion.browser import BrowserFault, Finding, Frame, Move, Options
from scripts.companion.report import compare, feedback
from scripts.companion.routes import explain_loss, explore, reachability

ACTIONS = ("left", "right")
LEAVES = list(product(ACTIONS, repeat=3))


class Puzzle:
    def __init__(self, wins):
        self.wins = wins
        self.path = ()

    def move(self, action):
        self.path = (*self.path, action) if action else ()
        n = len(self.path)
        phase = ("won" if self.path in self.wins else "lost") if n == 3 else "play"
        return Frame(
            phase=phase,
            stage=1,
            turn=n,
            state=code([self.path, phase]),
            view=code(n),
            moves=() if n == 3 else tuple(Move(id=a, label=a, predict="") for a in ACTIONS),
        )


def test_every_binary_tree_outcome_and_latest_rescue():
    for flags in product((0, 1), repeat=8):
        wins = {p for p, x in zip(LEAVES, flags, strict=True) if x}
        run = explore(Puzzle(wins), Options(starts=8, depth=3))
        reach = reachability(run.tree)
        assert len(run.tree) == 15
        assert reach[()].wins == len(wins)
        assert not reach[()].gaps
        assert reach[()].losses == 8 - len(wins)
        for loss in set(LEAVES) - wins:
            d = explain_loss(run.tree, reach, loss)
            if not wins:
                assert d["status"] == "no winning route from this start"
                continue
            latest = max(i for i in range(3) if any(p[:i] == loss[:i] for p in wins))
            assert d["move"] == latest + 1
            assert tuple(d["winning_example"]) in wins
            assert d["closed_endings"] == 2 ** (2 - latest)
            assert bool(d["same_remaining_ids"]) == any(
                p[:latest] == loss[:latest] and p[latest + 1 :] == loss[latest + 1 :] for p in wins
            )


def test_partial_start_and_action_limits_cannot_prove_inevitability():
    for starts in range(1, 8):
        partial = explore(Puzzle(set()), Options(starts=starts, depth=3)).summary()
        assert partial["status"] == "partial"
        assert partial["first_loss"]["status"] == "unresolved"
        assert partial["open_branches"] > 0
    bounded = explore(Puzzle(LEAVES), Options(starts=8, depth=2)).summary()
    assert bounded["status"] == "partial" and bounded["won"] == bounded["lost"] == 0
    assert bounded["next_untried"] and bounded["open_branches"] == 8
    with pytest.raises(ValueError):
        explore(Puzzle(LEAVES), Options(), first=("unavailable",))
    with pytest.raises(ValueError):
        explore(Puzzle(LEAVES), Options(starts=2), repeat=LEAVES)


def test_broken_menu_cannot_prove_full_exploration():
    class Hidden(Puzzle):
        def move(self, action):
            f = super().move(action)
            if not action:
                return f.model_copy(
                    update={"moves": f.moves[:1], "issues": (Finding(kind="covered_button"),)}
                )
            return f

    result = explore(Hidden(set()), Options(starts=8)).summary()
    assert result["issue_counts"] == {"covered_button": 1}
    assert result["status"] == "partial" and result["first_loss"]["status"] == "unresolved"
    assert feedback(result)["topic"] == "controls"


def test_conflicting_replay_withdraws_all_claims():
    class Diverges(Puzzle):
        n = 0

        def move(self, action):
            frame = super().move(action)
            if not action:
                self.n += 1
            return frame.model_copy(update={"view": code(self.n)})

    result = explore(Diverges(LEAVES), Options()).summary()
    assert result["status"] == "withdrawn" and result["error"] == "divergent_replay"
    assert "won" not in result

    class Broken(Puzzle):
        def move(self, action):
            raise BrowserFault("timeout")

    assert explore(Broken([]), Options()).summary()["status"] == "withdrawn"


def test_retest_reports_input_drift_and_changed_outcomes_separately():
    old = explore(Puzzle([LEAVES[0]]), Options(starts=2))
    paths = [r.path for r in old.routes]
    new = explore(Puzzle([]), Options(starts=2), repeat=paths)

    def data(run):
        return dict(
            report="test",
            runtime="abc",
            protocol="config",
            routes=[r.public() for r in run.routes],
            **run.summary(),
        )

    report = compare(data(old), data(new))
    assert report["routes"][0]["comparison"] == "outcome changed"
    assert report["routes"][1]["comparison"] == "same observed trace"
    with pytest.raises(ValueError):
        compare(data(old), dict(data(new), protocol="different config"))
    changed = explore(Puzzle([]), Options(starts=2), repeat=[("absent",), paths[1]])
    assert changed.routes[0].interruption == "unavailable action"
    assert compare(data(old), data(changed))["routes"][0]["comparison"] == "unavailable action"


def test_last_chance_agrees_with_every_complete_binary_game_and_never_guesses():
    for bits in range(256):
        wins = {path for i, path in enumerate(LEAVES) if bits & (1 << i)}
        for loss in set(LEAVES) - wins:
            result = explore(
                Puzzle(wins), Options(starts=8, depth=3), first=loss, goal="last_chance"
            )
            report = result.summary()
            first = report["first_loss"]
            if not wins:
                assert first["status"] == "no winning route from this start"
                assert len(result.routes) == 8
                continue
            assert tuple(first["winning_example"]) in wins
            assert first["move"] == 1 + max(
                n for n in range(3) if any(x[:n] == loss[:n] for x in wins)
            )
            assert report["recovery"]["losing_buttons"] == list(loss)
            assert report["recovery"]["winning_buttons"] == first["winning_example"]
            assert report["browser_starts"] == 2 * len(result.routes)
            partial = explore(
                Puzzle(wins),
                Options(starts=len(result.routes) - 1, depth=3),
                first=loss,
                goal="last_chance",
            ).summary()
            assert partial["first_loss"]["status"] == "unresolved" and partial["next_untried"]


def test_last_chance_requires_a_loss_and_keeps_other_openings_unknown():
    puzzle = Puzzle({LEAVES[1]})
    opts = Options(starts=6, depth=3)
    for first in ((), LEAVES[1], LEAVES[0][:2]):
        with pytest.raises(ValueError, match="losing sequence"):
            explore(puzzle, opts, first=first, goal="last_chance")
    result = explore(puzzle, opts, first=LEAVES[0], goal="last_chance").summary()
    assert result["verified_routes"] == 2 and result["status"] == "partial"
    assert result["first_loss"]["move"] == 3 and result["opening"][1]["result"] == "untried"
    assert feedback(result)["topic"] == "recovery"
    with pytest.raises(ValueError, match="losing sequence"):
        explore(puzzle, opts, goal="last_chance", repeat=[LEAVES[0]])


def test_a_win_count_without_the_reported_path_is_not_a_recovery():
    from dataclasses import replace

    run = explore(Puzzle({LEAVES[0]}), Options(starts=8, depth=3))
    reach = reachability(run.tree)
    branch = (ACTIONS[0],)
    for bad in (None, LEAVES[-1], LEAVES[1], ("left", "gone")):
        modified = {**reach, branch: replace(reach[branch], witness=bad)}
        with pytest.raises(ValueError, match="verified witness"):
            explain_loss(run.tree, modified, LEAVES[-1])
    with pytest.raises(ValueError, match="winning alternative"):
        explain_loss(run.tree, {**reach, branch: replace(reach[branch], wins=0)}, LEAVES[-1])
