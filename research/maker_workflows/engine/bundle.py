"""Assemble an auditable source and results tree from a clean base and explicitly listed trials."""

import argparse
import re
import shutil
import subprocess
import tempfile
from hashlib import file_digest
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from .bench import EFFECTS, ROOT, read, write
from .check_suite import release_tree
from .grades import NAMES, require

BASE = "fe9880d48e417db80a851d761eda987d320151e7"
EXPORTS = [
    "calls",
    "original",
    "confirm",
    "replication",
    "replicate",
    "bridge",
    "bridge-authors",
    "agent",
    "correction",
    "decision-authors",
    "decision",
    "support-dev",
    "answer-dev",
    "blind",
    "hosted",
    "local",
    "pages",
    "planning",
    "semantic",
    "exposure",
    "components",
    "writers",
]
RESULTS = [
    "screen",
    "screen-pages",
    "vectors-original",
    "before",
    "vectors-local",
    "lookup-before",
    "material",
    "ablation",
    "calibration",
    "components",
    "experiment",
    "split",
    "writer-comparison",
    "careful",
    "literal",
    "support",
    "load-test",
    "load-mixed",
    "boundary",
    "orders",
    "free-orders",
    "vector-check",
]
DISALLOWED = re.compile(
    rb"/(?:home|tmp|mnt/data)/|reasoning_content|-----BEGIN [A-Z ]*PRIVATE KEY-----|"
    rb"\b(?:sk-[A-Za-z0-9]{23,}|AIza[A-Za-z0-9_-]{32,})|postgresql://[^/]"
)


def copy_trial(src, dst):
    require(src.is_file() and not src.is_symlink(), f"Bad input {src}")
    require(not DISALLOWED.search(src.read_bytes()), f"Review private fields in {src}")
    dest = dst / src
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(src, dest)


def assemble(dest):
    require(
        subprocess.check_output(["git", "rev-parse", "HEAD"]).decode().strip() == BASE,
        "Base changed. Review before exporting.",
    )
    require(not dest.exists(), "Choose an empty destination")
    with release_tree(include_models=False) as src:
        shutil.copytree(src, dest, ignore=shutil.ignore_patterns(".cache"))
    for name in [*EXPORTS, *NAMES]:
        folder = ROOT / name
        require(folder.is_dir() and not folder.is_symlink(), f"No inputs at {name}")
        for f in folder.rglob("*"):
            if f.suffix in {".tsv", ".json"}:
                copy_trial(f, dest)
    for name in RESULTS:
        copy_trial(ROOT / (name + ".json"), dest)
    copy_trial(EFFECTS / "plans.json", dest)
    write(dest / EFFECTS / "editions.json", {"v05": read(EFFECTS / "editions.json")["v05"]})
    # The engine only used released positive keys from this development study.
    rows = read(EFFECTS / "supply.json")["cases"]
    write(
        dest / EFFECTS / "supply.json",
        {
            "cases": {
                q: {
                    "records": [
                        dict(key=r["key"], released=True) for r in c["records"] if r["released"]
                    ]
                }
                for q, c in rows.items()
            }
        },
    )
    tests = dest / "verification"
    tests.mkdir()
    for name in [
        "suite-release.log",
        "suite-release-coverage.json",
        "suite-isolated.log",
        "suite-isolated-coverage.json",
        "reading-room.log",
        "proof-tests.log",
        "text-guides.log",
        "quality.log",
        "encoder.log",
        "encoder-fresh.log",
        "encoder-compare.log",
        "fresh-orders.log",
        "fresh-free-orders.log",
        "fresh-text.log",
        "fresh-third.log",
        "fresh-second.log",
        "fresh-first.log",
        "fresh-plan.log",
        "fresh-correction.log",
        "fresh-vector-scan.log",
        "transport-agent_cases.log",
        "transport-semantic.log",
        "transport-exposure.log",
        "isolated-final-measures.log",
    ]:
        data = (ROOT / name).read_bytes().replace(str(Path.cwd()).encode() + b"/", b"")
        require(not DISALLOWED.search(data), f"Review testing log {name}")
        (tests / name).write_bytes(data)
    guide = "research/maker_workflows/engine/README.md"
    (dest / "START-HERE.md").write_text(
        "# FunAtlas engine review\n\n"
        f"Based on {BASE} with the reviewed engine and study changes.\n\n"
        f"Read the [decision](docs/v05/engine-selection.md) and [verification guide]({guide}). "
        "The public study evidence is in the hidden folder .cache/work/engine. "
        "Run the checks from this directory before generating any new files. "
        "The reports also open offline in a local browser and PDF reader.\n"
    )


