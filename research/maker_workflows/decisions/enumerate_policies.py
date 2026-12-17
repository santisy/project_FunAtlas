"""Independent oracle. Play all reachable deterministic policies without precomputing routes."""

from itertools import product
from random import Random

from funatlas.studio.choice_tree import ChoiceStudy, Node, Scenario


def key(trace, node, k):
    # A history of past observations, menus and selected actions. The key has no hidden time.
    return (tuple(trace[max(0, len(trace) - k) :]), node.seen, frozenset(node.moves))


def enumerate_actions(study, k, *, limit=100000):
    """Assign actions in order of first visit across games. Branch at a new menu."""
    possible = [(0, [], 0, 0, 0, {})]
    best = optimistic = cases = steps = 0
    while possible:
        current, trace, at, wins, upper, plan = possible.pop()
        while current < len(study.scenarios):
            steps += 1
            if steps > limit:
                raise ValueError("Independent reference exceeded its state limit")
            node = study.scenarios[current].nodes[at]
            if node.outcome:
                wins += int(node.outcome == "win")
                upper += int(node.outcome != "loss")
                current += 1
                trace = []
                at = 0
                continue
            observation = key(trace, node, k)
            if observation not in plan:
                for a in node.moves:
                    possible.append((current, trace, at, wins, upper, {**plan, observation: a}))
                break
            a = plan[observation]
            trace = [*trace, (a, node.seen, tuple(sorted(node.moves)))]
            at = node.moves[a]
        else:
            cases += 1
            best = max(best, wins)
            optimistic = max(optimistic, upper)
    return (best, optimistic), cases


def follow(study, route, k):
    nodes = next(g.nodes for g in study.scenarios if g.name == route.scenario)
    i = 0
    history = []
    steps = []
    for a in route.moves:
        current = nodes[i]
        if a not in current.moves:
            raise RuntimeError("Move unavailable")
        steps.append((key(history, current, k), a))
        history.append((a, current.seen, tuple(sorted(current.moves))))
        i = current.moves[a]
    return nodes[i].outcome, steps


def certify(study, response, expected):
    k = response.previous
    n, upper = expected
    for result, goal, acceptable in (
        (response.demonstrated, n, {"win"}),
        (response.optimistic, upper, {"win", "unknown"}),
    ):
        if result is None:
            if upper != n:
                raise RuntimeError("Optimistic result is required")
            continue
        if not (
            result.achieved <= goal <= result.ceiling
            and result.solved == (result.achieved == result.ceiling)
        ):
            raise RuntimeError("Search bounds excluded a verified result")
        if (
            len({r.scenario for r in result.routes}) != len(result.routes)
            or len(result.routes) != result.achieved
        ):
            raise RuntimeError("Cloned scenario")
        chosen = {}
        for route in result.routes:
            outcome, path = follow(study, route, k)
            if outcome not in acceptable:
                raise RuntimeError("False witness")
            for signal, action in path:
                if chosen.setdefault(signal, action) != action:
                    raise RuntimeError("Conflicting action")
    if not (response.restricted.lower <= n <= upper <= response.restricted.upper):
        raise RuntimeError("Bad player bound")
    if example := response.example:
        end_a, a = follow(study, example.first, k)
        end_b, b = follow(study, example.second, k)
        x, ax = a[example.first_step - 1]
        y, ay = b[example.second_step - 1]
        if (end_a, end_b) != ("win", "win") or x != y or ax == ay:
            raise RuntimeError("Contradiction witness invalid")
        if x[1] != example.seen or x[2] != set(example.menu):
            raise RuntimeError("Reported menu changed")
    return response.demonstrated.solved and (
        response.optimistic is None or response.optimistic.solved
    )


def binary(name, tokens, labels):
    """Full binary depth two."""
    states = [Node(seen=t, moves={"A": 2 * i + 1, "B": 2 * i + 2}) for i, t in enumerate(tokens)]
    return Scenario(name=name, nodes=states + [Node(outcome=t) for t in labels])


def small():
    # All 3^6 terminal assignments on a binary depth-two and a depth-one game,
    # under each equality pattern over two observations. Menus are identical.
    for signals in product(("x", "y"), repeat=4):
        for results in product(("win", "loss", "unknown"), repeat=6):
            s0 = binary("alpha", signals[:3], results[:4])
            s1 = Scenario(
                name="beta",
                nodes=[
                    Node(seen=signals[-1], moves={"A": 1, "B": 2}),
                    Node(outcome=results[-2]),
                    Node(outcome=results[-1]),
                ],
            )
            yield ChoiceStudy(scenarios=[s0, s1])


def mixed(count, seed=2417):
    """Random sparse nested trees with repeated signals, variable menus and partial information."""
    rng = Random(seed)
    for _ in range(count):
        scenarios = []
        for j in range(rng.randint(1, 4)):
            nodes = []
            waiting = [0]
            for d in waiting:
                if d >= 4 or (d > 0 and rng.random() < 0.68):
                    nodes.append(Node(outcome=rng.choice(["win", "loss", "loss", "unknown"])))
                    continue
                menu = rng.choice(
                    [
                        ("play", "stop"),
                        ("stop", "play"),
                        ("pass",),
                        ("play", "go"),
                        ("go", "stop", "stay"),
                    ]
                )
                moves = {}
                for a in menu:
                    moves[a] = len(waiting)
                    waiting.append(d + 1)
                nodes.append(Node(seen=rng.choice(["x", "y", "y"]), moves=moves))
            scenarios.append(Scenario(name=f"g{j}", nodes=nodes))
        yield ChoiceStudy(scenarios=scenarios)
