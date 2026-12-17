"""Reproduce the frozen reference via the actual search calls. Existing grades are lower bounds."""

from collections import Counter
from contextlib import contextmanager
from statistics import median
from time import perf_counter

import numpy as np

from funatlas.config import Settings
from funatlas.studio import statement_index
from funatlas.studio.channel_search import EvidenceQuery, search
from funatlas.studio.design_evidence import Scope, channels_for
from funatlas.studio.release import open_snapshot
from funatlas.studio.revision_types import snapshot
from funatlas.studio.statement_search import weave
from research.maker_workflows.engine import exposure
from research.maker_workflows.engine.confirm_hosted import EDITION

from .cohort import PAST, ROOT, fingerprint, immutable, read, require


@contextmanager
def opened():
    with open_snapshot(Settings(dsn="postgresql:///funatlas", schema="funatlas")) as lib:
        require(lib.edition == EDITION and lib.encoder and not lib.reviews, "Wrong edition")
        yield lib


def reference(lib, task, mode="anchored"):
    param = EvidenceQuery(**exposure.filters(task), match=mode)
    return [c.key for c in search(lib, param).results]


def summarize(output):
    tasks = exposure.population()
    grades = read(PAST / "exposure/score.json")["cases"]
    require(set(tasks) == set(output) == set(grades), "Different windows")
    methods = list(next(iter(output.values())))
    results = {}
    for lane in methods:
        cols = []
        for limit in (1, 3, 8, 24, 64):
            d, u, t, k, n = 0, 0, 0, 0, 0
            for q, r in output.items():
                keys = r[lane][:limit]
                ev = grades[q]
                if tasks[q]["stratum"] == "target":
                    t += tasks[q]["target"] in keys
                else:
                    d += bool(set(keys).intersection(ev["accepted"]))
                    u += any("none" not in ev["grades"].get(key, ["none"]) for key in keys)
                    k += len(set(keys) & ev["grades"].keys())
                    n += len(keys)
            cols.append([d, u, t, k, n])
        print(lane, cols, flush=True)
        results[lane] = cols
    return results


def run():
    tasks = exposure.population()
    old = read(PAST / "exposure/lists.json")
    results = {}
    duration = []
    with opened() as lib:
        p = lib.pack
        vec = statement_index.load(ROOT / "notes.f32", p)
        keys = [k for k, _ in statement_index.documents(p)]
        print(
            "Edition",
            lib.edition,
            "rows",
            len(keys),
            "stances",
            Counter(
                p.notes[k].experience.stance if p.notes[k].experience else "unknown" for k in keys
            ),
            "hints",
            Counter(v.type for v in lib.highlights.values()),
            flush=True,
        )
        print(
            "Kinds",
            Counter(p.notes[k].kind for k in keys),
            "Mechanics",
            len(set(p.notes[k].experience.mechanic for k in keys if p.notes[k].experience)),
            flush=True,
        )
        scope_rows = {
            g: np.array([i for i, k in enumerate(keys) if p.genres[p.apps[k]] == g])
            for g in set(p.genres.values())
        }
        for q, task in tasks.items():
            genre = task["genre"]
            base = {m: reference(lib, task, m) for m in ("anchored", "semantic")}
            require(all(base[m] == old[q]["windows"][m] for m in base), "Reproduction failure " + q)
            start = perf_counter()
            selected = Scope(
                apps=[],
                genres=[genre],
                channels=channels_for(["players"]),
                excluded_pins=[],
                unresolved=[],
            )
            query = task["question"]
            rows = scope_rows[genre]
            scores = vec @ np.asarray(lib.encoder.query(query), dtype=np.float32)
            dense = [keys[r] for r in rows[np.argsort(-scores[rows], kind="stable")[:64]]]
            lexical = lib.statements.search([query], selected, snapshot(lib), limit=64)
            duration.append((perf_counter() - start) * 1e3)
            results[q] = {
                **base,
                "statements": lexical,
                "dense": dense,
                "dense_text": weave(dense, lexical),
                "sem_dense": weave(base["semantic"], dense),
                "three": weave(dense, lexical, base["semantic"]),
            }
    clean = {
        k: sorted({m for v in results.values() for m in v[k]}) for k in next(iter(results.values()))
    }
    print(
        "warm median ms / p95",
        median(duration[1:]),
        round(float(np.quantile(duration[1:], 0.95)), 2),
        fingerprint(clean),
    )
    immutable(ROOT / "pilot/lists.json", results)
    immutable(ROOT / "pilot/eval.json", summarize(results))
    immutable(ROOT / "pilot/ms.json", duration)


if __name__ == "__main__":
    run()
