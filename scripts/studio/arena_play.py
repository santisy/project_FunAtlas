"""Verify the portable A/B interface in a browser with no network namespace peers."""

import argparse
import json
import shutil
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from .arena_preview import sandbox
from .arena_site import read, sha
from .isolation import inside


def check(html, out):
    out.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory() as tmp:
        game = Path(tmp)
        shutil.copyfile(html, game / "index.html")
        try:
            inside(
                sandbox(game, Path(__file__).with_suffix(".cjs"), out),
                "node",
                "/qa/check.cjs",
                timeout=360,
            )
        except subprocess.CalledProcessError as exc:
            print(exc.stderr[:1800])
            raise
    path = out / "switch.json"
    result = read(path)
    result.update(
        page_sha256=sha(html.read_bytes()),
        suite_sha256=sha(Path(__file__).with_suffix(".cjs").read_bytes()),
    )
    path.write_text(json.dumps(result, indent=2) + "\n")
    return result


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("file", type=Path)
    cli.add_argument("--out", type=Path, required=True)
    a = cli.parse_args()
    print(check(a.file, a.out)["passed"])
