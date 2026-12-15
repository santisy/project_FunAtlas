"""Replay the archived game checks without either model, private workspace or prior votes."""

import argparse
import shutil
import tempfile
from pathlib import Path

from .arena_qa import tests
from .arena_site import SLOTS, read
from .diner_controls import controls
from .diner_probe import probe
from .diner_routes import witnesses
from .diner_site import INPUT, RECORDS, TRIAL, qa
from .host import verify
from .last_chance import analyze


def verify_game(name, target):
    folder = TRIAL / name
    stored = RECORDS / name
    target.mkdir(parents=True, exist_ok=False)
    with tempfile.TemporaryDirectory() as temp:
        game = Path(temp) / name / "game"
        shutil.copytree(folder / "final/game", game)
        shutil.copytree(INPUT / "assets", game / "assets")
        tests(game, target, 128)
        ui = controls(game, target)
        verify(not ui["problems"], "Control mismatch")
        witnesses(game, target, 128)
        probe(folder, target)
        desc = read(stored / "description.json")
        actual = qa(target, game, desc["draft"], desc["sha256"])
        prior = qa(stored, game, desc["draft"], desc["sha256"])
        verify(actual == prior, "Behavior differs from the archived game")
        for key in ("witnesses", "controls", "probe"):
            verify(
                read(target / (key + ".json")) == read(stored / (key + ".json")), "Different " + key
            )
        if (stored / "alternative.json").exists():
            report = read(folder / "final/player/report.json")
            verify(analyze(game, report, 3) == read(stored / "cutoff.json"), "Wrong cutoff")
            result = analyze(game, report, 5000, "createKitchen")
            verify(result == read(stored / "alternative.json"), "Different recovery trace")
        print(name, "reproduced", flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", required=True, type=Path)
    cli.add_argument("--slot", choices=SLOTS)
    args = cli.parse_args()
    for name in (args.slot,) if args.slot else SLOTS:
        verify_game(name, args.out / name)
