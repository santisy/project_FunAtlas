"""Test all keyboard paths, menus, restart, touch, text layout and independent score calculations."""

import argparse
import json
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path

from scripts.studio.arena_preview import sandbox
from scripts.studio.host import verify
from scripts.studio.isolation import inside

from ..meter import read, save
from .evidence import HERE, PHASES, SLOTS, build, load

SCRIPT = HERE / "interface.cjs"
FILE = HERE / "interface.json"


def inspect(task):
    name, phase, record = task
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        game = root / "game"
        out = root / "output"
        out.mkdir()
        build(game, record)
        try:
            result = inside(sandbox(game, SCRIPT, out), "node", "/qa/check.cjs", name, timeout=125)
        except subprocess.CalledProcessError as exc:
            raise ValueError(f"{name} {phase} {exc.stderr[:900]}") from None
        obj = json.loads(result.stdout)
        for v in obj["rows"]:
            verify(
                all(v[k] == record["browser"][k] for k in ("won", "lost", "positions")),
                "Independent outcome counts disagree.",
            )
        return dict(slot=name, phase=phase, runtime=record["browser"]["runtime"], **obj)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--record", action="store_true")
    args = p.parse_args()
    packet = load()
    tasks = [
        (name, phase, packet["slots"][name]["phases"][phase]) for name in SLOTS for phase in PHASES
    ]
    with ThreadPoolExecutor(max_workers=2) as pool:
        result = dict(
            driver=sha256(SCRIPT.read_bytes()).hexdigest(), checks=list(pool.map(inspect, tasks))
        )
    if args.record:
        save(FILE, result)
    verify(result == read(FILE), "Check rendering or browser version.")
    print(
        "Verified all keyboard routes at six sizes per build, including help, reset and touch controls."
    )


if __name__ == "__main__":
    main()
