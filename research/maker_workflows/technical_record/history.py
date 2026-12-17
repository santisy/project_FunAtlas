"""Verify original study editions in a separate, read-only process after product changes."""

from __future__ import annotations

import importlib
import json
import subprocess
import sys
from pathlib import Path

from research.maker_workflows.architecture.common import check, digest, fingerprint, read, save

HERE = Path("research/maker_workflows/technical_record")
ARCHIVE = Path(".cache/work/technical_record")
MATERIAL = Path(".cache/work/maker_lab")
HELD = "7e09011582d9415370f3b6691f83ce5d690e562312cb50a6e3811936947ed446"
VERSIONS = ("investigation_mcp", "token_search")
CHECKS = (
    "architecture.commit",
    "interaction.reserve",
    "interaction.reading_trial",
    "verdict.order",
    "relations.supplement",
    "interaction.reduction",
    "maker_lab.registration",
    "reading_cost.trials",
    "query_forms.experiment",
    "witness_audit.screen",
    "witness_audit.verification",
    "change_pairs.link",
    "paired_search.design",
    "scope_routing.compare",
    "decision_questions.challenge",
    "query_runtime.measure",
    "review_roles.roles",
    "eligibility.replay",
    "readiness.audit",
)
OVERRIDES = {"interaction.reduction": "lock", "paired_search.design": "check_lock"}


def historical_files():
    lock = read(MATERIAL / "study/lock.json")
    check(digest(lock) == HELD, "Unexpected study root")
    sources = {}
    for name in VERSIONS:
        path = Path("src/funatlas/studio") / (name + ".py")
        old = MATERIAL / "committed" / HELD / path
        check(old.is_file() and not old.is_symlink(), "Missing archived implementation")
        check(fingerprint(old) == lock["plan"]["materials"][str(path)], "Digest mismatch")
        sources[path] = old
    return sources


def evidence():
    from funatlas.studio import investigation_mcp, token_search

    for name, module in zip(VERSIONS, (investigation_mcp, token_search), strict=True):
        path = Path("src/funatlas/studio") / (name + ".py")
        check(Path(module.__file__).resolve() == path.resolve(), "Unexpected Python path")
        check(fingerprint(path) == fingerprint(historical_files()[path]), "Version mismatch")
    checks = {}
    for name in CHECKS:
        plugin = importlib.import_module("research.maker_workflows." + name)
        checks[name] = getattr(plugin, OVERRIDES.get(name, "verify"))()
    check(checks["maker_lab.registration"] == HELD, "Unexpected protocol")
    print(json.dumps(checks, sort_keys=True))


def isolated(overlays):
    """Only expose these two earlier files within this process tree. No host edits."""
    cwd = Path.cwd()
    command = [
        "/usr/bin/bwrap",
        "--unshare-all",
        "--die-with-parent",
        "--new-session",
        "--clearenv",
        "--setenv",
        "PATH",
        "/usr/bin:/bin",
        "--setenv",
        "HOME",
        "/tmp",
        "--setenv",
        "LC_ALL",
        "C.UTF-8",
        "--setenv",
        "OPENBLAS_NUM_THREADS",
        "1",
        "--setenv",
        "HF_HUB_OFFLINE",
        "1",
        "--setenv",
        "TRANSFORMERS_OFFLINE",
        "1",
        "--ro-bind",
        "/",
        "/",
        "--tmpfs",
        "/tmp",
        "--proc",
        "/proc",
        "--dev",
        "/dev",
        "--chdir",
        str(cwd),
    ]
    for actual, original in overlays.items():
        check(not actual.is_symlink() and actual.is_file(), "Missing tracked file")
        command.extend(["--ro-bind", str(original.resolve()), str(actual.resolve())])
    entry = "import sys; sys.path.insert(0,'.'); from research.maker_workflows.technical_record.history import evidence; evidence()"
    command.extend(["--", sys.executable, "-IB", "-c", entry])
    result = subprocess.run(command, check=True, env={}, stdout=subprocess.PIPE, timeout=240)
    return json.loads(result.stdout)


def record():
    versions = historical_files()
    record = isolated(versions)
    manifest = ARCHIVE / "source-checks.json"
    if not manifest.exists():
        check(
            all(fingerprint(p) == fingerprint(old) for p, old in versions.items()),
            "Archive was late",
        )
        check(record == isolated({}), "Host and archived study versions differ")
        save(manifest, record)
        manifest.chmod(0o400)
    check(read(manifest) == record, "A registered implementation or material changed")
    print("Verified original study sources", len(record), digest(record), flush=True)


if __name__ == "__main__":
    record()
