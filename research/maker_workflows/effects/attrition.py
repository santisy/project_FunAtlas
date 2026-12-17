"""Find where relevant text is lost. All inputs are previous vote tables and source masks."""

import csv
from collections import Counter

from research.data_recovery import response_review
from research.data_recovery.claim_report import AUDITS
from research.evidence_loop import flow
from research.evidence_loop.meter import read
from research.evidence_loop.propose import file_hash


def read_table(path):
    with path.open(encoding="utf8", newline="") as stream:
        rows = list(csv.DictReader(stream, delimiter="\t", strict=True))
    index = {r["id"]: r for r in rows}
    if len(rows) != len(index) or not index or any(not k or None in r for k, r in index.items()):
        raise ValueError("Incomplete or ambiguous table")
    return index


def verdict(row):
    fields = ("support", "useful", "fields")
    if any(row[s + "_" + f] not in ("0", "1") for s in "ab" for f in fields):
        raise ValueError("Expected complete binary grades")
    return next((f for f in fields if row["a_" + f] != "1" or row["b_" + f] != "1"), "full")


def reviewed(wave):
    audit, positive = response_review.public(wave)
    summary = read(AUDITS / f"personal-{wave}-summary.json")
    props = read_table(AUDITS / f"personal-{wave}-proposals.tsv")
    grades = read_table(AUDITS / f"personal-{wave}-votes.tsv")
    approved = {k for k, r in props.items() if r["verdict"] == "supported"}
    if not positive.keys() <= approved <= grades.keys() <= props.keys():
        raise ValueError("Missing or orphaned judgment")
    rows = {}
    for s, outcomes in summary["strata"].items():
        selected = {u for u in approved if props[u]["stratum"] == s}
        reasons = Counter(verdict(grades[u]) for u in selected)
        response = selected & positive.keys()
        if len(selected) != outcomes["supported"] or any(
            verdict(grades[k]) != "full" for k in response
        ):
            raise ValueError("Stratum endorsement drift")
        rows[s] = dict(
            passages=sum(outcomes.values()),
            approved=len(selected),
            **reasons,
            response=len(response),
        )
    total = sum((Counter(r) for r in rows.values()), Counter())
    if (
        total["passages"] != summary["count"]
        or total["response"] != audit["eligible"]
        or total["full"] != audit["candidates"]["n"]
    ):
        raise ValueError("Mismatch with previous results")
    return dict(
        groups=rows,
        totals=dict(total),
        responses=audit["candidates"],
        controls=audit["controls"],
        incremental=summary["incremental"]["estimate"]["confirmed_cny"],
    )


def admission():
    """Join by a sealed, private identifier map. None of the underlying player text is needed."""
    path = flow.DEST / "passages.tsv"
    info = read(flow.DEST / "passages.json")
    if file_hash(path) != info["ratings"]:
        raise ValueError("Unrecognized source ratings")
    masks = flow.PROBE / "map.json"
    if file_hash(masks) != info["private"][masks.name]:
        raise ValueError("Unrecognized source masks")
    lookup = read(masks)
    decisions = {r["key"]: r for r in read(flow.DEST / "admission.json")["decisions"]}
    rows = list(read_table(path).values())
    if flow.aggregate(rows) != info["stages"]:
        raise ValueError("Passage flow mismatch")
    good = []
    for r in rows:
        if r["fit"] != "direct" or r["proposed"] != "1":
            continue
        item = lookup[r["id"]]
        entry = decisions[item["key"]]
        if (
            item["id"] != r["question"]
            or item["rank"] != int(r["rank"])
            or entry["admitted"] != (r["accepted"] == "1")
            or entry["admitted"] != (entry["a"] == entry["b"] == [1, 1, 1])
        ):
            raise ValueError("Unmatched or contradictory admission")
        good.append(
            dict(
                question=r["question"],
                rank=int(r["rank"]),
                item=r["id"],
                decision=entry["id"],
                a=entry["a"],
                b=entry["b"],
                cited=int(r["cited"]),
            )
        )
    return dict(stages=info["stages"], direct_proposals=good)


def summarize():
    scopes = {wave: reviewed(wave) for wave in ("coverage", "depth")}
    groups = {
        s: dict(sum((Counter(r["groups"][s]) for r in scopes.values()), Counter()))
        for s in ("linked-cue", "person")
    }
    total = dict(sum(map(Counter, groups.values()), Counter()))
    return dict(strata=groups, totals=total, ranges=scopes, passages=admission())


if __name__ == "__main__":
    report = summarize()
    print(report["strata"], report["totals"])
    for k, r in report["ranges"].items():
        print(k, r["groups"])
    print([r for r in report["passages"]["direct_proposals"] if not all(r["a"] + r["b"])])
