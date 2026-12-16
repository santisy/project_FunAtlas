"""Verify archive entries and replay the separately sealed exploratory writer study."""

from pathlib import Path

from ..host import digest, verify
from . import protocol as p
from . import run

RESULT = "0f6f5cc50fe0885fc5bb440f9646a108781065d7076854e9ab4940d17efc47e1"
RECORDS = (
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
        "docs/v04/deliberate-plan.md",
        *(str(p.ROOT / f"{key}.json") for key in RECORDS),
        str(p.ROOT / "results.md"),
        *(
            str(p.STUDY / name)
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
    verify(digest(result) == RESULT, "Changed exploratory writer study")
    return result
