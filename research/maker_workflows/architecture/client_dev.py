"""Development control. Hold the two original client-selected clauses constant across arms."""

import argparse

from funatlas.studio.investigation_prompts import Focus
from research.maker_workflows.synthesis.mapping_draw import plans

from .common import BASE, check, read, save
from .trial import ED, run


def prepare():
    old = BASE / "dev/full"
    home = BASE / "dev/client"
    requests = {k: t for k, t in read(old / "inputs.json").items() if k.startswith("dev1")}
    callers = plans()
    check(len(requests) == 96 and {k[4:] for k in requests} == set(callers), "Wrong split")
    saved = {q: t for path in (old / "ab/bands").glob("*.json") for q, t in read(path).items()}
    prepared = {}
    for q in requests:
        original = saved[q]["plan"]
        # Keep the router's own classification. Replace the planner's two phrases only.
        spec = callers[q[4:]]
        prepared[q] = Focus(original["mode"], tuple(spec["parts"]), tuple(spec["needs"]), True)
    save(home / "inputs.json", requests)
    return home, prepared


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("phase", choices=["old", "full"])
    ap.add_argument("--live", action="store_true")
    cfg = ap.parse_args()
    initial = cfg.phase == "old"
    root, focus = prepare()
    run(
        root,
        ED / "dev-ce69e5cbff" if initial else ED,
        root / ("ab" if initial else "compare"),
        names="AB" if initial else "ABCD",
        live=cfg.live,
        partial=initial,
        prepared=focus,
    )
