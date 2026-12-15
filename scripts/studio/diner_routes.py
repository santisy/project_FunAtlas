"""Find seeded wins from the two games' actual rule modules in the offline test profile."""

import argparse
from pathlib import Path

from .arena_preview import sandbox
from .isolation import inside, manifest


def witnesses(game: Path, out: Path, seeds: int):
    manifest(game, max_bytes=36 * 1024 * 1024)
    out.mkdir(parents=True, exist_ok=True)
    args = sandbox(game.resolve(), Path(__file__).with_suffix(".cjs"), out.resolve())
    print(inside(args, "node", "/qa/check.cjs", str(seeds), timeout=360).stdout)
    browser = sandbox(game.resolve(), Path(__file__).with_name("diner_witness.cjs"), out.resolve())
    print(inside(browser, "node", "/qa/check.cjs", timeout=240).stdout)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--game", type=Path, required=True)
    cli.add_argument("--out", type=Path, required=True)
    cli.add_argument("--seeds", type=int, default=128)
    options = cli.parse_args()
    witnesses(options.game, options.out, options.seeds)
