"""Report both stages and the uncovered tasks. Keep optional diagnostics out of primary tests."""

from __future__ import annotations

import argparse
from collections import Counter
from statistics import median

from .assignment import RANKS
from .common import WORK, check, digest, read, save, seal
from .decisions import ANSWERS, BALLOTS, COMPARATORS, FAITH, setup
from .extraction import RESULTS, VIEWS
from .frame import FRAME, STUDY
from .masked import CONTROLS, verdicts
from .metrics import resolve, sign_test, summarize_group
from .reading import grades, primary, secondary

SUMMARY = WORK / "analysis.json"
SUMMARY_ROWS = WORK / "comparisons.json"


def extraction():
    source, sample, windows = read(RESULTS), read(STUDY), read(FRAME)
    pre, post = primary(), secondary()
    check(len(pre) == len(sample["audit"]), "Invalid reading sample")
    audit_keys = sample["audit"]
    opportunities = {k: pre[i][0] for i, k in enumerate(audit_keys, 1)}
    totals = {}
    for label in ["dev", "study", "cue", "other"]:
        rows = [
            k
            for k in (sample["dev"] if label == "dev" else sample["study"])
            if label in ("study", "dev") or windows[k]["stratum"] == label
        ]
        groups = {v: {k for k in rows if source[k][v]["status"] == "supported"} for v in VIEWS}
        extra = len(groups["window"] - groups["span"])
        lost = len(groups["span"] - groups["window"])
        audits = set(rows).intersection(audit_keys)
        opportunities_here = {k for k in audits if opportunities[k] != "N-"}
        result = dict(
            n=len(rows),
            gain=extra,
            loss=lost,
            sign_p=sign_test(extra, lost),
            checked=len(audits),
            opportunities=len(opportunities_here),
            reading=dict(Counter(opportunities[k] for k in audits)),
        )
        for v in VIEWS:
            checked = groups[v] & audits
            sound = {k for k in checked if post[k, v][0] == "yes"}
            result[v] = dict(
                disposition=dict(Counter(source[k][v]["status"] for k in rows)),
                eligible=len(groups[v]),
                roles=dict(Counter(source[k][v]["kind"] for k in groups[v])),
                reading=dict(Counter(post[k, v][0] for k in checked)),
                accepted=len(sound),
                proposed=len(checked),
                captured=len(sound & opportunities_here),
            )
        totals[label] = result
    return dict(population=sample["counts"], samples=totals)


def direction(rows):
    return {
        "n": len(rows),
        **dict(Counter("win" if r > 0 else "loss" if r < 0 else "unresolved" for r in rows)),
    }


def compare():
    tasks, pairs = setup()
    controls = {
        k: g
        for k, (g, reason) in zip(
            sorted(pairs), grades(CONTROLS, len(pairs), ("near", "distinct")).values(), strict=True
        )
    }
    ballots, reader, answers = read(BALLOTS), verdicts(), read(ANSWERS)
    rows = {q: {c: resolve(ballots[q][c], c) for c in COMPARATORS} for q in tasks}
    groups = {}
    for name in ("primary", "related"):
        group = {q: t for q, t in tasks.items() if t["group"] == name}
        summary = summarize_group(group, rows, COMPARATORS)
        summary["controls"] = {
            label: direction(
                [
                    rows[q]["control"]["delta"]
                    for q, t in group.items()
                    if controls.get(t["assignment"]) == label
                ]
            )
            for label in ("near", "distinct")
        }
        summary["answer_words"] = {
            arm: median(
                sum(len(a[field].split()) for field in ("action", "reason", "test"))
                for q in group
                if (a := answers[q][arm])
            )
            for arm in ["extended", *COMPARATORS]
        }
        groups[name] = summary
    checks = Counter()
    for q, (op, choice, _) in reader.items():
        v = rows[q][op]["delta"]
        u = 1 if choice == "extended" else -1 if choice == op else 0
        checks["reader_" + ("win" if u > 0 else "loss" if u < 0 else "tie")] += 1
        checks["panel_" + ("win" if v > 0 else "loss" if v < 0 else "unresolved")] += 1
        checks["agree_three_way"] += v == u
        checks["both_decisive"] += bool(v * u)
        checks["decisive_agreement"] += v * u > 0
    groups["validation"] = dict(checks)
    ranks = read(RANKS)
    groups["reach"] = {}
    for method in ("dense", "bm25", "hybrid"):
        counts = Counter(row[method]["selected"] for row in ranks.values())
        positions = [r[method]["rank"] for r in ranks.values() if r[method]["rank"]]
        groups["reach"][method] = dict(
            valid=len(ranks),
            found=len(positions),
            top8=sum(i <= 8 for i in positions),
            median_when_found=median(positions),
            titles=len(set(counts) - {None}),
            max_uses=max(n for k, n in counts.items() if k),
        )
    groups["matching"] = dict(
        titles=len(pairs),
        controls=dict(Counter(controls.values())),
        max_gap=max(p["word_gap"] for p in pairs.values()),
        median_gap=median(p["word_gap"] for p in pairs.values()),
        median_detail=median(len(p["added"].split()) for p in pairs.values()),
        median_control=median(len(p["control"].split()) for p in pairs.values()),
    )
    return groups, rows


def usage_context():
    out = {}
    tasks, _ = setup()
    records = read(FAITH)
    for group in ("primary", "related"):
        out[group] = {}
        for arm in ("original", "extended", "control"):
            entries = [records[q].get(arm) for q, t in tasks.items() if t["group"] == group]
            stats = {
                label: dict(Counter(row[label] if row else "absent" for row in entries))
                for label in ("role", "fit", "fidelity")
            }
            stats["faithful_extra"] = sum(
                1
                for row in entries
                if row and row["role"] == "extra" and row["fidelity"] == "faithful"
            )
            out[group][arm] = stats
    return out


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--only-pairs", action="store_true")
    args = cli.parse_args()
    groups, rows = compare()
    for name in ("primary", "related"):
        for arm in COMPARATORS:
            s = groups[name]["arms"][arm]
            print(
                name,
                arm,
                s["wins"],
                s["losses"],
                s["unresolved"],
                round(s["net"] * 100, 1),
                s["rules"],
                s["comparator_rules"],
                s["complete"],
            )
    print("Independent reading", groups["validation"])
    if not args.only_pairs:
        summary = dict(extraction=extraction(), comparison=groups, use=usage_context())
        save(SUMMARY, summary)
        save(SUMMARY_ROWS, rows)
        print("Extended", summary["use"]["primary"]["extended"])
        print("Analysis", seal("17-outcomes", analysis=digest(summary), decisions=digest(rows)))


if __name__ == "__main__":
    main()
