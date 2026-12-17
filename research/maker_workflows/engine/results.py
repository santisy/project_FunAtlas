"""Verify and publish the engine selection measurements. No live mode."""

import argparse
import json
from collections import Counter

from funatlas.studio import snapshot
from research.evidence_loop.holdout import validate

from . import (
    accounting,
    boundary_audit,
    correction,
    decisions,
    exposure_score,
    free_orders,
    measurements,
    orders,
    planning_audit,
    reconstruct,
    vector_check,
)
from .bench import HERE, ROOT, read
from .grades import require, totals

RESULT = HERE / "results.json"


def client_targets():
    out = {}
    for lab, source in (("semantic", "semantic"), ("agent", "bridge-authors")):
        data = read(ROOT / lab / "results.json")
        targets = read(ROOT / source / "targets.json")
        counts = {}
        for arm in next(iter(data.values())):
            counts[arm] = {
                str(n): sum(t["key"] in data[t["id"]][arm]["keys"][:n] for t in targets)
                for n in (1, 3, 8)
            }
        out[lab] = counts
    return out


def pages(charges):
    counts = read(ROOT / "pages/lint.json")
    notes = read(ROOT / "pages/manifest.json")
    shelf = read(ROOT / "pages/research-shelf.json")
    actual = read(ROOT / "pages/inspection.json")
    require(len(shelf["pages"]) == counts["pages"] == actual["pages"], "Shelf differs")
    require(
        actual["records"] == sum(len(v["entries"]) for v in shelf["pages"]) == counts["rows"],
        "Inspection count",
    )
    require(sum(v["cost"] for v in notes) == charges["peak_units"], "Page costs")
    failed = sum(bool(t["failure"]) for t in notes)
    return dict(
        **counts,
        topics=len(notes),
        failed=failed,
        empty=len(notes) - failed - counts["pages"],
        inspected=actual,
    )


def measured():
    validate()
    charges = accounting.audit()
    pack = snapshot.load().pack
    version = read(HERE / "confirmation-lock.json")
    require(pack.revision == version["snapshot"], "Snapshot drift")
    details = dict(
        edition=version["edition"],
        dataset=version["snapshot"],
        encoder=version["encoder"],
        catalog=len(pack.catalog),
        searchable=len(pack.apps),
        games=len(set(pack.apps.values())),
        channels=dict(Counter(pack.sources[n.source].channel for n in pack.notes.values())),
    )
    studies = reconstruct.all_grades()
    readings = exposure_score.evaluate()
    require(readings == read(ROOT / "exposure/score.json"), "Reading study changed")
    boundary = boundary_audit.evaluate()
    require(boundary == read(ROOT / "boundary.json"), "Changed citation audit")
    prepared = planning_audit.report(read(ROOT / "planning/results.json"))
    require(prepared == read(ROOT / "planning/summary.json"), "Planner audit changed")
    require(correction.signature() == read(correction.LOCK), "Correction inputs changed")
    _, _, sets = correction.inputs()
    corrigenda = read(ROOT / "correction-followup/scores.json")["grades"]
    return dict(
        build=details,
        finance=charges,
        panels=studies,
        review=dict(
            panels=len(studies),
            questions_by_panel=sum(r["n"] for r in studies.values()),
            distinct_per_panel=sum(r["distinct"] for r in studies.values()),
        ),
        gates=decisions.evaluate(studies),
        corrections=[dict(keys=g, summary=totals({k: corrigenda[k] for k in g})) for g in sets],
        transport={
            name: measurements.sessions(name, charges["by_study"][name])
            for name in measurements.HOSTED
        },
        components=measurements.pilot(),
        local=reconstruct.local(),
        controls=measurements.controls(),
        ranks={name: measurements.rank_audit(name) for name in ("replicate", "bridge")},
        rank_components=orders.verify(read(orders.ORDERS)),
        vector_scan=vector_check.check(read(vector_check.PATH), pack),
        pages=pages(charges["by_study"]["pages"]),
        screen=measurements.screens(),
        load={name: measurements.traffic(name) for name in ("load-mixed", "load-test")},
        exposure=readings["summary"],
        free_orders=free_orders.verify(read(free_orders.PATH), pack),
        boundary=boundary["summary"],
        planning=prepared,
        client_targets=client_targets(),
    )


def run(save=False):
    data = measured()
    report = json.dumps(data, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False) + "\n"
    if save:
        RESULT.write_text(report, encoding="utf8")
    require(RESULT.read_text(encoding="utf8") == report, "Changed measurements")
    print("Verified", data["review"])
    print("Deployment checks", {k: r["passed"] for k, r in data["gates"].items()})


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--write", action="store_true", help="Write the public aggregate after successful audits"
    )
    run(parser.parse_args().write)
