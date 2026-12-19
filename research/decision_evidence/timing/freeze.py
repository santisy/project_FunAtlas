"""Copy only the reviewed, self-contained browser data, using deterministic compression."""

from __future__ import annotations

import gzip

from research.maker_workflows.architecture.common import save_bytes

from ..common import WORK, check, fingerprint, read
from ..questions.study import BASE
from .capture import VARIANTS, check_tape


def freeze():
    records = []
    for rule in VARIANTS:
        known = {}
        for engine, tail in (("chromium", ""), ("webkit", "-sample"), ("webkit", "-victories")):
            key = f"{rule}-{engine}{tail}.json"
            path = WORK / "timing" / key
            body = read(path)
            check(engine == body["engine"] and not path.is_symlink(), "Browser mismatch")
            metrics = check_tape(body, rule, partial=bool(tail))
            check(
                set(body)
                == {
                    "build",
                    "rule",
                    "engine",
                    "version",
                    "sample",
                    "sequences",
                    "repeated",
                    "nodes",
                },
                "Unknown record",
            )
            for node in body["nodes"].values():
                check(set(node) == {"board", "left", "menu", "result"}, "Unknown field")
                for entry in node["board"]:
                    check(set(entry) == {"label", "text"}, "Unknown order")
                for item in node["menu"]:
                    check(set(item) == {"label", "text", "disabled"}, "Unknown button")
            if tail:
                check(
                    all(known[p] == r for p, r in body["nodes"].items()),
                    "Independent browser disagreement",
                )
            else:
                known = body["nodes"]
            records.append((path, BASE / (key + ".gz"), metrics["states"]))
    for source, target, n in records:
        save_bytes(target, gzip.compress(source.read_bytes(), compresslevel=9, mtime=0))
        print(source.name, n, fingerprint(source))


if __name__ == "__main__":
    freeze()
