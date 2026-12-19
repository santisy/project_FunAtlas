"""Can source agreement rescue fixed proposals? Replay only the published choices and ballots."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

from ..metrics import cluster_interval, resolve
from ..questions.study import BASE
from ..secondary import digest, file_hash, require

HERE = Path(__file__).parent
PLAN = "c8234a47e9eb0f7b87ea3f2bb8f6d6648e24171fc99bfbf0d231792498d8ad8a"
TARGET = BASE / "selection-check.json"
METHODS = ("selected", "first_equal", "rewrite_equal", "rewrite_game", "player")
AUDITS = ("direct", "other", "faithful", "material")


def keep(key, app, role, first_key, rewrite_key, rewrite_app):
    """Decide using only source metadata. No judgments or answer text reach the policies."""
    chosen = key is not None
    return dict(
        selected=chosen,
        first_equal=chosen and key == first_key,
        rewrite_equal=chosen and key == rewrite_key,
        rewrite_game=chosen and app == rewrite_app,
        player=chosen and role == "player",
    )


def prepare(actions, discovery, ballots):
    require(
        set(actions) == set(discovery) == set(ballots) and len(actions) == 216,
        "Incomplete assignment",
    )
    items = {}
    identities = {}
    for q, item in sorted(actions.items()):
        require(
            item["intact"] == (discovery[q]["status"] == "ok")
            and item["unseen"] == discovery[q]["unseen"]
            and item["batch"] == discovery[q]["batch"]
            and item["genre"] == discovery[q]["genre"],
            "Assignment drift",
        )
        routes = discovery[q]["routes"]
        pick = routes["review_literal"]
        alt = routes["review_planned"]
        chosen = pick["key"] is not None
        for x in (pick, alt, routes["literal"]):
            require(
                (x["key"] is None) == (x["app"] is None) == (x["role"] is None), "Partial source"
            )
            if x["key"] is not None:
                identity = (x["app"], x["role"])
                require(
                    bool(x["key"])
                    and item["intact"]
                    and identities.setdefault(x["key"], identity) == identity,
                    "Conflicting record identity",
                )
        require(
            pick["app"] == item["app"]
            and pick["role"] == item["role"]
            and item["direct"] == (pick["grade"] == "DD")
            and routes["literal"]["app"] == item["first_app"],
            "Source drift",
        )
        method = keep(
            pick["key"], pick["app"], pick["role"], routes["literal"]["key"], alt["key"], alt["app"]
        )
        votes = ballots[q]["unaided"]
        if len(votes) == 2 and all(votes):
            require(
                {tuple(v["order"]) for v in votes}
                == {("selected", "unaided"), ("unaided", "selected")},
                "Missing reversal",
            )
        grade = resolve(votes, "unaided", "selected")
        require(grade == item["unaided"], "Changed decision vote")
        require(chosen or grade["outcome"] in ("identical", "missing"), "Unmeasured fallback")
        diagnostic = dict(
            direct=chosen and item["direct"],
            other=chosen and not item["direct"],
            faithful=chosen and item["source_check"] == "faithful",
            material=chosen and item["report_use"] == "first",
        )
        require(tuple(method) == METHODS and tuple(diagnostic) == AUDITS, "Changed criteria")
        items[q] = dict(
            method=method,
            audit=diagnostic,
            app=item["app"],
            batch=item["batch"],
            intact=item["intact"],
            less=item["intact"] and item["unseen"],
            grade=grade,
        )
    return items


def assess(items, name):
    arm = "method" if name in METHODS else "audit"
    chosen = {q: v for q, v in items.items() if v[arm][name]}
    results = Counter(x["grade"]["outcome"] for x in chosen.values())
    n = len(items)
    wins, losses = results["win"], results["loss"]
    removed = Counter(v["grade"]["outcome"] for q, v in items.items() if q not in chosen)
    direct = sum(v["audit"]["direct"] for v in chosen.values())
    intervals = []
    changes = []
    for key, v in items.items():
        base = v["grade"]["delta"]
        proposed = base if key in chosen else 0
        intervals.append({"batch": v["batch"], "delta": proposed})
        changes.append({"batch": v["batch"], "delta": proposed - base})
    count = len(chosen)
    return dict(
        eligible=digest(list(chosen)),
        sources=count,
        games=len({r["app"] for r in chosen.values()}),
        direct=direct,
        precision=direct / count if count else None,
        coverage=count / n,
        active_results=dict(results),
        flags=sum(r["grade"]["issue"] for r in chosen.values()),
        wins=wins,
        losses=losses,
        unresolved=n - wins - losses,
        removed_wins=removed["win"],
        removed_losses=removed["loss"],
        net=(wins - losses) / n,
        by_batch=cluster_interval(intervals, "batch"),
        change=(removed["loss"] - removed["win"]) / n,
        change_by_batch=cluster_interval(changes, "batch"),
        ceiling=wins / n,
    )


def compare(items):
    n = len(items)
    return dict(
        n=n,
        batches=len({r["batch"] for r in items.values()}),
        missing=sum(not r["intact"] for r in items.values()),
        abstain=sum(r["intact"] and not r["method"]["selected"] for r in items.values()),
        needed=(n + 9) // 10,
        policies={k: assess(items, k) for k in METHODS},
        diagnostics={k: assess(items, k) for k in AUDITS},
    )


def compute(load):
    require(file_hash(HERE / "plan.md") == PLAN, "Different protocol")
    cuts = prepare(load("decisions"), load("followup")["discovery"], load("decision-ballots"))
    sub = {k: v for k, v in cuts.items() if v["less"]}
    require(len(sub) == 104, "Different less-exposed cohort")
    return dict(plan=PLAN, all=compare(cuts), less=compare(sub))


def validate(load):
    result = compute(load)
    require(result == load("selection-check"), "Changed policy diagnostic")
    return result["all"]["needed"]


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--record", action="store_true")
    args = cli.parse_args()

    def reader(k):
        return json.loads((BASE / (k + ".json")).read_bytes())

    data = compute(reader)
    if args.record:
        from ..common import save

        save(TARGET, data)
    require(data == reader("selection-check"), "Changed calculation")
    for cohort in ["all", "less"]:
        group = data[cohort]
        print(
            cohort,
            group["n"],
            group["batches"],
            group["missing"],
            group["abstain"],
            group["needed"],
        )
        for name, r in {**group["policies"], **group["diagnostics"]}.items():
            print(
                name,
                r["sources"],
                r["games"],
                r["direct"],
                r["wins"],
                r["losses"],
                r["unresolved"],
                r["flags"],
                *(
                    round(v * 100, 2)
                    for v in [
                        r["net"],
                        *r["by_batch"],
                        r["change"],
                        *r["change_by_batch"],
                        r["ceiling"],
                    ]
                ),
            )
