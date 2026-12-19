"""Repeat every recorded three-step ending from the same two-click prefix in the noodle game."""

from __future__ import annotations

import argparse
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory

from research.decision_evidence.timing import reader
from scripts.companion.browser import Grant, Options, launch, protocol
from scripts.companion.routes import explain_loss, explore, reachability

from .meter import HERE, save

NAMES = {"Egg": "egg", "Fish cake": "fish", "Scallion": "greens", "Chili": "chili"}
START = "22"
CONFIG = Grant(
    Path("eval/quick/trial/slot-2/final/game"),
    Path("eval/diner/assets"),
    Options(starts=32, depth=5),
)


def check():
    expected = reader.rows("neighbors")

    def seq(path):
        return tuple(
            NAMES[expected[path[:i]]["options"][int(slot) - 1]["miso"]]
            for i, slot in enumerate(path)
        )

    endings = {
        seq(path): path for tail in product("1234", repeat=3) if (path := START + "".join(tail))
    }
    if len(endings) != 64:
        raise ValueError("Expected all 64 endings.")
    tree = {}
    results = []
    with TemporaryDirectory() as folder:
        dest = Path(folder) / "grant"
        game = CONFIG.copy(dest)
        for offset in (0, 32):
            with launch(dest, CONFIG.settings) as driver:
                opts = protocol(CONFIG.settings, driver.engine)
                run = explore(driver, CONFIG.settings, repeat=list(endings)[offset : offset + 32])
            if run.fault or any(r.interruption for r in run.routes):
                raise ValueError(run.summary())
            for key, f in run.tree.items():
                if key in tree and tree[key] != f:
                    raise ValueError("The batches disagree at a shared position.")
                tree[key] = f
            for r in run.routes:
                path = endings[r.path]
                if (r.outcome == "won") != bool(expected[path]["wins"]):
                    raise ValueError("The live outcome differs from the recorded menu.")
                results.append(dict(slots=path, **r.public()))
            print("Verified", len(results), "endings.", flush=True)
    prefix = seq(START)
    subset = {
        path[len(prefix) :]: frame for path, frame in tree.items() if path[: len(prefix)] == prefix
    }
    score = reachability(subset)
    winning = [r["slots"] for r in results if r["phase"] == "won"]
    if winning != ["22441"] or len(subset) != 85 or score[()].gaps != 0:
        raise ValueError("Unexpected ending count or missing continuation.")
    for record in results:
        path = record["slots"]
        if record["phase"] == "won":
            continue
        local = seq(path)[len(prefix) :]
        d = explain_loss(subset, score, local)
        move = next(i for i in range(1, len(path) + 1) if not expected[path[:i]]["wins"])
        if d["move"] + len(prefix) != move:
            raise ValueError("The latest recovery point is wrong.")
        record["last_chance"] = move
    return dict(
        runtime=game,
        protocol=opts,
        prefix=START,
        positions=len(subset),
        winners=winning,
        losses_checked=len(results) - len(winning),
        browser_starts=2 * len(results),
        scope="Every ending after the first two recorded slot choices. Other starts are outside this check.",
        routes=results,
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=HERE / "browser-check.json")
    args = p.parse_args()
    save(args.out, check())


if __name__ == "__main__":
    main()
