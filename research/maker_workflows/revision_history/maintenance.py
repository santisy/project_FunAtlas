"""Check stale and over-blocked proposals in the real project component."""

from __future__ import annotations

from collections import Counter
from pathlib import Path

from funatlas.studio.project_notes import Project, Update
from funatlas.studio.project_state import Page
from research.maker_workflows.architecture.common import check, digest, fingerprint, save

from .sample_graphs import FEEDBACK, PLANS, RULES, declarations, descendants, fact, generate

LAB = Path(".cache/work/revision_history")
HERE = Path("research/maker_workflows/revision_history")
APP = Path("src/funatlas/studio")
CONDITIONS = ("linked", "all", "drop_rule", "drop_report", "extra")
COUNT = 2048


def disabled(_item):
    raise ValueError("This simulation uses no external accounts")


def score(expected, chosen):
    return dict(
        handoffs=1,
        exact=int(expected == chosen),
        checked=len(PLANS),
        affected=len(expected),
        safe=len(PLANS) - len(expected),
        stale=len(expected - chosen),
        unnecessary=len(chosen - expected),
        unsafe_handoffs=int(bool(expected - chosen)),
        excess_handoffs=int(bool(chosen - expected)),
    )


def process(index):
    scenario = generate(index)
    expected = []
    changed = set()
    totals = {mode: Counter() for mode in ("latest", "discard", "direct", *CONDITIONS)}
    scope = Project(project=f"test-{index}", build="preview")
    for op in scenario.edits:
        changed.add(op["name"])
        gold = descendants(scenario.graph, changed)
        expected.append(gold)
        totals["latest"].update(score(gold, set()))
        totals["discard"].update(score(gold, set(PLANS)))
        totals["direct"].update(score(gold, descendants(scenario.graph, changed, direct=True)))
    for mode in CONDITIONS:
        graph = list(declarations(scenario.graph, mode))
        initial = [fact(t, 0) for t in RULES + FEEDBACK] + graph
        page, view = Page(scope, "0" * 64, {}).apply(
            Update.model_validate(dict(scope=scope, actions=initial)), disabled
        )
        check(len(view.proposals) == len(PLANS), "Broken fixture")
        for delta, truth in zip(scenario.edits, expected, strict=True):
            change = Update.model_validate(dict(scope=scope, previous=view.head, actions=[delta]))
            page, view = page.apply(change, disabled)
            held = set(view.pending) & set(PLANS)
            check({p.name for p in view.proposals} == set(PLANS) - held, "Hidden active proposal")
            body = view.model_dump_json()
            check(all(f"Change for {k}." not in body for k in held), "Obsolete edit")
            totals[mode].update(score(truth, held))
            if mode == "linked":
                check(held == truth, "Disagreement with independent oracle")
        # Replace withdrawn or disputed inputs explicitly and then bind all proposals again.
        refresh = [fact(t, 9) for t in RULES + FEEDBACK if t in view.pending] + graph
        rebuild = Update.model_validate(dict(scope=scope, previous=view.head, actions=refresh))
        _, restored = page.apply(rebuild, disabled)
        check(not restored.pending and len(restored.proposals) == len(PLANS), "Rebuild failed")
    return totals


def run():
    files = [
        HERE / "maintenance.md",
        HERE / "maintenance.py",
        HERE / "sample_graphs.py",
        APP / "project_state.py",
        APP / "project_notes.py",
    ]
    pins = {str(r): fingerprint(r) for r in files}
    save(LAB / "graph-check.json", pins)
    rows = {}
    sums = {}
    for i in range(COUNT):
        rows[i] = process(i)
        for mode, t in rows[i].items():
            sums.setdefault(mode, Counter()).update(t)
        if (i + 1) % 256 == 0:
            print(i + 1, flush=True)
    check(pins == {str(r): fingerprint(r) for r in files}, "File changed")
    save(LAB / "graph-rows.json", rows)
    report = dict(methods=sums, rows=digest(rows), inputs=digest(pins), projects=COUNT)
    save(LAB / "graph-results.json", report)
    print(report, flush=True)


if __name__ == "__main__":
    run()
