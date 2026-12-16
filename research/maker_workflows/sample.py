"""Validate independent maker briefs without revealing their text during development."""

import argparse
import json
from hashlib import sha256
from pathlib import Path

from funatlas.studio.reader import no_duplicates
from research.label_recovery.panel import check, same_or_new

PUBLIC = Path(__file__).parent
PRIVATE = Path(".cache/v05/maker-workflows/blind")
PROTOCOL = PUBLIC / "protocol.md"
SAMPLE = PUBLIC / "sample.json"
GROUPS = ("deckbuilder", "puzzle", "management", "idle", "arcade", "tabletop")
AUTHORS = ("first", "second")
LIMITS = {
    "brief": (100, 470),
    "question": (45, 250),
    "observation": (45, 215),
    "follow_up": (30, 245),
    "criterion": (80, 310),
}


def validate(raw):
    try:
        rows = [json.loads(line, object_pairs_hook=no_duplicates) for line in raw.splitlines()]
    except (ValueError, TypeError, RecursionError):
        raise ValueError("Invalid blinded sample encoding") from None
    check(len(rows) == len(GROUPS), "Incomplete author file")
    for i, (genre, row) in enumerate(zip(GROUPS, rows, strict=True), 1):
        check(
            isinstance(row, dict) and row.keys() == {"genre", *LIMITS} and row["genre"] == genre,
            f"Invalid maker case schema at position {i}",
        )
        for name, (minimum, maximum) in LIMITS.items():
            text = row[name]
            check(
                isinstance(text, str)
                and text == text.strip()
                and minimum <= len(text) <= maximum
                and text.isprintable(),
                f"Invalid {name} at position {i}",
            )
    return rows


def manifest(folder):
    files = {}
    seen = set()
    for name in AUTHORS:
        src = folder / f"{name}.jsonl"
        check(src.resolve() == src.absolute() and src.is_file(), "Missing or linked author file")
        if folder == PRIVATE:
            check(
                not src.stat().st_mode & 0o077 and src.stat().st_nlink == 1, "Exposed author input"
            )
        raw = src.read_bytes()
        rows = validate(raw)
        for row in rows:
            fingerprint = sha256(row["brief"].casefold().encode()).digest()
            check(fingerprint not in seen, "Repeated game brief")
            seen.add(fingerprint)
        files[name] = dict(sha256=sha256(raw).hexdigest(), bytes=len(raw), rows=len(rows))
    return {
        "format": "funatlas-maker-workflows-1",
        "protocol": sha256(PROTOCOL.read_bytes()).hexdigest(),
        "authors": files,
        "cases": len(seen),
        "groups": list(GROUPS),
    }


def verify(*, record=False, folder=PRIVATE):
    info = manifest(folder)
    raw = (json.dumps(info, indent=2, sort_keys=True) + "\n").encode()
    if record:
        check(folder == PRIVATE and not SAMPLE.is_symlink(), "Invalid sample registration")
        same_or_new(SAMPLE, raw)
    check(not SAMPLE.is_symlink() and SAMPLE.read_bytes() == raw, "Maker sample changed")
    return info


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--record", action="store_true")
    print(verify(**vars(cli.parse_args())))
