"""Prepare an optional local read model for the frozen lexical research profile."""

from __future__ import annotations

import argparse
import json
import os
import stat
from contextlib import closing, suppress
from hashlib import sha256
from pathlib import Path
from tempfile import NamedTemporaryFile

from ..common import HERE, REVISION, WORK, check, digest, fingerprint, raw

ROOT = HERE.parents[1]
PIN = "e8c952efaf3f84567f10db6a5ea7ad9eebd0be115adfe5334adb7732b9271f9c"
SIZE = 20_691_594
FILE = WORK / "lexical" / f"{PIN}.json"
GUIDE = "Verify the checkout and run python -m research.decision_evidence.lab.prepared first."
GUARDS = (
    "scripts/studio/field/release.py",
    "scripts/studio/field/selection.py",
    "research/data_recovery/news_inventory.py",
    "research/design_knowledge/casebook.py",
    "research/decision_evidence/transfer/corpus.py",
    "research/decision_evidence/transfer/full.py",
    "research/decision_evidence/annotations/context-decisions.tsv",
    "research/decision_evidence/annotations/scope.tsv",
    "research/decision_evidence/context.json",
    "research/decision_evidence/context.py",
    "research/decision_evidence/evidence/integrity.json",
    "research/decision_evidence/lab/library.py",
)


def inputs(root: Path):
    """Changes to data, review dispositions or screen invalidate the read model."""
    paths = [root / k for k in GUARDS]
    data = root / "src/funatlas/data"
    for name in ("studio", "depth", "field", "v05"):
        folder = data / name
        check(not folder.is_symlink(), GUIDE)
        paths.extend(
            path for path in sorted(folder.glob("*")) if path.suffix in {".json", ".jsonl", ".gz"}
        )
    files = {}
    for path in paths:
        check(
            path.resolve() == path.absolute()
            and path.is_file()
            and path.stat().st_size <= 24 << 20,
            GUIDE,
        )
        files[path.relative_to(root).as_posix()] = fingerprint(path)
    return digest(files)


def serialize(book):
    """Only the released lexical corpus and the evidence needed to render citations."""
    check(book.pack is not None and book.pack.revision == REVISION, GUIDE)
    return raw(
        dict(
            schema=1,
            edition=REVISION,
            inputs=inputs(ROOT),
            apps=sorted(book.apps),
            docs=book.docs,
            items={key: book.item(key) for key in sorted(book.allowed)},
            grades=book.grades,
            more=book.more,
        )
    )


def read_bytes(path):
    check(path.absolute() == path.resolve(), GUIDE)
    info = path.stat(follow_symlinks=False)
    check(stat.S_ISREG(info.st_mode) and info.st_size == SIZE, GUIDE)
    with path.open("rb") as handle:
        body = handle.read(SIZE + 1)
    check(len(body) == SIZE and sha256(body).hexdigest() == PIN, GUIDE)
    return body


def restore():
    try:
        # Read the checked bytes once. Never reopen the name to parse the payload.
        body = read_bytes(FILE)
        data = json.loads(body)
        check(
            data["schema"] == 1 and data["edition"] == REVISION and data["inputs"] == inputs(ROOT),
            GUIDE,
        )
        return data
    except (OSError, ValueError, RuntimeError):
        raise ValueError(GUIDE) from None


def install(body):
    check(len(body) == SIZE and sha256(body).hexdigest() == PIN, GUIDE)
    check(FILE.absolute() == FILE.resolve(), GUIDE)
    folder = FILE.parent
    folder.mkdir(parents=True, mode=0o700, exist_ok=True)
    if not FILE.exists():
        with NamedTemporaryFile(dir=folder) as tmp:
            tmp.write(body)
            tmp.flush()
            # Concurrent preparers can only publish identical pinned bytes.
            with suppress(FileExistsError):
                os.link(tmp.name, FILE)
    check(read_bytes(FILE) == body, GUIDE)


def prepare():
    from .library import Released

    check(not os.getenv("FUNATLAS_PROJECT") and not os.getenv("FUNATLAS_UPDATE"), GUIDE)
    with closing(Released()) as book:
        install(serialize(book))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--verify", action="store_true", help="Check the local file without writing")
    try:
        if not cli.parse_args().verify:
            prepare()
        inventory = restore()
    except (OSError, ValueError) as err:
        cli.error(str(err))
    print("Verified", len(inventory["items"]), "readable sources in", FILE)
