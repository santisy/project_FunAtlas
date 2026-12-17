"""Resolve panel membership after the equal-budget answer trial, without giving ranks to readers."""

from funatlas.studio import player_panel, statement_index
from funatlas.studio.evidence_search import Finder

from .census import BASE
from .cohort import ROOT, immutable, read, require
from .paired_plan import BASE as ORIGINAL
from .paired_plan import seal
from .pilot import opened
from .release_data import visible


def rebuild():
    seal()
    panels = read(ORIGINAL / "source-public.json")
    matched = read(ORIGINAL / "verified.json")
    idx = read(ORIGINAL / "public/selected.json")
    with opened() as lib:
        finder = Finder(lib, statement_index.load(ROOT / "notes.f32", lib.pack))
        members = {code: {} for code in matched}
        for q, trial in panels.items():
            for code, r in trial.items():
                require(not r["failed"], "Original failure must remain empty")
                req = player_panel.Request.model_validate(r["request"])
                data = player_panel.view(finder, req)
                require(
                    data.identity == r["identity"] and visible(lib.pack, data.keys) == r["records"],
                    "Old context changed",
                )
                require(
                    [data.keys[i - 1] for i in idx[code][q]] == matched[code][q],
                    "Original selection changed",
                )
                members[code][q] = data.keys
    immutable(BASE / "members.json", members)
    print(
        "Authenticated",
        sum(len(keys) for arm in members.values() for keys in arm.values()),
        "displays",
    )


if __name__ == "__main__":
    rebuild()
