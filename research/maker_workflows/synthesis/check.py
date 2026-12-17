"""Reproduce a clean studio suite without importing unrelated local capture or audit work."""

from contextlib import contextmanager
from pathlib import Path
from shutil import copyfile

from research.maker_workflows.engine import check_suite

from .cohort import HERE

TESTS = (
    "playing_titles",
    "evidence_brief",
    "player_panel",
    "player_desk",
    "synthesis_protocol",
    "design_challenge",
    "choice_audit",
    "evidence_map",
)


def sources():
    yield from (
        f
        for f in HERE.rglob("*")
        if f.is_file()
        and f.suffix
        in {".py", ".js", ".cjs", ".css", ".html", ".md", ".patch", ".txt", ".json", ".tsv"}
    )
    for name in TESTS:
        yield Path("tests/studio") / f"test_{name}.py"
    for path in (Path("docs/v05/player-research.md"),):
        if path.is_file():
            yield path


@contextmanager
def tree(*, include_models=True):
    with check_suite.release_tree(include_models=include_models) as out:
        for path in sources():
            if path.is_symlink() or not path.is_file():
                raise ValueError("Only regular files are accepted")
            (out / path).parent.mkdir(parents=True, exist_ok=True)
            copyfile(path, out / path)
        yield out


if __name__ == "__main__":
    with tree() as dest:
        check_suite.run("suite-player-desk", ["tests/studio"], cwd=dest, coverage=True)
