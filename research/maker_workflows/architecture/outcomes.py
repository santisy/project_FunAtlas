"""Pure-Python paired decisions. This file imports no model, server or test data."""

from __future__ import annotations

import random
from collections import defaultdict
from functools import lru_cache
from itertools import product
from math import comb


@lru_cache(maxsize=16384)
def sign(a, b):
    n = a + b
    return min(1.0, (2 * sum(comb(n, x) for x in range(min(a, b) + 1))) / (2**n))


def holm(probs):
    ordered = sorted(probs, key=lambda t: (probs[t], t))
    out = {}
    lower = 0.0
    for i, name in enumerate(ordered):
        lower = min(1.0, max(lower, probs[name] * (len(ordered) - i)))
        out[name] = lower
    return out


def power():
    rows = []
    for n in [45, 60, 75, 90, 120, 150]:
        cut = next(i for i in range(n // 2 + 1, n + 1) if sign(i, n - i) < 0.05 / 3)
        p = 0.5 + 15 / n

        def survival(z, p=p, n=n):
            return round(sum(comb(n, x) * p**x * (1 - p) ** (n - x) for x in range(z, n + 1)), 5)

        rows.append(
            dict(
                discordant=n,
                required_wins=cut,
                power=survival(cut),
                with_size=survival(max(cut, (n + 31) // 2)),
            )
        )
    return rows


def bootstrap(blocks):
    """Resample authors, keeping all of one author's questions together in each draw."""
    names = sorted(blocks)
    if len(names) < 2:
        return None
    rng = random.Random(170126)
    data = [(sum(blocks[a]), len(blocks[a])) for a in names]
    draws = []
    for _ in range(10_000):
        picks = rng.choices(data, k=len(data))
        draws.append(sum(p[0] for p in picks) / sum(p[1] for p in picks))
    draws.sort()
    return [round(draws[249], 6), round(draws[9749], 6)]


def pair(scores, authors, *, interval=False, details=False):
    n = len(scores)
    wins = [q for q, r in scores.items() if r == 1]
    losses = [q for q, r in scores.items() if r == -1]
    if any(r not in (-1, 0, 1) for r in scores.values()):
        raise ValueError("Invalid comparison")
    row = dict(
        n=n,
        wins=len(wins),
        losses=len(losses),
        unresolved=n - len(wins) - len(losses),
        p=sign(len(wins), len(losses)),
        effect=round(sum(scores.values()) / n, 6) if n else None,
    )
    if details:
        row.update(gains=wins, regressions=losses)
    if interval:
        blocks = defaultdict(list)
        for q, val in scores.items():
            blocks[authors[q]].append(val)
        row["by_author"] = bootstrap(blocks)
    return row


def compare_practical(left, right):
    # Smaller ranks mean better. Ties and disagreement are unresolved.
    votes = [(a > b) - (a < b) for a, b in zip(left, right, strict=True)]
    return votes[0] if len(votes) == 2 and votes[0] == votes[1] else 0


def verified(scores):
    if len(scores) != 2:
        raise ValueError("Missing evidence vote")
    flagged = any(int(i["error"]) for i in scores)
    return dict(
        complete=not flagged and all(r["support"] == "C" for r in scores),
        useful=not flagged and all(r["support"] != "N" for r in scores),
        flagged=flagged,
    )


def metrics(tasks, answers, evidence, ranks, windows, hidden):
    measures = {}
    for q, t in tasks.items():
        design = t["kind"] in ("design", "revision")
        letters = "HABCDU" if design else "HABCD"
        measures[q] = {}
        for a in letters:
            if not t["question"]:
                if t["family"] != "controls":
                    raise ValueError("Unanswered primary request")
                measures[q][a] = dict(
                    complete=False,
                    useful=False,
                    flagged=False,
                    first4=False,
                    both=False,
                    cited=False,
                    one=False,
                )
                continue
            r = verified([panel[q][a] for panel in evidence])
            if t["family"] != "adversarial":
                nrefs = len(set(answers[q][a]["refs"].values()))
                r["complete"] &= nrefs >= (1 if t["kind"] == "personal" else 2)
                r["useful"] &= nrefs >= 1
            if design:
                p = [panel[q][a] for panel in ranks]
                r["ranks"] = [row["rank"] for row in p]
                r["legal"] = all(int(row["legal"]) for row in p)
                r["test"] = all(int(row["test"]) for row in p)
            if t["family"] == "controls":
                wanted = set(hidden[q])
                if len(wanted) != 2:
                    raise ValueError("Bad controls")
                slate = windows[q][a]["shown"]
                r.update(
                    first4=wanted <= set(slate[:4]),
                    both=wanted <= set(slate),
                    one=not wanted.isdisjoint(slate),
                    cited=wanted <= set(answers[q][a]["refs"].values()),
                )
            measures[q][a] = r
    return measures


def attribution(tasks, metrics, windows, answers, targets):
    """A sufficient set elsewhere is a witness of availability. Unverified cases stay unclassified."""
    outcome = {}
    for q, t in tasks.items():
        if t["kind"] in ("revision", "design") or t["family"] == "adversarial" or not t["question"]:
            continue
        arms = metrics[q]
        if t["family"] == "controls":
            required = [set(targets[q])]
        else:
            required = [
                set(answers[q][a]["refs"].values())
                for a in arms
                if arms[a]["complete"] and answers[q][a]["refs"]
            ]
        buckets = {}
        for a, r in arms.items():
            w = windows[q][a]

            def any_set(available, required=required):
                return any(k.issubset(available) for k in required)

            success = r["cited"] if t["family"] == "controls" else r["complete"]
            if success:
                bucket = "success"
            elif not required:
                bucket = "undetermined"
            elif any_set(answers[q][a]["refs"].values()):
                bucket = "same_citations_incomplete"
            elif any_set(w["shown"]):
                bucket = "available_to_writer"
            elif any_set(w["considered"]):
                bucket = "lost_at_selection"
            else:
                bucket = "absent_from_candidate_window"
            buckets[a] = bucket
        outcome[q] = buckets
    return outcome


def table(qs, metric, arms):
    counts = {}
    for a in arms:
        cols = set().union(*(metric[q][a].keys() for q in qs))
        counts[a] = {
            col: sum(bool(metric[q][a][col]) for q in qs) for col in sorted(cols) if col != "ranks"
        }
    return dict(n=len(qs), arms=counts)


def decide(tasks, metric):
    by_author = {q: t["author"] for q, t in tasks.items()}
    groups = {
        "open": [
            q
            for q, t in tasks.items()
            if t["family"] == "natural" and t["kind"] in ("personal", "contrast")
        ],
        "practical": [
            q
            for q, t in tasks.items()
            if t["family"] == "natural" and t["kind"] in ("design", "revision")
        ],
        "pairs": [q for q, t in tasks.items() if t["family"] == "controls"],
        "stress": [q for q, t in tasks.items() if t["family"] == "adversarial"],
    }
    if [len(q) for q in groups.values()] != [300, 300, 144, 60]:
        raise ValueError("Changed population")
    results = {}
    contrasts = {}
    for group, ids in groups.items():
        letters = "HABCDU" if group == "practical" else "HABCD"
        lookup = {"all": ids}
        for label in ["genre", "kind", "author"]:
            for value in sorted({tasks[q][label] for q in ids}):
                lookup[f"{label}/{value}"] = [q for q in ids if tasks[q][label] == value]
        results[group] = {k: table(rows, metric, letters) for k, rows in lookup.items()}
        endpoint = "ranks" if group == "practical" else ("both" if group == "pairs" else "complete")
        for a, b in [("H", "A"), ("A", "B"), ("B", "C"), ("C", "D"), ("A", "D"), ("H", "D")] + (
            [("U", k) for k in "HABCD"] if group == "practical" else []
        ):
            deltas = {}
            for q in ids:
                left = metric[q][a][endpoint]
                right = metric[q][b][endpoint]
                deltas[q] = (
                    compare_practical(left, right)
                    if endpoint == "ranks"
                    else int(right) - int(left)
                )
            name = f"{group}/{a}{b}"
            detail = pair(deltas, by_author, interval=True, details=True)
            detail["strata"] = {
                k: pair({q: deltas[q] for q in rows}, by_author)
                for k, rows in lookup.items()
                if k != "all"
            }
            contrasts[name] = detail
    primary = holm({k: contrasts[k]["p"] for k in ("open/AD", "practical/AD", "practical/UD")})
    secondary = holm(
        {
            k: contrasts[k]["p"]
            for k in (
                group + "/" + test
                for group, test in product(("open", "practical", "pairs"), ("HA", "AB", "BC", "CD"))
            )
        }
    )
    passed = {}
    for k, pval in primary.items():
        row = contrasts[k]
        passed[k] = row["wins"] - row["losses"] >= 30 and pval < 0.05 and row["by_author"][0] > 0

    def totals(group):
        return results[group]["all"]["arms"]

    advice = totals("practical")
    safe = {
        group: (grp["D"]["flagged"] <= 15 and grp["D"]["flagged"] <= grp["A"]["flagged"] + 6)
        for group in ("open", "practical")
        if (grp := totals(group))
    }
    safe["legal"] = advice["D"]["legal"] >= max(285, max(advice[k]["legal"] for k in "AU") - 6)
    return dict(
        results=results,
        contrasts=contrasts,
        primary=primary,
        secondary=secondary,
        passed=passed,
        safe=safe,
        recommend=all(passed.values()) and all(safe.values()),
        power=power(),
    )
