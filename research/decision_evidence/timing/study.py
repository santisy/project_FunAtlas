"""Compare decision opportunities in four recorded scenarios without learning a player model."""

from __future__ import annotations

import gzip
import json
from hashlib import sha256
from pathlib import Path

from ..questions.study import BASE
from ..secondary import file_hash, require
from .capture import VARIANTS, board, check_tape, read_tape
from .oracle import Turn, summary

PLAN = "49f39a84b5811fd6a8fafa785a7de1ff3332de74d6a2b03545b9680520fe83c8"
HOME = Path(__file__).parent
NAMES = (*VARIANTS, "sky-5", "sky-6")


def table(name):
    """Buttons remain fixed positions. Repeating a number can play a different card."""
    noodle = name in VARIANTS
    path = BASE / (name + ("-chromium" if noodle else "") + ".json.gz")
    raw = gzip.decompress(path.read_bytes())
    data = json.loads(raw)
    readings = {}
    if noodle:
        readings = check_tape(data, name)
        other = read_tape(name, "webkit", True)
        sample = check_tape(other, name, partial=True)
        require(
            sample["states"] == 36
            and sample["terminal"] == 8
            and all(data["nodes"][p] == v for p, v in other["nodes"].items()),
            "Changed WebKit comparison",
        )
        readings["sample"] = sample
    public = {}
    for p, row in data["nodes"].items():
        outcome = row["result"]
        if noodle:
            value = sum(board(name, row["board"]).credit)
            won = outcome == "Two happy cats!"
        else:
            value = row["distance"]
            if not row["menu"]:
                require((value >= 22) == (outcome == "delivered"), "Flight outcome")
            won = outcome == "delivered"
        actions = tuple(str(i) for i in range(1, len(row["menu"]) + 1))
        public[tuple(p)] = Turn(value, actions, won if not actions else None)
    return public, dict(source=sha256(raw).hexdigest(), build=data["build"], checks=readings)


def run():
    require(file_hash(HOME / "plan.md") == PLAN, "Changed timing plan")
    titles = {}
    for name in NAMES:
        states, provenance = table(name)
        horizon = max(map(len, states))
        counts = summary(states, horizon)
        titles[name] = dict(**provenance, **counts, horizon=horizon)
    return dict(plan=PLAN, tables=titles)


if __name__ == "__main__":
    from ..common import save

    result = run()
    save(BASE / "timing.json", result)
    for name, r in result["tables"].items():
        print(name, r["wins"], r["failures"], r["closing_move"], r["same_suffix"])
        for h, record in r["profiles"].items():
            print(h, record["statuses"], record["equal"], record["wins"], record["losses"])
        print(r["examples"])
