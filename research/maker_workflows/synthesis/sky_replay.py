"""Replay all released Sky Post states against the generic audit without executing game scripts."""

from collections import Counter
from time import perf_counter

from funatlas.studio.choice_audit import _reach, _recovery, _State, inspect
from funatlas.studio.choice_tree import ChoiceStudy, Route, explore
from scripts.studio.trial4.domain import GOAL, INPUT, SEEDS, TOTAL, proof
from scripts.studio.trial4.reviewer import screen

from .choice_oracle import validate_paths
from .cohort import ROOT, fingerprint, immutable, read, require

RESULT = ROOT / "choices"


def public_tree(chart, seed):
    states = chart["skies"][str(seed)]

    def walk(prefix):
        path = "".join(prefix)
        if len(path) == 6:
            return "win" if states[path]["km"] >= GOAL else "loss"
        summary, names = screen(chart, seed, path)
        art = [chart["cards"][i]["art"] for i in states[path]["cards"]]
        return fingerprint([summary, names, art]), [str(i) for i in range(len(names))]

    return explore(str(seed), walk)


def inspect_table(chart, scenario, facts):
    sky = chart["skies"][scenario.name]
    root = _State(scenario, 0, _reach(scenario))
    losses = Counter()
    won = 0
    cases = []
    for path in sorted(sky):
        route = Route(scenario=scenario.name, moves=list(path))
        rec = _recovery(root, route)
        if len(path) < 6:
            choices = {str(i) for i in range(len(sky[path]["cards"]))}
            require(
                set(rec.next_winning + rec.next_losing) == choices and not rec.next_unknown,
                "Wrong menu",
            )
            for move in choices:
                possible = any(
                    state["km"] >= GOAL and k.startswith(path + move) and len(k) == 6
                    for k, state in sky.items()
                )
                require(possible == (move in rec.next_winning), "Invalid continuation")
            continue
        if sky[path]["km"] >= GOAL:
            require(
                not rec.lost_opportunity and not rec.winning_line and rec.possible.lower == 1,
                "Unexpected rescue",
            )
            won += 1
            continue
        step = rec.lost_opportunity
        rescue = rec.winning_line
        require(step and rescue and rec.possible.upper == 0, "Missed proof")
        other = "".join(rescue.moves)
        require(
            other[: step - 1] == path[: step - 1]
            and other[step - 1] != path[step - 1]
            and sky[other]["km"] >= GOAL,
            "Invalid counterfactual",
        )
        options = [s for p, s in sky.items() if p.startswith(path[:step]) and len(p) == 6]
        require(options and max(s["km"] for s in options) < GOAL, "Not all continuations failed")
        losses[str(step)] += 1
        cases.append(
            dict(
                route=path,
                step=step,
                alternative=other,
                continuations=len(options),
                original_km=sky[path]["km"],
                alternative_km=sky[other]["km"],
            )
        )
    require(
        won == facts["won"]
        and len(cases) + won == TOTAL
        and losses == Counter(facts["firstIrreversible"]),
        "Drift against published proof",
    )
    return dict(
        states=len(sky),
        won=won,
        lost=len(cases),
        by_move=dict(losses),
        example=min(cases, key=lambda r: r["step"]),
        routes=fingerprint(cases),
    )


def main():
    data = {}
    totals = Counter()
    times = []
    for path in sorted(INPUT.glob("*/*/*/chart.json")):
        chart = read(path)
        saved = read(path.with_name("proof.json"))
        rebuilt = proof(chart)
        require(rebuilt["routes"] == saved["routes"], "Earlier verifier changed")
        scenarios = [public_tree(chart, s) for s in SEEDS]
        start = perf_counter()
        result = inspect(ChoiceStudy(scenarios=scenarios, build=saved["digest"]))
        times.append((perf_counter() - start) * 1000)
        validate_paths(ChoiceStudy(scenarios=scenarios), result)
        rows = {}
        for sc in scenarios:
            facts = saved["routes"][sc.name]
            rows[sc.name] = inspect_table(chart, sc, facts)
            counts = rows[sc.name]
            totals.update(
                states=counts["states"],
                won=counts["won"],
                lost=counts["lost"],
                early=sum(v for k, v in counts["by_move"].items() if int(k) < 6),
            )
        require(result.hindsight.lower == 2 and not result.unknown, "Unexpected sky")
        label = str(path.parent.relative_to(INPUT))
        data[label] = dict(report=result.model_dump(), routes=rows)
        print(label, result.wins, result.losses, result.visible.lower, flush=True)
    require(
        len(data) == 8 and totals["won"] + totals["lost"] == 16 * TOTAL,
        "Incomplete chart verification",
    )
    distinct = {}
    for v in data.values():
        prior = distinct.setdefault(v["report"]["build"], v)
        require(prior == v, "Identical chart returned different proofs")
    unique = Counter()
    for v in distinct.values():
        for row in v["routes"].values():
            unique.update(
                states=row["states"],
                won=row["won"],
                lost=row["lost"],
                early=row["lost"] - row["by_move"].get("6", 0),
            )
    immutable(
        RESULT / "sky-policy.json", dict(builds=data, totals=dict(totals), distinct=dict(unique))
    )
    print(len(distinct), "distinct charts", unique)
    print(totals, "max ms", round(max(times), 1), flush=True)


if __name__ == "__main__":
    main()
