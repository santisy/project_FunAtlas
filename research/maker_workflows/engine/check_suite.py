"""Run the repository tests with a temporary socket-only PostgreSQL cluster."""

import argparse
import os
import shlex
import shutil
import subprocess
import sys
import tarfile
import tempfile
from contextlib import contextmanager
from pathlib import Path

import psycopg

from research.maker_workflows.effects.edition_replay import disposable

ROOT = Path(".cache/work/engine")
KEEP = (
    "PATH",
    "HOME",
    "LANG",
    "TERM",
    "PYTHONPATH",
    "LD_LIBRARY_PATH",
    "XDG_CACHE_HOME",
    "NODE_PATH",
)


@contextmanager
def release_tree(*, include_models=True):
    """Test the exact Git release plus engine code without enrolling in-progress fieldwork."""
    with tempfile.TemporaryDirectory(prefix="funatlas-engine-suite-") as name:
        path = Path(name)
        base = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
        with tempfile.TemporaryFile() as stream:
            subprocess.run(["git", "archive", base], stdout=stream, check=True)
            stream.seek(0)
            with tarfile.open(fileobj=stream) as tar:
                tar.extractall(path, filter="data")
        overlay(path)
        (path / ".cache").mkdir(exist_ok=True)
        if include_models:
            shutil.copytree(".cache/models", path / ".cache/models")
        print("Clean base", base, flush=True)
        yield path


def overlay(path):
    """Include the engine changes while keeping other research at the selected commit."""
    sources = [
        Path("README.md"),
        Path("STUDIO.md"),
        Path(".mcp.studio.json"),
        Path("tests/studio/test_data_overview.py"),
        Path("docs/v05/snapshot.md"),
        Path("docs/v05/engine-selection.md"),
        Path("research/data_recovery/overview.py"),
        Path("tests/studio/test_decision_pacing.py"),
        *Path("tests/studio").glob("test_engine_*.py"),
        *Path("tests/studio").glob("test_effect_*.py"),
        *Path("src/funatlas/studio").glob("*.py"),
    ]
    for folder in ("effects", "engine"):
        for f in (Path("research/maker_workflows") / folder).iterdir():
            if f.suffix in {
                ".py",
                ".md",
                ".txt",
                ".json",
                ".patch",
                ".tsv",
                ".html",
                ".js",
                ".css",
                ".cjs",
            }:
                sources.append(f)
    for f in sources:
        if f.is_symlink() or not f.is_file():
            raise ValueError(f"Expected a regular file at {f}")
        (path / f).parent.mkdir(exist_ok=True, parents=True)
        shutil.copyfile(f, path / f)


def run(label, files, *, cwd=None, coverage=False):
    cwd = cwd or Path.cwd()
    ROOT.mkdir(exist_ok=True, parents=True)
    path = ROOT / (label + ".log")
    with disposable() as dsn:
        with psycopg.connect(dsn) as conn:
            if conn.execute("SHOW listen_addresses").fetchone()[0] != "":
                raise RuntimeError("Expected a private socket")
            version = conn.execute("SHOW server_version").fetchone()[0]
        cmd = [
            "python",
            "-B",
            "-m",
            "pytest",
            "--full",
            "-q",
            "--tb=short",
            "--durations=12",
            "-m",
            "not live",
            *files,
        ]
        if coverage:
            cmd.extend(
                [
                    "--cov=funatlas.studio",
                    "--cov-report=term-missing",
                    "--cov-report=json:" + str((ROOT / (label + "-coverage.json")).absolute()),
                ]
            )
        env = {k: os.environ[k] for k in KEEP if k in os.environ}
        env.update(
            FUNATLAS_DB=dsn,
            COVERAGE_FILE=str((ROOT / (".coverage-" + label)).absolute()),
            PYTHONPATH=os.pathsep.join([str(cwd), str(cwd / "src")]),
            HF_HUB_OFFLINE="1",
            TRANSFORMERS_OFFLINE="1",
            OPENBLAS_NUM_THREADS="1",
            PYTHONDONTWRITEBYTECODE="1",
            PYTHONUNBUFFERED="1",
        )
        with path.open("w") as fp:
            print(f"Private socket, PostgreSQL {version}. No provider credentials.", file=fp)
            print(shlex.join(cmd), file=fp, flush=True)
            result = subprocess.run(
                [sys.executable, *cmd[1:]],
                check=False,
                env=env,
                cwd=cwd,
                stdin=subprocess.DEVNULL,
                stdout=fp,
                stderr=subprocess.STDOUT,
            )
    print(path.read_text()[-800:])
    raise SystemExit(result.returncode)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--engine", action="store_true")
    ap.add_argument("--release", action="store_true")
    ap.add_argument("--legacy", action="store_true")
    args = ap.parse_args()
    if args.engine:
        tests = sorted(Path("tests/studio").glob("test_engine_*.py"))
        run("suite-engine", [*map(str, tests), "tests/studio/test_mcp_gateway.py"])
    elif args.legacy:
        run("suite-legacy", [])
    elif args.release:
        with release_tree() as dest:
            run("suite-release", ["tests/studio"], cwd=dest, coverage=True)
    else:
        run("suite-studio", ["tests/studio"], coverage=True)
