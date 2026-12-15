"""Reproduce a concrete choice on both versions using visible touch targets."""

import argparse
import json
import subprocess
import tempfile
from pathlib import Path

from .arena_preview import sandbox
from .arena_site import SLOTS, read, sha
from .diner_run import INPUT
from .game_player import grant
from .host import verify
from .isolation import inside


def scenario(slot, root):
    if slot == "slot-2":
        moves = read(root / "draft/player/report.json")["moves"]
        return dict(
            description="Replay the first 18 moves of the independent draft trial. Compare the two cards with zero immediate matches, then try the three-card finish.",
            path=[m["action"] for m in moves[:18]],
            choices=["cook0", "cook2"],
            branches={"setup": ["cook2", "cook1", "cook5"], "single": ["cook0"]},
        )
    return dict(
        description="Serve the first shift, take the Lucky upgrade and offer the last card in the hand to the right customer with an empty ladle. Check both the preview and what actually changes in the bowl.",
        path=["l0", "r2", "l0", "r0", "l0", "r3", "lucky"],
        choices=["r4"],
        branches={"lucky": ["r4"]},
    )


def probe(root: Path, out: Path, *, short=None):
    if short:
        report = dict(
            description=short["description"], path=short["path"], choices=None, branches={}
        )
    else:
        report = scenario(root.name, root)
    report["seed"] = 733
    out.mkdir(parents=True, exist_ok=True)
    for version, tag in (("draft", "before"), ("final", "after")):
        with tempfile.TemporaryDirectory() as tmp:
            game = Path(tmp) / "game"
            digests = grant(root / version / "game", game, INPUT / "assets")
            report[version] = digests["index.html"]
            plan = {key: report[key] for key in ("path", "choices", "branches")}
            try:
                inside(
                    sandbox(game, Path(__file__).with_suffix(".cjs"), out.resolve()),
                    "node",
                    "/qa/check.cjs",
                    json.dumps(dict(plan, tag=tag)),
                    timeout=75,
                )
            except subprocess.CalledProcessError as err:
                print(err.stderr[-1200:])
                raise
            report[tag] = read(out / (tag + ".json"))
            verify(
                report[version] == sha((root / version / "game/index.html").read_bytes()),
                "Wrong build",
            )
    earlier, later = report["before"], report["after"]
    verify(
        all(earlier[k] == later[k] for k in ("turn", "stage", "plays", "progress")),
        "Different decision states",
    )
    if short:
        verify(
            earlier["stage"] == 1 and earlier["turn"] == 1 + len(short["path"]), "Different turn"
        )
        verify(
            earlier["screen"] != later["screen"] or earlier["choices"] != later["choices"],
            "Identical decision display",
        )
    else:
        verify(earlier["choices"] != later["choices"], "Identical decisions")
    if not short and root.name == "slot-2":
        verify(
            later["results"]["setup"]["phase"] == "won" and earlier["results"] == later["results"],
            "Mismatched solution",
        )
        verify(
            "Prep" in later["choices"]["cook2"]["text"]
            and "Prep" not in later["choices"]["cook0"]["text"],
            "Indistinguishable previews",
        )
    elif not short:
        verify(earlier["results"] != later["results"], "No rule change")
    (out / "probe.json").write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--trial", type=Path, required=True)
    parser.add_argument("--slot", choices=SLOTS, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    probe(args.trial / args.slot, args.out / args.slot)
