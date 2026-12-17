"""Keep the high positions of the direct list. Spend a fixed suffix on another search."""

from __future__ import annotations

import argparse
from statistics import mean

from research.maker_workflows.architecture.common import check, digest, read, save
from research.maker_workflows.architecture.development import items
from research.maker_workflows.architecture.outcomes import holm, pair
from research.maker_workflows.interaction.slates import independent

from .retrieve import AREA, DOCS

OPTIONS = ("page", "record_lift", "two_level", "two_level_lift")


def combine(slates, notes, size, method, share):
    direct = slates["base"][:size]
    head = direct[: size * share // 4]
    keys = independent(head + slates[method] + slates["base"], notes, limit=size)
    check(len(keys) == len(direct) == size and keys[: len(head)] == head, "Lost prefix")
    return keys


def inspect(slates, notes, truth):
    choices = {}
    raw = {}
    for n in (24, 96):
        for method in OPTIONS:
            for share in (2, 3):
                rows = {}
                name = f"{method}:{share}:{n}"
                for q, gold in truth.items():
                    base = slates[q]["base"][:n]
                    keys = combine(slates[q], notes, n, method, share)
                    rows[q] = dict(
                        delta=int(gold <= set(keys)) - int(gold <= set(base)),
                        found=gold <= set(keys),
                        overlap=len(set(keys) & set(base)) / n,
                    )
                raw[name] = rows
                choices[name] = dict(
                    **pair({q: t["delta"] for q, t in rows.items()}, {}, details=True),
                    both=sum(int(t["found"]) for t in rows.values()),
                    overlap=round(mean(t["overlap"] for t in rows.values()), 4),
                )
    adjusted = holm({k: v["p"] for k, v in choices.items()})
    for k, v in choices.items():
        v["adjusted"] = adjusted[k]
    return dict(choices=choices, rows=raw)


def run(label):
    slates = read(AREA / label / "slates.json")
    truth = {"dev1" + k: set(v["keys"]) for k, v in items()["pairs"].items()}
    result = inspect(slates, read(DOCS), truth)
    save(AREA / label / "protected.json", result)
    for k, v in result["choices"].items():
        print(k, v["both"], v["wins"], v["losses"], v["adjusted"])
    print(digest(result))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("label", choices=["client", "full"])
    run(p.parse_args().label)
