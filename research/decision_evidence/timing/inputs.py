"""Translate public controls into a maker-submitted tree with stable slot names."""

from __future__ import annotations

from .capture import VARIANTS, board, read_tape
from .study import table


def amount(value, unit):
    return dict(value=value, unit=unit)


def setup(name):
    noodle = name in VARIANTS
    return dict(
        project="noodle-club" if noodle else "sky-post",
        build=name,
        question="When could a different action still prevent this loss?",
        rules=[
            dict(name="goal", text="Fill both orders." if noodle else "Deliver at 22 km or more.")
        ],
    )


def keys(path):
    return [f"card{x}" for x in path]


def buttons(path):
    return tuple(k.removeprefix("card") for k in path)


PARTS = [
    dict(name=name, test=dict(field=name, op="eq", value=amount(0, "items")))
    for name in ("miso", "nori")
]


def submit(name, revision):
    turns, ref = table(name)
    nodes = read_tape(name)["nodes"] if name in VARIANTS else None
    unit = "items" if nodes else "km"
    positions = []
    for p, r in turns.items():
        fields = dict(progress=amount(r.score, unit))
        if nodes:
            outstanding = board(name, nodes["".join(p)]["board"]).needed
            fields.update(
                miso=amount(len(outstanding[0]), "items"), nori=amount(len(outstanding[1]), "items")
            )
        if r.won is not None:
            fields["won"] = r.won
        positions.append(dict(path=keys(p), actions=keys(r.actions), state=fields))
    return dict(
        revision=revision,
        origin="replay_reference",
        artifact=ref["source"],
        goal=dict(field="won", op="eq", value=True),
        signal=dict(field="progress", unit=unit, prefer="larger"),
        positions=positions,
    )
