"""Compile playable decisions into per-move tables. The last eight cases stay off the wire."""

from __future__ import annotations

from .games import CODES, VISIBLE, Board, observe


def tape(game: Board, version: int, code: str, case: int):
    """A producer can give this lossless table to any solver, including an unaided model."""
    seen, menu = observe(game, version, code, case, ())
    if not game.signals:
        return [list(observe(game, version, code, case, (move,))) for move in menu]
    trace = [int(seen[-1])]
    for move in menu:
        second, options = observe(game, version, code, case, (move,))
        mask = sum(
            1 << i
            for i, last in enumerate(options)
            if observe(game, version, code, case, (move, last))
        )
        trace.extend([int(second[-1]), mask])
    return trace


def traces(game: Board, version: int, cases=range(VISIBLE)):
    return {code: [tape(game, version, code, i) for i in cases] for code in CODES}


def card(game, version, case_id):
    data = game.system
    return dict(
        id=case_id,
        title=data.name,
        scene=data.pitch,
        issue=data.concern,
        rules_update=data.shifts[game.change] if version else None,
        mode="cues" if game.signals else "points",
        setup_or_axes=list(data.extra),
        moves=list(data.actions),
        switches=list(data.knobs),
        builds={code: list(settings) for code, settings in game.presets.items()},
        replays=traces(game, version),
    )


def choice_study(game, version, code):
    from funatlas.studio.choice_tree import explore

    def run(case, path):
        state = observe(game, version, code, case, path)
        if isinstance(state, bool):
            return "win" if state else "loss"
        return state

    cases = [explore(f"case{i}", lambda path, i=i: run(i, path)) for i in range(VISIBLE)]
    return dict(scenarios=[s.model_dump(mode="json", exclude_defaults=True) for s in cases])


def point_study(game, version, code):
    return dict(
        axes=list(game.system.extra),
        horizon="End of one round under the named preset",
        samples=[
            dict(
                name=f"case{i}",
                seen="choose",
                options=dict(zip(game.system.actions, tape(game, version, code, i), strict=True)),
            )
            for i in range(VISIBLE)
        ],
    )
