"""Reproduce the paired trial from votes.csv using only the Python 3.10+ standard library."""

from __future__ import annotations

import csv
import json
import math
import random
import re
from collections import Counter, defaultdict
from pathlib import Path

GENRES = ("deckbuilder", "puzzle", "management", "idle", "arcade", "tabletop")
KINDS = {
    "open": ("personal", "contrast"),
    "practical": ("design", "revision"),
    "pairs": ("pair",),
    "stress": ("population", "cause", "motive", "transfer", "version"),
}
EXPOSURE = ("first4", "both", "one", "cited")
KEYS = ["item", "group", "kind", "genre", "block", "arm", "refs"]
RATINGS = ["support", "error", "rank", "legal", "test"]
COLUMNS = KEYS + [k + suffix for suffix in ("1", "2") for k in RATINGS] + list(EXPOSURE)
EXPECTED = {"open": 300, "practical": 300, "pairs": 144, "stress": 60}
PRIMARY = ("open/AD", "practical/AD", "practical/UD")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def arms(group):
    return "HABCDU" if group == "practical" else "HABCD"


def decode(row):
    """Verify the safe fields before applying the locked response criteria."""
    group = row["group"]
    require(set(row) == set(COLUMNS) and None not in row.values(), "Missing columns")
    require(group in KINDS and row["kind"] in KINDS[group], "Unknown task")
    require(row["genre"] in GENRES, "Unknown genre")
    require(re.fullmatch("Q[0-9]{3}", row["item"]), "Unknown case")
    require(re.fullmatch("B[0-9]{2}", row["block"]), "Unknown author")
    require(row["arm"] in list(arms(group)), "Unknown method")
    require(row["refs"] in ("0", "1", "2"), "Bad citation count")
    nrefs = int(row["refs"])
    require(row["arm"] != "U" or not nrefs, "Unaided response cited reports")
    bit = ("0", "1")
    supports, failures, ranks, feasible, tests = [], [], [], [], []
    blank = group == "pairs" and row["support1"] == ""
    for i in ("1", "2"):
        credit, flag, rank, legal, test = [row[k + i] for k in RATINGS]
        if blank:
            require(not (credit or flag or nrefs), "Unexpected grade")
            credit, flag = "N", "0"
        require(credit in ("C", "P", "N") and flag in bit, "Unknown evidence vote")
        supports.append(credit)
        failures.append(int(flag))
        if group == "practical":
            require(rank in list("123456") and legal in bit and test in bit, "Bad design vote")
            ranks.append(int(rank))
            feasible.append(int(legal))
            tests.append(int(test))
        else:
            require(not (rank or legal or test), "Unexpected design grades")
    minimum = 0 if group == "stress" else 1 if row["kind"] == "personal" else 2
    outcome = {
        "complete": not any(failures) and supports == ["C", "C"] and nrefs >= minimum,
        "useful": not any(failures) and "N" not in supports and (not minimum or nrefs >= 1),
        "flagged": any(failures),
    }
    if ranks:
        outcome.update(ranks=ranks, legal=all(feasible), test=all(tests))
    if group == "pairs":
        require(all(row[k] in bit for k in EXPOSURE), "Missing known-target checks")
        outcome.update({k: bool(int(row[k])) for k in EXPOSURE})
        require(row["first4"] <= row["both"] <= row["one"], "Impossible retrieval")
        require(row["cited"] <= row["both"], "Impossible citation")
        require(not outcome["cited"] or nrefs == 2, "Missing citation")
        require(not blank or not outcome["one"], "Blank assignment with a match")
    else:
        require(not any(row[k] for k in EXPOSURE), "Unexpected known-target checks")
    return outcome


def load_votes(path):
    items = {}
    with path.open(encoding="utf-8", newline="") as f:
        rows = csv.DictReader(f)
        require(rows.fieldnames == COLUMNS, "Unexpected column layout")
        for row in rows:
            score = decode(row)
            key = row["item"]
            header = {x: row[x] for x in KEYS[1:5]}
            shared, by_method = items.setdefault(key, (header, {}))
            require(shared == header and row["arm"] not in by_method, "Conflicting assignment")
            by_method[row["arm"]] = score
    require(len(items) == sum(EXPECTED.values()), "Changed population")
    blocks = {"open": 25, "practical": 25, "pairs": 6, "stress": 5}
    by_group = defaultdict(list)
    for header, by_method in items.values():
        group = header["group"]
        require(set(by_method) == set(arms(group)), "Missing method")
        if group == "practical":
            for i in (0, 1):
                tiers = {r["ranks"][i] for r in by_method.values()}
                require(tiers == set(range(1, max(tiers) + 1)), "Skipped rank")
        by_group[group].append((header, by_method))
    for group, total in EXPECTED.items():
        held = [meta for meta, _ in by_group[group]]
        require(len(held) == total, "Changed group size")
        genres = Counter(t["genre"] for t in held)
        require(all(genres[g] * len(GENRES) == total for g in GENRES), "Changed genre balance")
        authors = Counter(t["block"] for t in held)
        require(len(authors) == blocks[group], "Changed author count")
        require(all(n * blocks[group] == total for n in authors.values()), "Unbalanced authors")
        kinds = Counter(t["kind"] for t in held)
        require(all(kinds[k] * len(KINDS[group]) == total for k in KINDS[group]), "Changed kinds")
        if group in ("open", "practical"):
            assignment = {(t["block"], t["genre"], t["kind"]) for t in held}
            require(len(assignment) == total, "Missing author assignment")
    require(
        {t["block"] for t, _ in by_group["open"]} == {t["block"] for t, _ in by_group["practical"]},
        "Natural authors differ",
    )
    return by_group


