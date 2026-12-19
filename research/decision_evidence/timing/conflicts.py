"""Independent recipient check for each distinct first closed noodle branch."""

from __future__ import annotations

import gzip
import json
from collections import Counter, defaultdict

from ..questions.study import BASE
from ..secondary import digest, file_hash, require
from .capture import VARIANTS, board, check_tape, read_tape
from .oracle import direct
from .study import HOME, table

PLAN = "449fe50c04082e04c7f85568cbac217ce773f055344a6dc1e4256772357b7902"


def check_wins(name, tape):
    path = BASE / f"{name}-webkit-victories.json.gz"
    victories = json.loads(gzip.decompress(path.read_bytes()))
    checks = check_tape(victories, name, partial=True)
    require(
        checks["engine"] == "webkit"
        and checks["terminal"] == checks["won"] == 30
        and all(tape["nodes"][p] == row for p, row in victories["nodes"].items()),
        "Changed winning inputs",
    )
    return checks


def classify(name):
    tape = read_tape(name)
    checks = check_wins(name, tape)
    table_rows, _ = table(name)
    _, routes = direct(table_rows, 1)
    endings = {p: board(name, r["board"]).needed for p, r in tape["nodes"].items() if r["result"]}
    grouped = Counter("".join(r["failed"]) for r in routes.values() if not r["success"])
    losses = Counter()
    causes = Counter()
    depths = defaultdict(Counter)
    record = {}
    for path, n in sorted(grouped.items(), key=lambda kv: (len(kv[0]), kv[0])):
        group = {p: t for p, t in endings.items() if p.startswith(path)}
        require(len(group) == n and all(x or y for x, y in group.values()), "No closed branch")
        done = [sorted(k for k, t in group.items() if not t[i]) for i in range(2)]
        label = {
            (True, True): "together",
            (False, True): "miso",
            (True, False): "nori",
            (False, False): "both",
        }[tuple(bool(s) for s in done)]
        record[path] = dict(
            cause=label,
            endings=n,
            miso=done[0][0] if done[0] else None,
            nori=done[1][0] if done[1] else None,
        )
        losses[label] += n
        causes[label] += 1
        depths[str(len(path))][label] += 1
    require(sum(losses.values()) == 994, "Dropped losses")
    return dict(
        webkit=checks,
        edges=dict(causes),
        losses=dict(losses),
        depths={k: dict(v) for k, v in depths.items()},
        rows=record,
        receipt=digest(record),
    )


def run():
    require(file_hash(HOME / "conditions.md") == PLAN, "Changed conjunction plan")
    return dict(plan=PLAN, tables={name: classify(name) for name in VARIANTS})


if __name__ == "__main__":
    from ..common import save

    stats = run()
    save(BASE / "conflicts.json", stats)
    for name, item in stats["tables"].items():
        print(name, item["edges"], item["losses"], item["depths"])
