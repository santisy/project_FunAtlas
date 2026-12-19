"""Rebuild the private committed results with no provider, refresh or body dumps."""

from __future__ import annotations

import os
import subprocess
import sys

from .common import WORK, check, fingerprint, save

STAGES = (
    "author",
    "frame",
    "extraction",
    "assignment",
    "diagnostic",
    "decisions",
    "masked",
    "results",
    "context --archive",
    "integrity",
    "transfer.corpus",
    "transfer.writers",
    "transfer.expand",
    "transfer.labels",
    "transfer.verify",
    "transfer.retrieve",
    "transfer.select",
    "transfer.applicability",
    "transfer.fit_audit",
    "transfer.scores",
    "transfer.full",
    "transfer.replication author",
    "transfer.replication blind",
    "transfer.replication check",
    "transfer.replicate_scores",
    "transfer.plan_search plan",
    "transfer.plan_search rank",
    "transfer.full_select",
    "transfer.full_fit",
    "transfer.full_audit",
    "transfer.final_scores",
    "transfer.continuation",
    "transfer.outcomes blind",
    "transfer.outcomes judge",
    "transfer.outcomes fidelity",
    "transfer.outcomes read",
    "transfer.outcome_scores",
    "lab.examples --archive",
    "lab.browser",
    "lab.trajectory",
    "lab.path_stress",
)

DRIVER = """
import runpy, sys
def deny_network(event, args):
    if event in {"socket.connect", "socket.getaddrinfo", "socket.sendto"}:
        raise RuntimeError("External calls are disabled during replay")
sys.addaudithook(deny_network)
sys.argv.pop(0)
runpy.run_module("research.decision_evidence." + sys.argv[0], run_name="__main__")
"""


def commitments():
    paths = sorted((WORK / "locks").glob("*.json"))
    check(len(paths) >= 78, "Private study commitments required")
    return {p.stem: fingerprint(p) for p in paths}


def run():
    environment = {k: os.environ[k] for k in ("PATH", "HOME", "LANG") if k in os.environ}
    environment.update(PYTHONNOUSERSITE="1", OPENBLAS_NUM_THREADS="1", PYTHONPATH="src:.")
    before = commitments()
    failures = []
    for i, step in enumerate(STAGES, 1):
        print(f"{i}/{len(STAGES)} {step}", flush=True)
        result = subprocess.run(
            [sys.executable, "-c", DRIVER, *step.split()],
            capture_output=True,
            env=environment,
            check=False,
        )
        if result.returncode:
            failures.append(step)
            print("Stage failed. Check the private inputs.", flush=True)
    check(not failures, f"Failed replay steps {failures}")
    check(before == commitments(), "Commitments changed")
    save(WORK / "replay.json", dict(stages=list(STAGES), sealed=before))


if __name__ == "__main__":
    run()
