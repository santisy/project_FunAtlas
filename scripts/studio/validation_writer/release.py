"""Verify archive entries and replay the separately sealed independent writer study."""

from pathlib import Path

from ..host import digest, verify
from . import protocol as p
from . import run

RESULT = "d551365abe6ebd81e15036f5ef111e077eab7cd9bb6584fcbfe91e5a53b18bad"
RECORDS = (
    "cases",
    "contexts",
    "assignment",
    "registration",
    "calls",
    "panels",
    "sealed",
    "review-a",
    "review-b",
    "report",
)


def verify_release(pack, source):
    expected = {
        "src/funatlas/studio/deliberate.py",
        "docs/v04/validation-writer-plan.md",
        *(str(p.ROOT / f"{key}.json") for key in RECORDS),
        str(p.ROOT / "results.md"),
        *(
            str(p.SCRIPTS / name)
            for name in (
                "__init__.py",
                "test_study.py",
                "release.py",
                "protocol.py",
                "run.py",
                "report.py",
            )
        ),
    }
    for name in expected:
        verify(source.get(name) == Path(name).read_bytes(), f"Incorrect study archive entry {name}")
    result = run.execute("check", p.ROOT, pack)
    verify(digest(result) == RESULT, "Changed independent writer study")
    return result
