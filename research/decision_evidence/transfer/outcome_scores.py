"""Tally the reuse policy with ties, rerating disagreement and condition-level attribution."""

from __future__ import annotations

from collections import Counter
from statistics import median

from ..common import check, digest, read, save, seal
from ..metrics import cluster_interval, holm, resolve, summarize
from . import outcomes
from .corpus import ROOT
from .final_scores import LITERAL, REPLAY

SUMMARY = ROOT / "decision-summary.json"
DECISIONS = ROOT / "decision-pairs.json"


def counts(rows, arm, *, titles="app"):
    group = [dict(r[arm], batch=r["batch"], app=r[titles]) for r in rows]
    return summarize(group)


def slice_result(rows):
    return {m: dict(Counter(r[m]["outcome"] for r in rows)) for m in outcomes.COMPARATORS}


def compare(rows):
    primary = {m: counts(rows, m) for m in outcomes.COMPARATORS}
    corrected = holm({m: v["sign_p"] for m, v in primary.items()})
    games = len({r["app"] for r in rows} - {None})
    for m, r in primary.items():
        r["holm_p"] = corrected[m]
        r["by_first"] = cluster_interval(
            [dict(decision[m], first=decision["first_app"]) for decision in rows], "first"
        )
        r["checks"] = dict(
            coverage=r["complete"] >= 0.95 * r["slots"],
            net=r["net"] >= 0.10,
            batches=r["by_author"][0] > 0,
            titles=r["by_title"][0] > 0,
            holm=corrected[m] < 0.05,
            safety=r["rules"] <= r["comparator_rules"],
            games=games >= 30,
        )
    eligible = [r for r in rows if r["app"]]
    groups = dict(
        assigned=rows,
        selected=eligible,
        direct=[r for r in rows if r["direct"]],
        other_fit=[r for r in eligible if not r["direct"]],
        abstained=[r for r in rows if r["intact"] and not r["app"]],
        players=[r for r in rows if r["role"] == "player"],
        non_idle=[r for r in rows if r["genre"] != "idle"],
        less_seen=[r for r in rows if r["unseen"]],
    )
    return dict(
        arms=primary,
        games=games,
        used=len(eligible),
        clears_all=all(all(r["checks"].values()) for r in primary.values()),
        cuts={g: dict(n=len(v), **slice_result(v)) for g, v in groups.items()},
    )


def second_reader(rows):
    panel = [r for r in rows if r["independent"]]
    by_route, joint = {}, Counter()
    for r in panel:
        peer = r["independent"]
        other = peer["other"]
        a = r[other]["outcome"]
        b = {"selected": "win", other: "loss"}.get(peer["winner"], peer["winner"])
        by_route.setdefault(other, Counter())[b] += 1
        joint[a + "_" + b] += 1
    return dict(
        n=len(panel),
        seen={m: dict(c) for m, c in by_route.items()},
        joint=dict(joint),
        both_decisive=sum(joint[x + "_" + y] for x in ("win", "loss") for y in ("win", "loss")),
        agree=joint["win_win"] + joint["loss_loss"],
    )


def scores():
    cases = outcomes.schedule()
    readings = outcomes.read_panel(cases)
    votes, grades = read(outcomes.VOTES), read(REPLAY)["discovery"]
    fidelity = read(outcomes.FAITH)
    answers = read(outcomes.PROMPTS)
    check(set(cases) == set(votes) == set(grades) == set(answers), "Missing slot")
    data = {}
    for q, r in cases.items():
        choice = r["reports"]["selected"] or {}
        first = r["reports"]["first"] or {}
        assessed = grades[q]["routes"][LITERAL]
        check(assessed["key"] == choice.get("key"), "New selection differs from discovery")
        checks = fidelity.get(q) or {}
        data[q] = dict(
            batch=r["batch"],
            genre=r["genre"],
            unseen=grades[q]["unseen"],
            intact=r["status"] == "ok",
            direct=assessed["grade"] == "DD",
            app=choice.get("app"),
            first_app=first.get("app"),
            role=choice.get("role"),
            independent=readings.get(q),
            source_check=checks.get("fidelity"),
            report_use=checks.get("role"),
            lengths={
                a: sum(len(s.split()) for s in outcomes.decisions.visible(answer).values())
                if answer
                else None
                for a, answer in answers[q].items()
            },
            **{m: resolve(votes[q][m], m, "selected") for m in outcomes.COMPARATORS},
        )
    rows = list(data.values())
    summary = compare(rows)
    summary["second"] = second_reader(rows)
    summary["attribution"] = dict(Counter(r["source_check"] or "missing" for r in rows if r["app"]))
    summary["use"] = dict(Counter(r["report_use"] or "missing" for r in rows if r["app"]))
    summary["words"] = {
        m: median(r["lengths"][m] for r in rows if r["lengths"][m] is not None)
        for m in ("unaided", *outcomes.ROUTES)
    }
    return summary, data


if __name__ == "__main__":
    result, data = scores()
    save(DECISIONS, data)
    save(SUMMARY, result)
    print(seal("use07-analysis", summary=digest(result), replay=digest(data)))
    for k, v in result.items():
        print(k, v)
