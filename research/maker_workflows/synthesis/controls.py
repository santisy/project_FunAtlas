"""Run the existing target questions and minimal edits without exposing the target in any prompt."""

import argparse

from research.maker_workflows.engine import exposure, semantic

from .cohort import ROOT, immutable, read, require
from .meter import SCALE
from .routes import run

BASE = ROOT / "controls"


def cases():
    primary = {q: r for q, r in exposure.population().items() if r["stratum"] == "target"}
    secondary = {
        "m" + q: r for q, r in semantic.tasks().items() if r["stratum"] in ("target", "edit")
    }
    items = {**primary, **secondary}
    require(
        len(items) == 60 and sum(t["stratum"] == "target" for t in items.values()) == 48,
        "Unexpected controls",
    )
    return items


def questions(items):
    return {
        q: dict(genre=t["genre"], question=t["question"], kind="account") for q, t in items.items()
    }


def report(items):
    windows = read(BASE / "windows.json")
    answers = read(BASE / "answers.json")
    results = {}
    for arm, rows in windows.items():
        result = {}
        for label, subset in (
            ("original", [q for q in items if not q.startswith("m")]),
            ("later", [q for q in items if q.startswith("m") and items[q]["stratum"] == "target"]),
        ):
            result[label] = dict(
                total=len(subset), retrieved=sum(items[q]["target"] in rows[q] for q in subset)
            )
            if arm in answers:
                result[label]["cited"] = sum(
                    items[q]["target"] in answers[arm][q]["keys"] for q in subset
                )
        results[arm] = result
        print(arm, result)
    immutable(BASE / "counts.json", results)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--live", action="store_true")
    ap.add_argument("--score", action="store_true")
    arg = ap.parse_args()
    tests = cases()
    if not arg.score:
        run(
            BASE,
            questions(tests),
            arg.live,
            ceiling=25 * SCALE // 10,
            wanted={"A", "S", "E", "L"},
            also_legacy=True,
            challenge=True,
            bound=True,
        )
    report(tests)
