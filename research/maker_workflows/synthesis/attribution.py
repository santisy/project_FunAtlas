"""Trace source positions and counterfactual window changes. Do not infer unobserved answer quality."""

from collections import Counter

from funatlas.studio import statement_index
from funatlas.studio.evidence_search import Finder
from funatlas.studio.research_plan import Plan
from funatlas.studio.window_selection import compose

from .cohort import ROOT, immutable, read, require
from .confirmation_run import CLIENTS, PUBLIC
from .judging import exact
from .pilot import opened
from .select_dev import prepare
from .targets import BASE, trial


def position(keys, k):
    return keys.index(k) + 1 if k in keys else None


def compare(a, b):
    u, d = sorted(b - a), sorted(a - b)
    return dict(first=len(a), second=len(b), wins=u, losses=d, p=exact(len(u), len(d)))


def targets():
    plans = {q: Plan.model_validate(v) if v else None for q, v in read(BASE / "plans.json").items()}
    selectors = read(BASE / "selector.json")
    expected = read(BASE / "windows.json")
    target = read(BASE / "draw.json")["keys"]
    values = {}
    # Query-only inputs to the search. All target keys are for measurement only.
    with opened() as lib:
        finder = Finder(lib, statement_index.load(ROOT / "notes.f32", lib.pack))
        tables = prepare(finder, trial(), plans)
        for q, v in tables.items():
            base = expected["A"][q]
            s = selectors[q]
            result = v["result"]
            require(s["offered"] == v["offered"], "Shortlist changed")
            selected = s["selected"]
            full = compose(lib.pack, result, selected, s["added"], base)
            require(
                full == expected["L"][q] and result.lanes["context"][:8] == expected["S"][q],
                "Order changed",
            )
            table = dict(
                **result.lanes,
                A=base,
                S=expected["S"][q],
                B=result.contextual,
                C=result.complementary,
                D=result.viewpoints,
                offered=s["offered"],
                selected=selected,
                new=s["added"],
                static=compose(lib.pack, result, selected, [], base),
                L=full,
            )
            values[q] = {name: position(rows, target[q]) for name, rows in table.items()}
    immutable(BASE / "positions.json", values)
    summary = {}
    names = sorted({k for row in values.values() for k in row})
    for n in [1, 3, 8, 32]:
        reached = {k: {q for q, r in values.items() if r.get(k) and r[k] <= n} for k in names}
        summary[str(n)] = {k: compare(reached["A"], v) for k, v in reached.items()}
        print("At", n, {k: len(v) for k, v in reached.items()})
    immutable(BASE / "ablation.json", summary)


def trace():
    profiles = read(PUBLIC / "selector.json")
    windows = read(PUBLIC / "windows.json")
    data = read(CLIENTS / "selected.json")
    metrics = read(CLIENTS / "review/metrics.json")
    by_case = {}
    for q, sel in data["E"].items():
        r = profiles[q]
        chosen = [windows["E"][q][int(i) - 1] for i in sel]
        marks = []
        for k in chosen:
            stage = (
                "follow_up"
                if k in r["added"]
                else "selected"
                if k in r["first"] + r["second"]
                else "backfill"
            )
            marks.append(
                dict(
                    key=k,
                    step=stage,
                    offered=position(r["offered"], k),
                    ranks={m: position(d[q], k) for m, d in windows.items()},
                )
            )
        by_case[q] = dict(
            citations=marks,
            delta={
                t: int(metrics["E"][q][t]) - int(metrics["A"][q][t])
                for t in ("complete", "useful", "flag")
            },
        )
    for name in ("complete", "useful"):
        wins = [q for q, r in by_case.items() if r["delta"][name] == 1]
        print(name, len(wins), Counter(v["step"] for q in wins for v in by_case[q]["citations"]))
    immutable(PUBLIC / "flow.json", by_case)


if __name__ == "__main__":
    trace()
    targets()
