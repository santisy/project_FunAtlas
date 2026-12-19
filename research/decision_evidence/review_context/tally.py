"""Recreate masked panels, routing, position checks and paired results from public metadata."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from statistics import median

from .. import metrics
from ..secondary import digest, file_hash, require, table
from . import schedule

HERE = Path(__file__).parent
DATA = HERE.parent / "evidence"


def verify(load):
    def local(name):
        return json.loads((HERE / (name + ".json")).read_bytes())

    titles = load("link-grades")
    ranks = load("review-ranks")
    before = local("before")
    require(before == ranks["inputs"], "Different source assignments")
    for ref, location in [
        ("sources", HERE / "source.py"),
        ("ranking", HERE / "rank.py"),
        ("plan", HERE / "plan.md"),
        ("policy", HERE.parent / "transfer/search.py"),
        ("decisions", DATA / "link-grades.json"),
    ]:
        require(before[ref] == file_hash(location), "Changed search inputs")
    counts = ranks["counts"]
    require(
        counts["documents"] + counts["other_channels"] == counts["players"] == 1678
        and counts["eligible"] + counts["blocked_core"] + counts["no_other"] == counts["documents"]
        and counts["eligible"] == counts["eligible_originals"] == 1171
        and not counts["multi_anchor"]
        and counts["other_passages"] == 14497,
        "Review pool drift",
    )
    population = schedule.panel(titles, ranks)
    require(
        local("order")
        == dict(
            before=file_hash(HERE / "before.json"),
            population=file_hash(DATA / "review-ranks.json"),
            script=file_hash(HERE / "schedule.py"),
            view=file_hash(HERE / "read.py"),
            order=digest(schedule.sheet(population)),
            plan=digest(population),
            method=file_hash(HERE / "tally.py"),
        ),
        "Masked worksheet drift",
    )
    first = schedule.labels(population, table(HERE / "first.tsv"))
    require(
        local("recheck")
        == dict(
            previous=file_hash(HERE / "order.json"),
            first=file_hash(HERE / "first.tsv"),
            order=digest(schedule.isolation(first)),
        ),
        "Rereading drift",
    )
    second = schedule.joint(first, table(HERE / "second.tsv"))
    require(
        local("reviewed")
        == dict(previous=file_hash(HERE / "recheck.json"), second=file_hash(HERE / "second.tsv")),
        "Votes changed",
    )
    return population, ranks["candidates"], first, second


def compare(rows, treatment, control):
    require(len(rows) == len({r["app"] for r in rows}), "Duplicate game")
    cells = [
        dict(app=r["app"], delta=int(r["wins"][treatment]) - int(r["wins"][control])) for r in rows
    ]
    more = sum(c["delta"] == 1 for c in cells)
    less = sum(c["delta"] == -1 for c in cells)
    return dict(
        n=len(rows),
        treatment=treatment,
        control=control,
        gained=more,
        lost=less,
        same=len(rows) - more - less,
        delta=(more - less) / len(rows),
        interval=metrics.cluster_interval(cells, "app"),
        p=metrics.sign_test(more, less),
    )


def describe(rows, passages):
    methods = {}
    for method in schedule.ROLES:
        selected = [
            (passages[r["arms"][method]], r["hit"][method])
            for r in rows
            if r["arms"][method] is not None
        ]
        methods[method] = dict(
            returned=len(selected),
            alone=sum(hit for _, hit in selected),
            at_two=sum(r["wins"][method] for r in rows) if method in schedule.ARMS else None,
            by_language={
                lang: dict(
                    n=sum(p["language"] == lang for p, _ in selected),
                    alone=sum(p["language"] == lang and hit for p, hit in selected),
                )
                for lang in ("english", "schinese")
            },
            median_characters=median(p["characters"] for p, _ in selected) if selected else None,
        )
    eligible = [r for r in rows if r["documents"]]
    alternatives = [r for r in eligible if r["first_count"] >= 2]
    sources = [r for r in eligible if r["hit"]["wide"]]
    return dict(
        assigned=len(rows),
        eligible=len(eligible),
        documents_two=sum(r["documents"] >= 2 for r in rows),
        choices_two=len(alternatives),
        same_random=sum(r["arms"]["sibling"] == r["arms"]["random"] for r in eligible),
        same_first_doc=sum(r["arms"]["partner"] == r["arms"]["first"] for r in eligible),
        median_pool=median(r["whole_count"] for r in eligible),
        median_first=median(r["first_count"] for r in eligible),
        same_doc_success=sum(r["hit"]["partner"] for r in sources),
        methods=methods,
    )


def analyze(load):
    population, passages, first, second = verify(load)
    for q, r in population.items():
        r["hit"] = {k: second.get((q, i)) == "AA" for k, i in r["arms"].items()}
        r["wins"] = {a: r["hit"]["first"] or r["hit"][a] for a in schedule.ARMS}
    info = {}
    tests = {
        "within": ("sibling", "random"),
        "pool": ("wide", "sibling"),
        "budget": ("wide", "second_core"),
    }
    for group, n, available in [("gap", 150, 137), ("reference", 72, 70)]:
        block = [r for r in population.values() if r["group"] == group]
        stats = describe(block, passages)
        require((stats["assigned"], stats["eligible"]) == (n, available), "Changed strata")
        comparisons = {k: compare(block, *v) for k, v in tests.items()}
        if group == "gap":
            p = metrics.holm({k: v["p"] for k, v in comparisons.items()})
            for k, v in comparisons.items():
                v["adjusted"] = p[k]
        info[group] = dict(
            summary=stats,
            comparisons=comparisons,
            have_two=compare([r for r in block if r["documents"] >= 2], *tests["budget"]),
        )
    return dict(
        results=info,
        readings=dict(first=dict(Counter(first.values())), isolated=dict(Counter(second.values()))),
        decisions=population,
    )


if __name__ == "__main__":
    from ..common import save
    from ..replay import load

    save(
        HERE / "reviewed.json",
        dict(previous=file_hash(HERE / "recheck.json"), second=file_hash(HERE / "second.tsv")),
    )
    result = analyze(load)
    save(DATA / "review-results.json", result)
    print(result["readings"])
    for group, data in result["results"].items():
        print(group, data["summary"], data["comparisons"], data["have_two"])
