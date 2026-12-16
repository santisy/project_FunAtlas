"""Replay the registered first-turn study against the source archive's exact bytes."""

from pathlib import Path

from ..host import digest, verify
from . import protocol as p
from . import report, run

# Canonical digest of the report generated after the two independent files were sealed.
RESULT = "3b09c3126bc38a7872f4d5f4c2de4636a329cd95e9e62b11193c319e60b0fdf0"
RECORDS = (
    "assignment",
    "registration",
    "cases",
    "calls",
    "contexts",
    "panels",
    "sealed",
    "review-a",
    "review-b",
    "report",
)


def verify_release(pack, source):
    locked, jobs = p.verified(p.ROOT)
    paths = {
        *locked["files"],
        *(str(p.ROOT / f"{name}.json") for name in RECORDS),
        str(p.ROOT / "results.md"),
        *(str(p.SCRIPTS / name) for name in ("__init__.py", "test_study.py", "release.py")),
    }
    for name in paths:
        verify(source.get(name) == Path(name).read_bytes(), f"Incorrect study archive entry {name}")
    verify(pack.revision == locked["dataset"], "Incorrect evidence pack")
    tape = run.Tape(p.ROOT, locked)
    original = p.read(p.ROOT / "contexts.json")
    manifest, inputs = run.plans(pack, tape, jobs, locked, previous=original)
    verify(manifest == original, "Study context drift")
    states, panels = run.answers(tape, jobs, inputs)
    verify(panels == p.read(p.ROOT / "panels.json"), "Changed masked panels")
    sealed = {
        "contexts": digest(manifest),
        "calls": digest(tape.calls),
        "states": states,
        "panels_sha256": digest(panels),
    }
    verify(sealed == p.read(p.ROOT / "sealed.json"), "Changed study outputs")
    result = report.summarize(p.ROOT, jobs, manifest, sealed, panels, tape.calls)
    verify(
        digest(result) == RESULT == digest(p.read(p.ROOT / "report.json")),
        "First-turn results changed",
    )
    return result
