"""Run the same read-only Node tests and offline Chromium checks for each game."""

import argparse
import json
import subprocess
import tempfile
from pathlib import Path

from .arena_preview import sandbox
from .arena_site import FILES, SLOTS, sha
from .host import verify
from .isolation import binary, inside, isolate, manifest


def tests(game, out, seeds, *, single=False):
    game = game.resolve(strict=True)
    manifest(game, max_bytes=36 * 1024 * 1024)
    out.mkdir(parents=True, exist_ok=True)
    spec = {name: sha((game / name).read_bytes()) for name in FILES}
    try:
        # Some makers regenerate their solution file. Give them a disposable copy only.
        with tempfile.TemporaryDirectory() as tmp:
            copy = Path(tmp) / "paths.json"
            copy.write_bytes((game / "paths.json").read_bytes())
            node = inside(
                isolate(
                    [(game, "/game"), (binary("node"), "/opt/bin/node")],
                    [(copy, "/game/paths.json")] if single else [],
                ),
                "node",
                "verify.cjs",
                timeout=70,
            )
            verify(sha(copy.read_bytes()) == spec["paths.json"], "Generated solutions disagree")
        print(game.parent.name, "Node tests passed", flush=True)
        result = inside(
            sandbox(game, Path(__file__).with_suffix(".cjs"), out),
            "node",
            "/qa/check.cjs",
            str(seeds),
            "single" if single else "campaign",
            timeout=600,
        )
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as err:
        print(game.parent.name, str(err.stderr)[-1450:], flush=True)
        raise
    report = json.loads(result.stdout)
    report.update(
        files=spec, node_exit=node.returncode, node_stdout_sha256=sha(node.stdout.encode())
    )
    (out / "verification.json").write_text(json.dumps(report, indent=2) + "\n")
    (out / "node.log").write_text(node.stdout)
    print(game.parent.name, "browser checks", report["walks"], flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--pair", type=Path, required=True)
    cli.add_argument("--out", type=Path, required=True)
    cli.add_argument("--slot", choices=SLOTS)
    cli.add_argument("--seeds", type=int, default=128)
    args = cli.parse_args()
    for slot in [args.slot] if args.slot else SLOTS:
        tests(args.pair / slot / "game", args.out / slot, args.seeds)
