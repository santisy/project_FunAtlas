"""Recover the sealed research tree in a disposable directory and recheck the frozen scorecards."""

import os
import shutil
import subprocess
import sys
from pathlib import Path

from .check import tree
from .cohort import HERE, PAST, ROOT, read, require
from .seal import digest


def verify():
    """The original registration checks must pass without exceptions to the hash lists."""
    from . import challenge_study, paired_plan, quick, release_data, revision_check, seal

    seal.verify()
    paired_plan.seal()
    quick.before("replication")
    challenge_study.verify()
    changed, later = revision_check.read_proposals()
    revision_check.sensitivity(changed, later, revision_check.panels(changed, later))
    data, scores = release_data.materialize()
    for name, item in (("evidence", data), ("scores", scores)):
        path = ROOT / "published" / (name + ".json")
        require(item == read(path), "Changed " + name)
        print(name, digest(path), flush=True)


def restore(dest):
    paths = read(HERE / "serving.json")
    for name, (_, now) in paths.items():
        require(digest(dest / name) == now, "Check the active source " + name)
    subprocess.run(["git", "apply", "-R", str(HERE / "serving.patch")], cwd=dest, check=True)
    for name, (past, _) in paths.items():
        require(digest(dest / name) == past, "Check the historical source " + name)


def main():
    with tree(include_models=False) as dest:
        restore(dest)
        # Copy instead of linking mutable records. Model tapes, drafts and source files remain private.
        ignored = {"coverage", "product", "acceptance", "choices"}
        paths = (ROOT, PAST)
        for source in paths:

            def ignore(path, names):
                return [n for n in names if Path(path) == ROOT and n in ignored]

            shutil.copytree(source, dest / source, ignore=ignore)
        env = {
            k: os.environ[k] for k in ("HOME", "PATH", "LANG", "LD_LIBRARY_PATH") if k in os.environ
        }
        env.update(
            PYTHONPATH=os.pathsep.join(map(str, (dest, dest / "src"))),
            OPENBLAS_NUM_THREADS="1",
            HF_HUB_OFFLINE="1",
            TRANSFORMERS_OFFLINE="1",
            PYTHONDONTWRITEBYTECODE="1",
        )
        script = "from research.maker_workflows.synthesis.historical import verify; verify()"
        subprocess.run([sys.executable, "-B", "-c", script], cwd=dest, env=env, check=True)
    print("Historical checks complete")


if __name__ == "__main__":
    main()
