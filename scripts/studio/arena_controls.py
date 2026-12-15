"""Additional game controls acceptance tests for both sides."""

import argparse
import subprocess
from pathlib import Path

from .arena_preview import sandbox
from .arena_site import SLOTS, read
from .isolation import inside, manifest


def check(game, out, suite="controls"):
    manifest(game, max_bytes=36 * 1024 * 1024)
    out.mkdir(exist_ok=True, parents=True)
    try:
        inside(
            sandbox(game, Path(__file__).with_name(f"arena_{suite}.cjs"), out),
            "node",
            "/qa/check.cjs",
            timeout=130,
        )
    except subprocess.CalledProcessError as exc:
        print(exc.stderr[:1500], flush=True)
        raise
    return read(out / (suite + ".json"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pair", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--suite", choices=["controls", "openings"], default="controls")
    args = parser.parse_args()
    for slot in SLOTS:
        report = check(args.pair / slot / "game", args.out / slot, args.suite)
        value = report["sequences"] if args.suite == "openings" else len(report["scenarios"])
        print(slot, args.suite, value, flush=True)
