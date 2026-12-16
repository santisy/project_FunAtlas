"""Check receipt bindings and replay failures without a browser or model dependency."""

import json
from contextlib import contextmanager
from pathlib import Path

import pytest

from scripts.studio import playtest_check as checker
from scripts.studio.game_player import Board, grant
from scripts.studio.host import digest


def test_archived_sample_matches_the_original_grant_and_seed(tmp_path):
    root = Path("eval/quick/trial/slot-2/draft")
    original = json.loads((root / "player/access.json").read_text())
    report = json.loads(Path("docs/v04/playtest-quick.json").read_text())
    files = grant(root / "game", tmp_path / "game", Path("eval/diner/assets"))
    assert files == original["files"] == report["files"]
    assert report["build"] == files["index.html"] and report["runtime"] == digest(files)
    assert report["seed"] == original["seed"] == 733
    assert report["clicks"] == report["replayed"] == report["limit"] == 5
    rows = report["sample"]
    assert report["traceSHA256"] == digest(rows)
    assert report["apiChecked"] and report["status"] == "verified_terminal"
    assert rows[-1]["phase"] == report["outcome"] == "lost" and not rows[-1]["legal"]
    assert len(rows) == 6 and "position" not in rows[-1]
    for i, row in enumerate(rows[:-1]):
        assert row["position"] == int(digest([733, i]), 16) % row["legal"] + 1


@pytest.fixture
def game(tmp_path):
    (tmp_path / "index.html").write_text("Adapter unit test")
    (tmp_path / "solution.json").write_text("Private test data")
    return tmp_path


def browser_stub(passes, fault=None):
    @contextmanager
    def browser(path, seed, *, contract):
        assert [p.name for p in path.iterdir()] == ["index.html"]
        actions = []
        passes.append((contract, actions))

        def move(action):
            if action is not None:
                assert action in ("left", "right")
                actions.append(action)
            ended = len(actions) == 2
            controls = [{"id": a, "name": "Private " + a} for a in ("left", "right")]
            board = Board(
                phase="won" if ended else "play",
                turn=len(actions) + 1,
                stage=1,
                text="Private screen",
                digest=digest([seed, actions]),
                controls=[] if ended else controls,
            )
            if fault:
                fault(board, len(passes))
            return board

        yield move

    return browser


def test_optional_api_and_prefix_are_distinct(monkeypatch, game):
    runs = []
    monkeypatch.setattr(checker, "driver", browser_stub(runs))
    first = checker.check(game, limit=1)
    assert first["status"] == "verified_prefix" and first["outcome"] == "play"
    assert [mode for mode, _ in runs] == ["buttons", "buttons"]
    runs.clear()
    result = checker.check(game, with_api=True)
    assert [mode for mode, _ in runs] == ["buttons", "buttons", "api"]
    assert runs[0][1] == runs[1][1] == runs[2][1]
    assert result["status"] == "verified_terminal" and result["outcome"] == "won"
    assert result["clicks"] == result["replayed"] == 2
    assert "Private" not in str(result)


@pytest.mark.parametrize("pass_number", [2, 3])
def test_public_screen_drift_fails_even_when_game_hash_matches(monkeypatch, game, pass_number):
    def drift(board, attempt):
        if attempt == pass_number and board.turn == 2:
            board.controls[0] = board.controls[0].model_copy(update={"name": "Different effect"})

    monkeypatch.setattr(checker, "driver", browser_stub([], drift))
    with pytest.raises(ValueError, match=r"replay at move 1.*Replay differs"):
        checker.check(game, with_api=True)


@pytest.mark.parametrize("bad", [{"seed": -1}, {"seed": 2**32}, {"limit": 0}, {"limit": 161}])
def test_reject_unbounded_parameters_before_grant(game, bad):
    with pytest.raises(ValueError, match="Use a"):
        checker.check(game, **bad)
