"""Enumerate every three-case diagnosis with two edits, two tests and two answer symbols."""

from collections import Counter
from itertools import product
from random import Random

from funatlas.studio.design_probes import Observation, Plan, Request
from funatlas.studio.probe_choice import advise
from research.maker_workflows.architecture.common import check, digest, save

from .oracle import compatible, exhaustive, groups, verify_witness


def cases():
    names = ("one", "two", "three")
    edits = (("ease",), ("keep",), ("ease", "keep"))
    outputs = (("no",), ("yes",), ("no", "yes"))
    for choices in product(edits, repeat=3):
        worlds = {
            name: dict(assumption="Assume " + name, acceptable=best)
            for name, best in zip(names, choices, strict=True)
        }
        for x, y in product(list(product(outputs, repeat=3)), repeat=2):
            probes = {
                name: dict(
                    instruction="Test " + name,
                    cost=price,
                    possible=dict(zip(names, matrix, strict=True)),
                )
                for name, price, matrix in (("first", 2, x), ("second", 1, y))
            }
            yield Plan(
                goal="Choose one intervention.",
                build="board",
                edits={"ease": "Ease the timer.", "keep": "Keep the timer."},
                scenarios=worlds,
                probes=probes,
                budget=3,
            )


def varied(seed, count):
    rng = Random(seed)
    for _ in range(count):
        edits = {"choice-" + str(i): f"Edit {i}" for i in range(rng.randint(2, 6))}
        labels = ["observed-" + str(i) for i in range(rng.randint(2, 4))]
        worlds = {
            "case-" + str(i): dict(
                assumption=f"World {i}",
                acceptable=rng.sample(sorted(edits), rng.randint(1, min(3, len(edits)))),
            )
            for i in range(rng.randint(2, 8))
        }
        probes = {
            f"test-{i}": dict(
                instruction=f"Check {i}",
                cost=rng.randint(1, 8),
                possible={k: rng.sample(labels, rng.randint(1, 2)) for k in worlds},
            )
            for i in range(rng.randint(0, 6))
        }
        yield Plan(
            goal="Select one allowed proposal.",
            build="case",
            edits=edits,
            scenarios=worlds,
            probes=probes,
            budget=100,
        )


def replay(plan):
    def visit(alive, observations, budget, required=None):
        state = advise(Request(plan=plan, identity=plan.identity, observed=observations))
        check(alive == state.surviving and budget == state.remaining_budget, "Wrong survivors")
        check(set(state.compatible_edits) == compatible(plan, alive), "Not robust")
        if required is not None:
            check(required == state.required_budget, "Incorrect future cost")
        if state.status == "ready":
            check(
                state.compatible_edits and state.next_step is None and state.required_budget == 0,
                "Premature",
            )
            return 0, 1
        if state.status == "indistinguishable":
            check(verify_witness(plan, state.conflict), "No ambiguity witness")
            return None, 1
        step = state.next_step
        check(state.status == "test" and step is not None, "Unexpected response")
        check(all(step.probe != old.probe for old in observations), "Repeated costly test")
        expected = groups(plan, step.probe, alive)
        check(expected.keys() == step.outcomes.keys(), "Missing outcome")
        costs = []
        branches = 1
        for output, options in expected.items():
            visible = step.outcomes[output]
            check(
                visible.surviving == list(options)
                and set(visible.compatible_edits) == compatible(plan, options),
                "Wrong branch",
            )
            price, n = visit(
                list(options),
                [*observations, Observation(probe=step.probe, outcome=output)],
                budget - step.cost,
                visible.further_cost,
            )
            check(price is not None, "No guarantee")
            branches += n
            costs.append(price + step.cost)
        check(max(costs) == state.required_budget, "Incorrect announced cost")
        return max(costs), branches

    return visit(sorted(plan.scenarios), [], plan.budget)


def assess(dataset):
    stats = Counter()
    for plan in dataset:
        answer = advise(Request(plan=plan))
        target = exhaustive(plan)
        expected = target[0] if target else None
        check(answer.required_budget == expected, "Cost mismatch")
        if target and target[0]:
            check(answer.next_step and answer.next_step.probe == target[2], "Unexpected decision")
            short = plan.model_copy(update={"budget": expected - 1})
            stop = advise(Request(plan=short))
            check(stop.status == "over_budget" and not stop.next_step, "Budget failure")
        cost, calls = replay(plan)
        check(cost == expected, "Replay mismatch")
        stats[answer.status] += 1
        stats["calls"] += calls
        stats["count"] += 1
    return dict(stats)


if __name__ == "__main__":
    from pathlib import Path

    result = dict(binary=assess(cases()), larger=assess(varied(208034, 4096)))
    save(Path(".cache/work/decision_questions/exact.json"), result)
    print(result, digest(result))