def digest(file):
    with file.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def pack(dest, target, folder):
    sums = dest / "SHA256SUMS"
    files = sorted(f for f in dest.rglob("*") if f.is_file() and f != sums)
    for f in files:
        relative = f.relative_to(dest)
        require(not f.is_symlink(), "Unexpected link")
        require(
            not {"__pycache__", ".pytest_cache", ".venv", ".git", ".env", "models"}.intersection(
                relative.parts
            ),
            f"Unexpected {relative}",
        )
        require(
            f.suffix not in {".pyc", ".db", ".sqlite", ".sqlite3", ".key", ".pem"},
            f"Exclude {relative}",
        )
        if relative.parts[0] == ".cache":
            require(
                relative.parts[:2] == (".cache", "work") and f.suffix in {".json", ".tsv"},
                f"Exclude {relative}",
            )
    sums.write_text(
        "".join(f"{digest(f)}  {f.relative_to(dest)}\n" for f in files), encoding="utf8"
    )
    with ZipFile(target, "w", compression=ZIP_DEFLATED) as z:
        for file in [*files, sums]:
            row = ZipInfo(folder + "/" + file.relative_to(dest).as_posix(), (2026, 12, 16, 0, 0, 0))
            row.external_attr = (0o100755 if file.stat().st_mode & 0o111 else 0o100644) << 16
            z.writestr(row, file.read_bytes(), compress_type=ZIP_DEFLATED, compresslevel=6)
    print(target, len(files), target.stat().st_size, digest(target))


def archive(dest, reports):
    for ext in ("html", "pdf"):
        name = f"FunAtlas-Engine-Review.{ext}"
        shutil.copyfile(reports / name, dest / name)
    pack(dest, reports / "FunAtlas-Engine-Evidence.zip", "FunAtlas-engine")
    with tempfile.TemporaryDirectory(prefix="funatlas-quick-check-") as folder:
        small = Path(folder)
        for group in [*NAMES, "calls"]:
            shutil.copytree(dest / ROOT / group, small / ROOT / group)
        for name in ["grades.py", "decisions.py", "standalone.py", "results.json"]:
            shutil.copyfile(dest / "research/maker_workflows/engine" / name, small / name)
        (small / "README.md").write_text(
            "# FunAtlas engine audit\n\n"
            "Keep the hidden .cache folder. Run `python3 -I -B standalone.py` here with Python 3.13. "
            "No install, key, database or network is needed. The checks cover file integrity, "
            "masked answer panels, decision rules and DeepSeek receipt accounting. "
            "A held comparison failed at least one criterion.\n\n"
            "For the source code, retrieval windows, underlying record votes, "
            "historical replays, study plans and software tests, use FunAtlas-Engine-Evidence.zip. "
            "The tariff estimate excludes earlier data acquisition and client costs. "
            "The artificial tasks and AI votes do not establish human preference. "
            "Third-party works retain their respective rights.\n"
        )
        pack(small, reports / "FunAtlas-Engine-Audit.zip", "FunAtlas-audit")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("dest", type=Path)
    p.add_argument("--reports", type=Path)
    args = p.parse_args()
    assemble(args.dest)
    if args.reports:
        archive(args.dest, args.reports)
