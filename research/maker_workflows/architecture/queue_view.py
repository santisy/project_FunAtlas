"""Local display of empty tickets. Never send prompts or contact any service."""

import sys

from .common import BASE, read
from .packet import root
from .requests import FAMILIES, HOME


def tickets(stage):
    if stage in FAMILIES:
        return list(read(HOME / stage / "author.json")["authors"].values())
    if stage == "quality":
        return [k for panel in read(BASE / "quality/audit.json").values() for k in panel]
    return list(read(HOME / (stage + ".json")))


def overview(stages, n=6):
    for stage in stages:
        group = tickets(stage)
        todo = []
        for i, k in enumerate(group, 1):
            target = root(k)
            if (target / "delivery.json").exists():
                continue
            count = len(read(target / "input/job.json")["items"])
            active = (target / "events.log").exists()
            todo.append((i, k, count, "started" if active else "new"))
        print(
            stage,
            len(group) - len(todo),
            "/",
            len(group),
            *[f"{i:03} {key} {size} {s}" for i, key, size, s in todo[:n]],
            sep="\n",
        )


if __name__ == "__main__":
    overview(sys.argv[1:])
