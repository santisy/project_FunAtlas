"""Compose the reviewed v0.3 delta with the immutable research edition."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory

from .catalog import BUNDLE
from .pack import PARTS, Pack, edition, load

DEPTH = BUNDLE.parent / "depth"
APPEND = ("batches.jsonl", "notes.jsonl", "transitions.jsonl")
CURRENT = "deckbuilding-v03"


def materialize(target: Path, delta: Path = DEPTH) -> None:
    metadata = json.loads((delta / "manifest.json").read_bytes())
    if metadata["base"] != edition(BUNDLE):
        raise ValueError("Data delta belongs to a different source edition")
    for name in PARTS:
        data = (BUNDLE / name).read_bytes()
        if name in APPEND:
            data = data.rstrip(b"\n") + b"\n" + (delta / name).read_bytes()
        if name == "plan.json":
            plan = json.loads(data)
            plan["games"].extend(metadata["games"])
            plan["pack"] = CURRENT
            data = (json.dumps(plan, indent=2) + "\n").encode()
        with (target / name).open("xb") as output:
            output.write(data)


def current_pack(delta: Path = DEPTH) -> Pack:
    # Reuse all cross-file checks without modifying the published base or duplicating the catalog.
    with TemporaryDirectory() as temp:
        materialize(Path(temp), delta)
        return load(Path(temp))
