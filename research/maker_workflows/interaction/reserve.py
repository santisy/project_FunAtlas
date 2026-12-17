"""Local commitment for a second representation test. Seal it before any control author starts."""

from __future__ import annotations

import argparse
from pathlib import Path

from research.maker_workflows.architecture import commit
from research.maker_workflows.architecture.common import check, digest, fingerprint, read, save
from research.maker_workflows.architecture.packet import root
from research.maker_workflows.architecture.requests import HOME

from .token_index import LAB, TOKENS

HERE = Path("research/maker_workflows/interaction")
DEST = LAB / "holdout"
LOCK = LAB / "lock.json"


def material():
    names = [
        HERE / f"{name}.py"
        for name in (
            "__init__",
            "token_index",
            "projection",
            "slates",
            "run",
            "reserve",
            "evaluate",
        )
    ]
    names.extend([HERE / "reserve.md", HERE / "assumptions.md", TOKENS / "manifest.json"])
    for kind in ("full", "client"):
        names.extend(LAB / kind / n for n in ("requests.json", "results.json", "pairs.json"))
    return dict(parent=commit.verify(), files={str(k): fingerprint(k) for k in names})


def verify():
    old = read(LOCK)
    check(old == material(), "Change to secondary plan")
    return digest(old)


def seal():
    packets = read(HOME / "controls/author.json")["authors"]
    check(all(not (root(t) / "events.log").exists() for t in packets.values()), "Author started")
    save(LOCK, material())
    print("Pre-author commitment", verify())


def export():
    verify()
    pins = read(HOME / "requests.json")

    def take(name):
        path = "controls/" + name + ".json"
        check(fingerprint(HOME / path) == pins[path], "Input mismatch")
        return read(HOME / path)

    spec = take("inputs")
    focus = take("focus")
    check(set(spec) == set(focus), "Scope")
    rows = {
        k: dict(
            query=r["query"],
            genre=r["genre"],
            parts=focus[k]["parts"],
            search=focus[k]["search"],
        )
        for k, r in spec.items()
    }
    save(DEST / "requests.json", rows)
    print("Unlabeled cases", len(rows), digest(rows))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("action", choices=["seal", "check", "input"])
    name = ap.parse_args().action
    if name == "seal":
        seal()
    elif name == "input":
        export()
    else:
        print("Verified", verify())
