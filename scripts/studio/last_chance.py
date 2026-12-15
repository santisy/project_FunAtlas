"""Identify the last recoverable decision in a completed loss, without spending inference tokens."""

import argparse
import json
import re
import tempfile
from pathlib import Path

from .arena_preview import sandbox
from .arena_site import read
from .game_player import driver, grant
from .host import verify
from .isolation import inside


def analyze(game: Path, run: dict, budget: int = 1600, factory: str | None = None) -> dict:
    verify(
        run["outcome"] == "lost" and 1 <= budget <= 5000,
        "Need a terminal loss and a bounded search",
    )
    verify(
        factory is None or re.fullmatch(r"[A-Za-z_$][A-Za-z0-9_$]{0,63}", factory),
        "Invalid adapter name",
    )
    verify(
        1 <= len(run["moves"]) <= 160 and run["moves"][-1]["after"] == run["terminal"],
        "Incomplete run",
    )
    spec = dict(
        factory=factory,
        seed=run["seed"],
        budget=budget,
        traceHash=run["traceHash"],
        moves=[{k: step[k] for k in ("action", "before", "after")} for step in run["moves"]],
    )
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp)
        inside(
            sandbox(game.resolve(), Path(__file__).with_suffix(".cjs"), out),
            "node",
            "/qa/check.cjs",
            json.dumps(spec),
            timeout=130,
        )
        result = read(out / "search.json")
    verify(result["sha256"] == run["files"]["index.html"], "Different game")
    if result["status"] != "found":
        return result
    # Validate the winning counterfactual by clicking every visible control in a clean context.
    moves = []
    with driver(game, run["seed"]) as click:
        board = click(None)
        for i, action in enumerate(result["solution"], 1):
            if i <= result["step"]:
                verify(board.digest == run["moves"][i - 1]["before"], "Different decision prefix")
            label = next(c.name for c in board.controls if c.id == action)
            prev = board
            board = click(action)
            moves.append(
                dict(step=i, action=action, label=label, before=prev.digest, after=board.digest)
            )
        verify(
            board.phase == "won" and board.digest == result["endDigest"], "Unreplayable alternative"
        )
    result.update(moves=moves, clicks=len(moves), outcome="won")
    return result


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--game", type=Path, required=True)
    cli.add_argument("--assets", type=Path)
    cli.add_argument("--report", type=Path, required=True)
    cli.add_argument("--out", type=Path, required=True)
    cli.add_argument(
        "--factory", help="Optional pure game factory with the same state and act methods"
    )
    cli.add_argument("--budget", type=int, default=1600)
    args = cli.parse_args()
    with tempfile.TemporaryDirectory() as temp:
        game = Path(temp) / "game"
        grant(args.game, game, args.assets)
        report = analyze(game, read(args.report), args.budget, args.factory)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2) + "\n")
    print(report["status"], report.get("step"), report["checked"])
