"""Compare lists without sending an evidence statement to the provider."""

from time import perf_counter

import numpy as np

from funatlas.studio import statement_index
from funatlas.studio.evidence_search import Finder, Question
from funatlas.studio.revision_types import snapshot
from research.maker_workflows.engine import exposure

from .archive_search import dev_plans
from .cohort import ROOT, immutable, read, require
from .pilot import opened, summarize


def run():
    plans = dev_plans()
    tasks = exposure.population()
    results = {}
    times = {}
    pilot = read(ROOT / "pilot/lists.json")
    with opened() as lib:
        search = Finder(lib, statement_index.load(ROOT / "notes.f32", lib.pack))
        for q, t in tasks.items():
            a = Question(query=t["question"], genre=t["genre"])
            start = perf_counter()
            r = search.find(a, snapshot(lib), plans.get(q))
            times[q] = round((perf_counter() - start) * 1e3, 2)
            require(r.lanes["context"][:8] == pilot[q]["semantic"], "Semantic row changed")
            results[q] = {
                "contextual": r.contextual,
                "complementary": r.complementary,
                "viewpoints": r.viewpoints,
                "pool": r.pool,
            }
    immutable(ROOT / "pilot/proposed.json", results)
    immutable(ROOT / "pilot/proposed-results.json", summarize(results))
    if not (ROOT / "pilot/proposed-ms.json").exists():
        immutable(ROOT / "pilot/proposed-ms.json", times)
    print("Local median/p95", np.quantile(list(times.values())[1:], [0.5, 0.95]).tolist())


if __name__ == "__main__":
    run()