def difference(group, old, new):
    if group == "practical":
        first, second = [x - y for x, y in zip(old["ranks"], new["ranks"], strict=True)]
        return int(min(first, second) > 0) - int(max(first, second) < 0)
    end = "both" if group == "pairs" else "complete"
    return int(new[end]) - int(old[end])


def sign_test(wins, losses):
    # Sum the exact binomial weights in both tails. Ties never leave the effect denominator.
    n = wins + losses
    count = sum(math.comb(n, k) for k in range(n + 1) if abs(2 * k - n) >= abs(wins - losses))
    return count / (1 << n)


def correct(raw):
    ordered = sorted(raw, key=raw.get)
    values = {}
    for i, name in enumerate(ordered):
        values[name] = min(1.0, max([*values.values(), raw[name] * (len(raw) - i)]))
    return values


def author_interval(net):
    # The balanced authors already passed the checks in load_votes.
    blocks = [net[k] for k in sorted(net)]
    random_float = random.Random(170126).random
    draws = []
    size = len(blocks)
    for _ in range(10000):
        draws.append(sum(blocks[int(random_float() * size)] for _ in range(size)))
    draws.sort()
    return [round(draws[i] / 300, 6) for i in (249, 9749)]


def summarize(group, rows, methods, interval=False):
    baseline, challenger = methods
    outcomes = Counter()
    net = Counter()
    for meta, scores in rows:
        delta = difference(group, scores[baseline], scores[challenger])
        outcomes[delta] += 1
        net[meta["block"]] += delta
    n = len(rows)
    result = dict(
        n=n,
        wins=outcomes[1],
        losses=outcomes[-1],
        unresolved=outcomes[0],
        effect=round((outcomes[1] - outcomes[-1]) / n, 6),
        p=sign_test(outcomes[1], outcomes[-1]),
    )
    if interval:
        require(n == 300 and len(net) == 25, "Expected the full natural cohort")
        result["by_author"] = author_interval(net)
    return result


def analyze(votes):
    totals = {}
    comparisons = {}
    for group, rows in votes.items():
        totals[group] = {
            method: {
                field: sum(score[method][field] for _, score in rows)
                for field in rows[0][1][method]
                if field != "ranks"
            }
            for method in arms(group)
        }
        pairs = ["HA", "AB", "BC", "CD", "AD", "HD"]
        if group == "practical":
            pairs += ["U" + letter for letter in "HABCD"]
        for pair in pairs:
            name = group + "/" + pair
            comparisons[name] = summarize(group, rows, pair, name in PRIMARY)
    primary = correct({k: comparisons[k]["p"] for k in PRIMARY})
    secondary = correct(
        {
            name: result["p"]
            for name, result in comparisons.items()
            if name.split("/")[0] != "stress" and name.split("/")[1] in ("HA", "AB", "BC", "CD")
        }
    )
    passed = {}
    for name, p in primary.items():
        value = comparisons[name]
        passed[name] = p < 0.05 and value["effect"] >= 0.10 and value["by_author"][0] > 0
    safe = {}
    for group in ("open", "practical"):
        readings = totals[group]
        safe[group] = readings["D"]["flagged"] <= min(15, readings["A"]["flagged"] + 6)
    rules = totals["practical"]
    safe["legal"] = rules["D"]["legal"] >= 285 and all(
        rules[method]["legal"] - rules["D"]["legal"] <= 6 for method in ("A", "U")
    )
    return dict(
        totals=totals,
        comparisons=comparisons,
        primary=primary,
        secondary=secondary,
        passed=passed,
        safe=safe,
        recommend=all([*passed.values(), *safe.values()]),
    )


def main():
    folder = Path(__file__).resolve().parent
    computed = analyze(load_votes(folder / "votes.csv"))
    require(computed == json.loads((folder / "results.json").read_text()), "Result changed")
    print("Verified all 804 assignments, 29 contrasts and two comparison families.")
    for name in PRIMARY:
        r = computed["comparisons"][name]
        print(
            name,
            "wins",
            r["wins"],
            "losses",
            r["losses"],
            "neutral",
            r["unresolved"],
            "net",
            f"{r['effect']:+.1%}",
            "adjusted p",
            computed["primary"][name],
        )
    print("Preregistered default change supported", computed["recommend"])


if __name__ == "__main__":
    main()
