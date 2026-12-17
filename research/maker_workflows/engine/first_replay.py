"""Restore the prior study in a private source copy. Refuse any drift from its lock."""

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = Path(".cache/work/engine").resolve()
MODULE = "research.maker_workflows.engine"


def run(replay=False, second=False, third=False):
    with tempfile.TemporaryDirectory(prefix="funatlas-previous-") as name:
        dest = Path(name)
        shutil.copytree("src", dest / "src", ignore=shutil.ignore_patterns("__pycache__"))
        for tree in ("research", "scripts"):
            (dest / tree).symlink_to(Path(tree).resolve(), target_is_directory=True)
        (dest / ".cache/work").mkdir(parents=True)
        (dest / ".cache/work/engine").symlink_to(ROOT, target_is_directory=True)
        # The archive only alters the private copy. Verification includes the driver and pinned hashes.
        patches = ["third-confirmation.patch"]
        if not third:
            patches.append("second-confirmation.patch")
        if not (second or third):
            patches.append("first-confirmation.patch")
        for patch in patches:
            subprocess.run(["git", "apply", str(HERE / patch)], cwd=dest, check=True)
        defaults = (
            "third_defaults.txt"
            if third
            else "second_defaults.txt"
            if second
            else "previous_defaults.txt"
        )
        shutil.copyfile(HERE / defaults, dest / "src/funatlas/studio/engine_policy.py")
        env = {
            k: os.environ[k] for k in ("PATH", "HOME", "LANG", "LD_LIBRARY_PATH") if k in os.environ
        }
        env.update(
            PYTHONPATH=os.pathsep.join([str(dest), str(dest / "src")]),
            FUNATLAS_CACHE=str(Path(".cache").resolve()),
            HF_HUB_OFFLINE="1",
            PYTHONDONTWRITEBYTECODE="1",
            OPENBLAS_NUM_THREADS="1",
        )
        main = "bridge" if third else "replication" if second else "confirm_hosted"
        commands = [[main, "verify"]]
        if replay:
            if not second and not third:
                commands.append(["sessions"])
            commands.append([main, "run"])
        for module, *args in commands:
            subprocess.run(
                [sys.executable, "-B", "-m", MODULE + "." + module, *args],
                cwd=dest,
                env=env,
                check=True,
                stdin=subprocess.DEVNULL,
            )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--replay", action="store_true")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--second", action="store_true")
    modes.add_argument("--third", action="store_true")
    args = parser.parse_args()
    run(args.replay, args.second, args.third)
