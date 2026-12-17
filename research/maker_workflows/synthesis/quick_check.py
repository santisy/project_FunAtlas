"""Investigate the assertion on unexposed tail positions. Run offline only."""

from collections import Counter

import numpy as np

from funatlas.studio import player_panel, research_plan, statement_index
from funatlas.studio.evidence_search import Finder
from funatlas.studio.revision_types import snapshot

from .answers import make_question
from .cohort import ROOT, immutable, read, require
from .pilot import opened
from .quick import FOLDER, population
from .select_dev import prepare


def inspect(finder, group):
    state = snapshot(finder.lib)
    base, tasks, targets = population(group)
    previous = read(base / "plans.json")
    plans = {
        q: research_plan.Plan.model_validate(previous[q]) if previous[q] else None for q in tasks
    }
    table = prepare(finder, tasks, plans)
    diagnostics = {}
    for q, t in tasks.items():
        req = make_question(t)
        bare = finder.find(req, state)
        full = table[q]["result"]
        differences = [k for k in bare.lanes if bare.lanes[k] != full.lanes[k]]
        if not differences:
            continue
        a, b = bare.contextual, full.contextual
        pos = [i for i in range(max(len(a), len(b))) if a[i : i + 1] != b[i : i + 1]]
        start = min(pos) + 1 if pos else None
        print(group, q, differences, start, len(pos), flush=True)
        panel = player_panel.view(finder, player_panel.Request(**req.model_dump()))
        require(panel.keys == a[:32], "Local panel mismatch")
        probes = plans[q].probes
        ids = np.array(finder.eligible(bare.scope, state))
        encoder = finder.lib.encoder
        query = np.array(
            [encoder.query(text) for text in [t["question"], *probes]], dtype=np.float32
        )
        mat = finder.matrix[ids]
        single = (mat @ query[:1].T)[:, 0]
        multiple = (mat @ query.T)[:, 0]

        def ranked(s, ids=ids):
            return [finder.keys[i] for i in ids[np.argsort(-s, kind="stable")[:40]]]

        faithful = (
            ranked(single) == bare.lanes["statement"]
            and ranked(multiple) == full.lanes["statement"]
        )
        delta = float(np.max(np.abs(single - multiple)))
        print("Reproduced", faithful, "max step", delta, flush=True)
        diagnostics[q] = dict(
            lanes=differences,
            first_change=start,
            changed=len(pos),
            faithful=faithful,
            difference=delta,
            both=all(targets[q] in r[:32] for r in (a, b)),
            positions_equal=a[:32] == b[:32],
        )
    immutable(FOLDER / f"{group}-diff.json", diagnostics)
    print(
        group,
        "differences",
        Counter(v["positions_equal"] for v in diagnostics.values()),
        flush=True,
    )


if __name__ == "__main__":
    with opened() as lib:
        finder = Finder(lib, statement_index.load(ROOT / "notes.f32", lib.pack))
        for group in ("prior", "replication"):
            inspect(finder, group)
