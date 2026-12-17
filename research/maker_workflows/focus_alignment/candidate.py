"""Check a narrow fix in a temporary release without changing the study executables."""

import argparse
import subprocess
from contextlib import contextmanager
from difflib import unified_diff
from pathlib import Path
from shutil import copyfile

from research.maker_workflows.architecture.common import check, digest, fingerprint, save_bytes
from research.maker_workflows.architecture.studio_check import tree
from research.maker_workflows.engine.check_suite import run

HERE = Path("research/maker_workflows/focus_alignment")
OUT = Path(".cache/work/focus_alignment")
ENGINE = Path("src/funatlas/studio/token_search.py")
TEST = Path("tests/studio/test_interaction_aligned.py")
OLD = """            needs = [
                scores[question]
                + (scores[term] + scores[plan.search[min(j, len(plan.search) - 1)]]) / 2
                for j, term in enumerate(plan.parts)
            ]"""
NEW = """            # Either column can be shared. Expand its sole entry for the other need.
            clauses, alternates = plan.parts, plan.search
            if len(clauses) not in (1, 2) or len(alternates) not in (1, 2):
                raise ValueError("Expected a clause and a search phrase per need")
            needs = [
                scores[question]
                + (scores[clauses[i % len(clauses)]] + scores[alternates[i % len(alternates)]]) / 2
                for i in range(max(len(clauses), len(alternates)))
            ]"""


def changes():
    raw = ENGINE.read_text()
    check(raw.count(OLD) + raw.count(NEW) == 1, "Engine differs")
    before, after = raw.replace(NEW, OLD), raw.replace(OLD, NEW)
    patch = "".join(
        unified_diff(
            before.splitlines(True),
            after.splitlines(True),
            fromfile=f"a/{ENGINE}",
            tofile=f"b/{ENGINE}",
        )
    )
    save_bytes(OUT / "alignment.patch", patch.encode())
    return before, after


@contextmanager
def working(version):
    with tree() as dest:
        original, changed = changes()
        (dest / ENGINE).write_text(original if version == "before" else changed)
        copyfile(HERE / "aligned.py", dest / TEST)
        records = {str(p): fingerprint(dest / p) for p in (TEST, ENGINE)}
        print(version, digest(records), flush=True)
        if version == "after":
            subprocess.run(["ruff", "check", ENGINE, TEST], check=True, cwd=dest)
            subprocess.run(["ruff", "format", "--check", ENGINE, TEST], check=True, cwd=dest)
        yield dest


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("version", choices=["before", "after"])
    selected = parser.parse_args().version
    with working(selected) as dest:
        run(
            "focus-" + selected,
            [str(TEST), "tests/studio/test_interaction_tools.py"],
            cwd=dest,
        )
