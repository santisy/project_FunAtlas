"""Run extra small-screen and counter checks with the offline test profile."""

import argparse
from pathlib import Path

from .arena_preview import sandbox
from .arena_site import UI, read
from .isolation import inside, manifest


def controls(game: Path, out: Path):
    manifest(game, max_bytes=36 * 1024 * 1024)
    out.mkdir(exist_ok=True, parents=True)
    (out / "handheld.css").write_bytes((UI / "handheld.css").read_bytes())
    inside(
        sandbox(game.resolve(), Path(__file__).with_suffix(".cjs"), out.resolve()),
        "node",
        "/qa/check.cjs",
        timeout=300,
    )
    return read(out / "controls.json")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--game", type=Path, required=True)
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    report = controls(args.game, args.out)
    print(len(report["scenarios"]), report["problems"][:5])
    if report["problems"]:
        raise SystemExit(1)
