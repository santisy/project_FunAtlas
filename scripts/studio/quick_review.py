"""Independently click every option at the disputed decision, after both makers finish."""

import argparse
import json
import tempfile
from pathlib import Path

from .arena_site import read
from .diner_run import INPUT
from .game_player import driver, grant
from .host import digest, verify
from .revision import lines, verified_run


def inspect(slot: Path, out: Path):
    final = slot / "final"
    with tempfile.TemporaryDirectory() as tmp:
        game = Path(tmp) / "game"
        files = grant(final / "game", game, INPUT / "assets")
        run = verified_run(final / "player", files["index.html"])
        fork = run["branch"]
        pos = fork["step"] - 1
        choices = []
        for index in range(run["moves"][pos]["legal"]):
            with driver(game, run["seed"]) as click:
                board = click(None)
                for move in run["moves"][:pos]:
                    verify(board.digest == move["before"], "Different playthrough prefix")
                    board = click(move["action"])
                    verify(board.digest == move["after"], "Different move result")
                verify(board.digest == fork["before"], "Changed decision state")
                control = board.controls[index]
                result = click(control.id)
                choices.append(
                    dict(
                        action=control.id,
                        label=control.name,
                        after=result.digest,
                        phase=result.phase,
                    )
                )
        data = dict(
            files=files,
            seed=run["seed"],
            traceHash=run["traceHash"],
            reviewHash=digest(run["critique"]),
            step=fork["step"],
            before=fork["before"],
            choices=choices,
        )
        out.parent.mkdir(exist_ok=True, parents=True)
        out.write_text(json.dumps(data, indent=2) + "\n")
        print(checked(slot, run, out)["summary"])


def checked(slot, run, path):
    data = read(path)
    fork = run["branch"]
    verify(
        data["files"] == run["files"]
        and data["seed"] == run["seed"]
        and data["traceHash"] == run["traceHash"]
        and data["reviewHash"] == digest(run["critique"])
        and data["step"] == fork["step"] == run["clicks"]
        and data["before"] == fork["before"],
        "Mismatched decision review",
    )
    rows = data["choices"]
    recorded = lines(slot / "final/player/clicks.jsonl")[-1]
    verify(
        [r["label"] for r in rows] == recorded["labels"]
        and len({r["action"] for r in rows}) == len(rows) == recorded["legal"]
        and all(r["phase"] in {"won", "lost"} and r["after"] != data["before"] for r in rows),
        "Missing legal option",
    )
    for item in (fork["observed"], fork["alternative"]):
        verify(
            any(all(r[k] == item[k] for k in ("action", "label", "after")) for r in rows),
            "Unverified click",
        )
    wins = [i for i, r in enumerate(rows, 1) if r["phase"] == "won"]
    losses = [i for i, r in enumerate(rows, 1) if r["phase"] == "lost"]
    verify(
        len(wins) == 1
        and losses
        and run["outcome"] == "won"
        and rows[wins[0] - 1]["action"] == fork["observed"]["action"],
        "Incorrect outcome attribution",
    )
    claim = run["critique"]["answer"].lower()
    verify("only legal option" in claim and "rejected" in claim, "Review text changed")
    summary = (
        f"Step {fork['step']} had {len(rows)} legal cards. We clicked each from the same state. "
        f"Card {wins[0]} won. Cards {', '.join(map(str, losses))} all played and lost. "
        "The warning appeared before the click and did not block it."
    )
    return dict(
        **data,
        summary=summary,
        conflict=True,
        correction="The automated reviewer confused a losing move with a rejected one. "
        "Its proposed test counts rejections, so we excluded that advice from the Studio discussion.",
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--slot", type=Path, required=True)
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    inspect(args.slot, args.out)
