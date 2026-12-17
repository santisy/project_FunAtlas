"""Independent path compatibility oracle for visible policies. CPU and synthetic data only."""

from collections import Counter
from itertools import product
from random import Random

from funatlas.studio.choice_audit import inspect
from funatlas.studio.choice_tree import ChoiceStudy, Route, explore

from .cohort import ROOT, fingerprint, immutable, require


def paths(game):
    """Enumerate each leaf and the complete visible histories constraining its moves."""
    stack = [(0, {}, (), ())]
    result = {}
    while stack:
        i, restrictions, history, moves = stack.pop()
        s = game.nodes[i]
        if s.outcome:
            result[moves] = (s.outcome, restrictions)
            continue
        h = (*history, (s.seen, tuple(sorted(s.moves))))
        for name, j in s.moves.items():
            stack.append((j, {**restrictions, h: name}, (*h, name), (*moves, name)))
    return result


def possible(groups):
    """Brute force Cartesian product of one compatible winning trajectory per scenario or a skip."""
    best = 0
    candidates = [[None, *choices] for choices in groups]
    for selected in product(*candidates):
        count = sum(r is not None for r in selected)
        if count <= best:
            continue
        seen = {}
        if all(
            seen.setdefault(k, v) == v
            for record in selected
            if record is not None
            for k, v in record.items()
        ):
            best = count
            if best == len(groups):
                break
    return best


def check(study, report):
    options = {g.name: paths(g) for g in study.scenarios}
    for field, allow in (("lower", {"win"}), ("upper", {"win", "unknown"})):
        choices = [
            [strategy for end, strategy in rows.values() if end in allow]
            for rows in options.values()
        ]
        require(getattr(report.visible, field) == possible(choices), "Policy mismatch")
        require(
            getattr(report.hindsight, field) == sum(bool(row) for row in choices),
            "Incorrect scenario ceiling",
        )
    validate_paths(study, report, options)


def validate_paths(study, report, options=None):
    if options is None:
        options = {g.name: paths(g) for g in study.scenarios}
    seen = {}
    require(
        report.visible.lower
        == len({r.scenario for r in report.visible_witnesses})
        == len(report.visible_witnesses),
        "Unreplayable optimum",
    )
    for r in report.visible_witnesses:
        end, moves = options[r.scenario][tuple(r.moves)]
        require(
            end == "win" and all(seen.setdefault(k, v) == v for k, v in moves.items()),
            "Conflicting player-visible decisions",
        )
    if not report.unknown and report.hindsight.lower > report.visible.lower:
        require(report.conflict is not None, "Missed unavoidable conflict")
    if c := report.conflict:
        common = None
        for route in c.wins:
            end, actions = options[route.scenario][tuple(route.moves)]
            require(
                end == "win" and route.moves[: len(c.prefix)] == c.prefix,
                "Invalid conflict witness",
            )
            history = next(k for k in actions if len(k) == 2 * len(c.prefix) + 1)
            require([i[0] for i in history[::2]] == c.observed, "Observation mismatch")
            if common is None:
                common = history
            require(history == common, "Different histories")
            for move, names in c.ruled_out.items():
                branch = (*c.prefix, move)
                endings = {
                    o
                    for seq, (o, _) in options[route.scenario].items()
                    if seq[: len(branch)] == branch
                }
                require(
                    names and (route.scenario in names) == (endings == {"loss"}),
                    "Unwarranted exclusion",
                )
                require(
                    (route.scenario in c.options[move]) == ("win" in endings),
                    "Missed viable action",
                )
    if r := report.replay:
        table = options[r.route.scenario]
        path = tuple(r.route.moves)
        here = [o for seq, (o, _) in table.items() if seq[: len(path)] == path]
        require(
            here
            and r.possible.lower == int("win" in here)
            and r.possible.upper == int(any(x != "loss" for x in here)),
            "Bad trace",
        )
        after = [
            {end for seq, (end, _) in table.items() if seq[:i] == path[:i]}
            for i in range(len(path) + 1)
        ]
        first = next(
            (i for i in range(1, len(after)) if after[i] == {"loss"} and "win" in after[i - 1]),
            None,
        )
        require(r.lost_opportunity == first and bool(r.winning_line) == bool(first), "Bad deadline")
        if first:
            win = r.winning_line
            require(
                win.scenario == r.route.scenario
                and win.moves[: first - 1] == list(path[: first - 1])
                and table[tuple(win.moves)][0] == "win",
                "Bad rescue",
            )


def study(seed):
    rng = Random(seed)
    games = []

    def walk(prefix):
        if len(prefix) == 2 or rng.random() < 0.12:
            return rng.choice(("win", "loss", "loss", "unknown") if seed % 2 else ("win", "loss"))
        choices = ("a", "b") if rng.random() < 0.9 else ("a", "c")
        return rng.choice(("blue", "white")), choices

    for j in range(rng.randint(1, 4)):
        games.append(explore(str(j), walk))
    game = rng.choice(games)
    path = rng.choice(list(paths(game)))
    return ChoiceStudy(
        scenarios=games,
        follow=Route(scenario=game.name, moves=list(path[: rng.randint(0, len(path))])),
    )


def run(n):
    stats = Counter()
    hashes = []
    for seed in range(n):
        item = study(seed)
        out = inspect(item)
        check(item, out)
        hashes.append(out.identity)
        stats.update(
            checked=1,
            exact=int(not out.unknown),
            incomplete=int(out.unknown > 0),
            conflict=int(out.conflict is not None),
            gap=int(out.visibility_cost.lower > 0),
            rescue=int(out.replay.lost_opportunity is not None),
        )
    return dict(**stats, cases=fingerprint(hashes))


if __name__ == "__main__":
    result = run(10000)
    immutable(ROOT / "choices/oracle.json", result)
    print(result)
