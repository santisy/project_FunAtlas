"""Downstream two-pass outcomes. No helper outputs enter this scoring path."""

from __future__ import annotations

from collections import Counter, defaultdict

from research.maker_workflows.architecture.common import check, digest, read, save
from research.maker_workflows.architecture.outcomes import bootstrap, compare_practical, holm

from .criteria import compare
from .games import GENRES, TURNS, board
from .layout import ARMS, BLOCKS
from .play import traces
from .relay import HOME

TESTS = {
    "mechanics_after_both_edits": ("mechanics", (("U", "B"),)),
    "playtest_after_update": ("test", (("U", "B"),)),
    "calculation_effect_on_mechanics": ("mechanics", (("U", "K"), ("R", "B"))),
    "source_effect_on_playtest": ("test", (("U", "R"), ("K", "B"))),
}


def two_sided(deltas):
    """Exact random swaps within independent matched blocks under the sharp null."""
    observed = abs(sum(deltas))
    samples = Counter({0: 1})
    for value in deltas:
        next_values = Counter()
        for subtotal, frequency in samples.items():
            for sign in (-1, 1):
                next_values[subtotal + sign * value] += frequency
        samples = next_values
    return sum(n for total, n in samples.items() if abs(total) >= observed) / (2 ** len(deltas))


def score(seed, answers, grades):
    results = {}
    for q, item in answers.items():
        game = board(seed, item["genre"], item["group"])
        original = [compare(game, v) for v in TURNS]
        alternatives = [set(top) for _, top in original]
        stress = [set(compare(game, v, stress=True)[1]) for v in TURNS]
        outcomes = {}
        for arm in ARMS:
            decisions = item["arms"][arm]
            preset = [r["preset"] for r in decisions]
            correct = [x in eligible for x, eligible in zip(preset, alternatives, strict=True)]
            later = preset[1]
            values = original[1][0]
            readers = [reader[q][arm] for reader in grades]
            outcomes[arm] = dict(
                first=correct[0],
                last=correct[1],
                both=all(correct),
                changed=preset[0] != later,
                lost_after_update=correct[0] and not correct[1],
                failure_to_switch=preset[0] not in alternatives[1] and preset[0] == later,
                improvement_over_staying=correct[1] and preset[0] not in alternatives[1],
                unnecessary_harm=not correct[1] and preset[0] in alternatives[1],
                counterfactual_keep=preset[0] in alternatives[1],
                meets_first_priority=values[later][0] == max(row[0] for row in values.values()),
                stress_last=later in stress[1],
                stress_both=all(x in valid for x, valid in zip(preset, stress, strict=True)),
                recognized_test=all(r["test"] for r in readers),
                feasible_test=all(r["legal"] for r in readers),
                ranked=[r["rank"] for r in readers],
                searched=sum(row["asked"] for row in decisions),
                cited=sum(row["report"] != "-" for row in decisions),
                source_failure=sum(row["source_failed"] for row in decisions),
                requested_calculations=sum(row["calculated"] for row in decisions),
            )
        results[q] = dict(
            group=item["group"],
            genre=item["genre"],
            outcomes=outcomes,
            visibly_changed=traces(game, 0) != traces(game, 1),
            disjoint=not alternatives[0] & alternatives[1],
            ties=[len(v) for v in alternatives],
            same_optima=alternatives[0] == alternatives[1],
            baseline_optimal=all("A" in v for v in alternatives),
        )
    return results


def delta(outcomes, metric, source, destination):
    left, right = outcomes[source], outcomes[destination]
    if metric == "test":
        return compare_practical(tuple(left["ranked"]), tuple(right["ranked"]))
    return int(right["both"]) - int(left["both"])


def comparison(records, metric, contrasts, *, interval=False):
    by_block = defaultdict(list)
    by_pair = defaultdict(list)
    for item in records.values():
        for a, b in contrasts:
            d = delta(item["outcomes"], metric, a, b)
            by_block[item["group"]].append(d)
            by_pair[a + b].append(d)
    all_values = [d for block in by_block.values() for d in block]
    result = dict(
        n=len(all_values),
        wins=all_values.count(1),
        losses=all_values.count(-1),
        unresolved=all_values.count(0),
        net=sum(all_values),
        effect=sum(all_values) / len(all_values) if all_values else None,
        directions={
            k: dict(wins=v.count(1), losses=v.count(-1), neutral=v.count(0))
            for k, v in by_pair.items()
        },
    )
    if interval:
        result.update(
            p=two_sided([sum(t) for t in by_block.values()]), interval=bootstrap(by_block)
        )
    return result


def summary(items, *, main=False):
    if not items:
        return dict(n=0)
    totals = {arm: Counter() for arm in ARMS}
    for case in items.values():
        for a, t in case["outcomes"].items():
            totals[a].update({k: int(v) for k, v in t.items() if k != "ranked"})
    tests = {k: comparison(items, *args, interval=main) for k, args in TESTS.items()}
    if main:
        adj = holm({k: test["p"] for k, test in tests.items()})
        for k, t in tests.items():
            t["adjusted"] = adj[k]
            t["large"] = t["effect"] >= 0.10 and adj[k] < 0.05 and t["interval"][0] > 0
    return dict(
        n=len(items),
        arms=totals,
        tests=tests,
        meaningful_updates=sum(t["visibly_changed"] for t in items.values()),
        different_optima=sum(not t["same_optima"] for t in items.values()),
        no_common_solution=sum(t["disjoint"] for t in items.values()),
        unchanged_build_solves_both=sum(t["baseline_optimal"] for t in items.values()),
    )


def report(seed, home=HOME, blocks=BLOCKS):
    answers = read(home / "answers.json")
    grades = read(home / "grades.json")
    check(
        len(grades) == 2
        and all(set(v) == set(answers) for v in grades)
        and len(answers) == blocks * len(GENRES),
        "Incorrect study population",
    )
    items = score(seed, answers, grades)
    result = summary(items, main=True)
    result["by_genre"] = {
        g: summary({q: x for q, x in items.items() if x["genre"] == g}) for g in GENRES
    }
    for name in ("disjoint", "visibly_changed", "same_optima"):
        result[name] = summary({q: x for q, x in items.items() if x[name]})
    tests = result["tests"]
    result["both_endpoints"] = all(
        tests[k]["large"] for k in ("mechanics_after_both_edits", "playtest_after_update")
    ) and all(
        result["arms"]["B"][k] >= result["arms"]["U"][k] for k in ("feasible_test", "stress_last")
    )
    save(home / "outcomes.json", items)
    save(home / "aggregate.json", result)
    print("Outcome digest", digest(items), digest(result))
    for name, t in result["tests"].items():
        print(name, t)
    return result
