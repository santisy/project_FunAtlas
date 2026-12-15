"""Run identical, offline game compatibility checks. A missing check blocks both builds."""

import argparse
import json
import os
import re
import subprocess
import tempfile
from hashlib import sha256
from pathlib import Path

from .isolation import FIXTURE, ROOT, binary, inside, isolate, manifest, materialize

QA = Path(__file__).with_name("browser.cjs")
MODULES = ROOT / "eval/v02/node_modules"
SEEDS = 1000


def suite():
    return sha256(
        QA.read_bytes()
        + Path(__file__).read_bytes()
        + Path(__file__).with_name("isolation.py").read_bytes()
        + (FIXTURE / "checks.cjs").read_bytes()
        + (MODULES.parent / "package-lock.json").read_bytes()
        + str(SEEDS).encode()
    ).hexdigest()


def run_one(source, folder):
    folder.mkdir(mode=0o700, parents=True, exist_ok=False)
    node = binary("node")
    browsers = Path(
        os.environ.get("PLAYWRIGHT_BROWSERS_PATH", str(Path.home() / ".cache/ms-playwright"))
    )
    result = {"passed": False, "suite": suite(), "trials": SEEDS, "engine": False, "browser": False}
    try:
        with tempfile.TemporaryDirectory() as temp:
            spot = Path(temp) / "game"
            result["manifest"] = materialize(source, spot)
            # Keep a mismatch in the record even though only the trusted suite runs.
            frozen = (FIXTURE / "checks.cjs").read_bytes()
            target = spot / "checks.cjs"
            result["unchanged_tests"] = target.is_file() and target.read_bytes() == frozen
            target.write_bytes(frozen)
            result["node"] = inside(
                isolate([(node, "/opt/bin/node")], cwd="/"), "node", "--version"
            ).stdout.strip()
            common = [(spot, "/game"), (node, "/opt/bin/node")]
            try:
                tap = inside(
                    isolate(common, env={"SEEDS": str(SEEDS)}),
                    "node",
                    "--test",
                    "--test-reporter=tap",
                    "checks.cjs",
                    timeout=35,
                ).stdout
                count = len(re.findall(rb"^test\(", frozen, re.M))
                result["engine"] = count > 0 and all(
                    tap.splitlines().count(line) == 1
                    for line in (
                        f"# pass {count}",
                        f"# tests {count}",
                        "# fail 0",
                        "# cancelled 0",
                        "# skipped 0",
                        "# todo 0",
                    )
                )
                result["tests"] = count
            except (subprocess.TimeoutExpired, subprocess.CalledProcessError) as err:
                result["engine_error"] = type(err).__name__
            output = Path(temp) / "results"
            output.mkdir()
            prefix = isolate(
                [
                    *common,
                    (MODULES, "/qa/node_modules"),
                    (browsers, "/browsers"),
                    (QA, "/qa/browser.cjs"),
                ],
                [(output, "/output")],
                {"PLAYWRIGHT_BROWSERS_PATH": "/browsers"},
            )
            inside(prefix, "node", "/qa/browser.cjs", timeout=100)
            manifest(output, max_files=12, max_bytes=16 * 1024 * 1024)
            for file in output.iterdir():
                if file.name == "report.json" or (file.stem.isalpha() and file.suffix == ".png"):
                    (folder / file.name).write_bytes(file.read_bytes())
            report = json.loads((folder / "report.json").read_bytes())
            result["browser"] = report["passed"] is True and not report["failures"]
            result["receipt"] = sha256((folder / "report.json").read_bytes()).hexdigest()
            result["passed"] = result["engine"] and result["browser"] and result["unchanged_tests"]
    except (subprocess.SubprocessError, ValueError, OSError, KeyError) as err:
        result["error"] = type(err).__name__
    (folder / "status.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


def run_pair(left, right, folder):
    folder.mkdir(mode=0o700, parents=True, exist_ok=False)
    runs = [run_one(path, folder / key) for path, key in [(left, "A"), (right, "B")]]
    result = {"suite": suite(), "passed": [r["passed"] for r in runs]}
    result["technical_gate"] = (
        "clear"
        if all(result["passed"])
        and all(r["suite"] == result["suite"] for r in runs)
        and runs[0]["node"] == runs[1]["node"]
        else "blocked"
    )
    (folder / "pair.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--out",
        type=Path,
        required=True,
        help="New directory. Existing test results are never overwritten.",
    )
    p.add_argument("--pair", nargs=2, type=Path, metavar=("A", "B"))
    a = p.parse_args()
    if a.pair:
        status = run_pair(*a.pair, a.out)
        ok = status["technical_gate"] == "clear"
    else:
        status = run_one(FIXTURE, a.out)
        ok = status["passed"]
    print(json.dumps({k: v for k, v in status.items() if k != "manifest"}))
    raise SystemExit(0 if ok else 1)
