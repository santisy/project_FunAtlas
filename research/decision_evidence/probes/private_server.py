"""Stage runtime Python sources only in an empty workspace for a playtest call."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

from mcp import Client, StdioServerParameters

from ..common import check, digest

# Read the local import closure in a clean interpreter. Copy no tests, ledgers or playthroughs.
IMPORTS = """
import json,sys
from pathlib import Path
from research.decision_evidence.lab import __main__,server
if "--series" in sys.argv:
    from research.decision_evidence.memory import tools
print(json.dumps(sorted({
    str(Path(f).resolve().relative_to(Path.cwd().resolve()))
    for key,mod in sys.modules.items()
    if key.split('.')[0] in {'research','scripts','funatlas'}
    if (f:=getattr(mod,'__file__',None))
})))
"""


def stage(folder: Path, *, series=False):
    folder.mkdir(mode=0o700)
    root = Path.cwd()
    discovery = folder.with_name(folder.name + "-discovery")
    discovery.mkdir(mode=0o700)
    output = subprocess.run(
        [sys.executable, "-c", IMPORTS, *(["--series"] if series else [])],
        cwd=root,
        env=dict(
            HOME=str(discovery),
            PATH="/usr/bin:/bin",
            LANG="C.UTF-8",
            OPENBLAS_NUM_THREADS="1",
            PYTHONNOUSERSITE="1",
            PYTHONPATH=os.pathsep.join((str(root), str(root / "src"))),
        ),
        capture_output=True,
        check=True,
        timeout=90,
    )
    files = json.loads(output.stdout)
    for key in files:
        source = root / key
        check(
            key.startswith(("research/", "scripts/", "src/funatlas/"))
            and source.resolve() == source
            and source.suffix == ".py"
            and source.is_file(),
            "Unexpected import",
        )
        dest = folder / key
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(source.read_bytes())
    probes = folder / "research" / "decision_evidence" / "probes"
    check(
        {x.name for x in probes.iterdir()} == {"__init__.py", "explore.py", "profile.py"},
        "Extra modules",
    )
    check(all(f.is_dir() or f.suffix == ".py" for f in folder.rglob("*")), "Data in workspace")
    memory = probes.with_name("memory")
    if series:
        check(
            {x.name for x in memory.iterdir()} == {"__init__.py", "series.py", "tools.py"},
            "Extra memory modules",
        )
    else:
        check(not memory.exists(), "Unexpected series code")
    return dict(paths=digest(files), modules=len(files))


def profile(root: Path, home: Path, *, series=False):
    home.mkdir(mode=0o700)
    args = [
        "-i",
        "LANG=C.UTF-8",
        "HOME=" + str(home),
        "PATH=/usr/bin:/bin",
        "OPENBLAS_NUM_THREADS=1",
        "PYTHONNOUSERSITE=1",
        "PYTHONDONTWRITEBYTECODE=1",
        "PYTHONPATH=" + os.pathsep.join((str(root), str(root / "src"))),
        sys.executable,
        "-m",
        "research.decision_evidence.lab",
        "--linked",
        "--series" if series else "--probe",
    ]
    parameters = StdioServerParameters(command="/usr/bin/env", args=args, cwd=root)
    return Client(parameters, read_timeout_seconds=90)
