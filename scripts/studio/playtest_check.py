"""Check one granted HTML game in fresh offline browsers, with no model or database."""

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from pydantic import ValidationError

from .game_player import driver, grant
from .host import digest


def sample(game, seed, limit, mode, expected=None):
    """Recompute each selected position only after matching the ordered, visible controls."""
    rows = []
    action = None
    run = (
        "Button sample"
        if expected is None
        else {"buttons": "Button replay", "api": "API replay"}[mode]
    )
    with driver(game, seed, contract=mode) as move:
        for step in range(limit + 1):
            where = f"{run} at opening" if not step else f"{run} at move {step}"
            try:
                board = move(action)
            except ValidationError as error:
                raise ValueError(f"{where}. Check the public state and control lengths") from error
            except RuntimeError as error:
                raise ValueError(f"{where}. {error}") from error
            terminal = board.phase in ("won", "lost")
            count = len(board.controls)
            if terminal != (count == 0):
                raise ValueError(f"{where}. Only terminal states should have zero controls")
            row = {
                "phase": board.phase,
                "legal": count,
                "state": board.digest,
                "view": digest(board.model_dump(mode="json")),
            }
            if not terminal and step < limit:
                i = int(digest([seed, step]), 16) % count
                row["position"] = i + 1
                action = board.controls[i].id
            if expected is not None and (step >= len(expected) or row != expected[step]):
                raise ValueError(
                    f"{where}. Replay differs. Check seeded state, screen text and control order"
                )
            rows.append(row)
            if terminal:
                break
    return rows


def check(game: Path, *, seed=733, limit=12, assets=None, with_api=False):
    if type(seed) is not int or not 0 <= seed < 2**32:
        raise ValueError("Use a seed from 0 to 4294967295")
    if type(limit) is not int or not 1 <= limit <= 160:
        raise ValueError("Use a click limit from 1 to 160")
    with TemporaryDirectory() as tmp:
        approved = Path(tmp) / "game"
        files = grant(game, approved, assets)
        trace = sample(approved, seed, limit, "buttons")
        sample(approved, seed, limit, "buttons", trace)
        if with_api:
            sample(approved, seed, limit, "api", trace)
    outcome = trace[-1]["phase"]
    return {
        "status": "verified_terminal" if outcome in ("won", "lost") else "verified_prefix",
        "seed": seed,
        "limit": limit,
        "build": files["index.html"],
        "files": files,
        "runtime": digest(files),
        "clicks": len(trace) - 1,
        "replayed": len(trace) - 1,
        "apiChecked": with_api,
        "outcome": outcome,
        "traceSHA256": digest(trace),
        "sample": trace,
        "limits": "One sampled path at 1366 by 768. Other paths, hidden state and enjoyment are untested.",
    }


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--allow-game", required=True, type=Path, help="Directory with index.html")
    cli.add_argument("--assets", type=Path, help="Optional directory to mount as assets/")
    cli.add_argument("--seed", type=int, default=733)
    cli.add_argument("--limit", type=int, default=12, help="Maximum sampled clicks, 1 to 160")
    cli.add_argument(
        "--with-api", action="store_true", help="Also compare reset and act with clicks"
    )
    args = cli.parse_args()
    try:
        result = check(
            args.allow_game,
            assets=args.assets,
            seed=args.seed,
            limit=args.limit,
            with_api=args.with_api,
        )
    except (ValueError, OSError, RuntimeError) as error:
        message = str(error)
        if isinstance(error, OSError) or "Offline browser process stopped" in message:
            message += ". Check game paths, Bubblewrap user namespaces and make studio-browsers"
        cli.exit(1, json.dumps({"status": "failed", "seed": args.seed, "error": message}) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
