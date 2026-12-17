"""Executable probes, without sharing any maker workspace, artifacts or judgments."""

from dataclasses import replace
from itertools import product
from random import Random

from funatlas.studio.design_probes import Plan, Probe, Scenario
from research.maker_workflows.architecture.common import digest
from research.maker_workflows.maker_lab import criteria, games


def setup(seed, genre, block):
    base = games.board(seed, genre, block)
    alt = games.board(digest([seed, "other"]), genre, block)
    worlds = {}
    for tape, change in product((0, 1), range(3)):
        candidate = replace(
            base, deals=(alt.deals if tape else base.deals), change=max(0, change - 1)
        )
        version = int(change != 0)
        _, best = criteria.compare(candidate, version)
        name = f"stream-{tape}-rule-{change}"
        summary = base.system.shifts[change - 1] if change else "Original rules."
        case = Scenario(
            assumption=f"Fixed replay stream {tape}. {summary}",
            acceptable=[k.lower() for k in best],
        )
        worlds[name] = (candidate, version, case)
    return worlds


def trace(game, version, i, actions):
    answer = games.observe(game, version, "A", i, actions)
    if game.signals:
        return "win" if answer else "loss"
    return "score-" + "-".join(map(str, answer))


def probes(worlds, *, lossy):
    game = next(iter(worlds.values()))[0]
    rng = Random(int(digest([game.key, "replays"]), 16))
    paths = [(k,) for k in game.system.actions]
    if game.signals:
        paths = list(product(game.system.extra, game.system.actions))
    pool = list(product(range(games.VISIBLE), paths))
    samples = rng.sample(pool, 7)
    for j, (i, path) in enumerate(samples):
        action = " then ".join(path)
        yield (
            "run-" + str(j),
            Probe(
                instruction=f"Replay {action} to the end from deal {i + 1} on preset A. Report the terminal result.",
                cost=1,
                possible={
                    k: [trace(g, v, i, path), *(["missing"] if lossy and j < 3 else [])]
                    for k, (g, v, _) in worlds.items()
                },
            ),
        )
    case = rng.randrange(games.VISIBLE)
    # A trace ID identifies a complete vector of outcomes. Renaming changes no partition.
    outcomes = {
        k: tuple(trace(g, v, case, path) for path in paths) for k, (g, v, _) in worlds.items()
    }
    distinct = sorted(set(outcomes.values()))
    yield (
        "all",
        Probe(
            instruction=f"Replay all preset A routes for deal {case + 1}. Report the whole terminal result vector.",
            cost=len(paths),
            possible={k: [f"vector-{distinct.index(row)}"] for k, row in outcomes.items()},
        ),
    )


def plan(worlds, *, lossy):
    game = next(iter(worlds.values()))[0]
    return Plan(
        goal="Choose a best preset on the ten-deal test under the observed rules and fixed replay stream.",
        build="test-" + game.key[:16],
        edits={
            k.lower(): f"Use {game.system.knobs[0]} {x} and {game.system.knobs[1]} {y}."
            for k, (x, y) in game.presets.items()
        },
        scenarios={k: value[2] for k, value in worlds.items()},
        probes=dict(probes(worlds, lossy=lossy)),
        budget=20,
    )
