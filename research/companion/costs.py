"""Reconstruct the model usage estimate entirely from public artifacts."""

from __future__ import annotations

import json
from collections import Counter

from funatlas.studio.billing import SCALE, peak_units

from .conditional import unpack
from .meter import HERE, read


def charges():
    groups = {}

    def panel(name, usages):
        t = Counter()
        for usage in usages:
            p = usage["prompt_tokens"]
            c = usage["prompt_cache_hit_tokens"]
            g = usage["completion_tokens"]
            t.update(completed=1, prompt=p, cached=c, generated=g, peak_units=peak_units(p, c, g))
        groups[name] = dict(t)

    panel("brief_authors", (r["usage"] for r in read(HERE / "authors.json").values()))
    missing = 0
    for file in ("study", "players", "examples", "recheck", "comparison"):
        rows = unpack(HERE / (file + ".json.gz"))["receipts"]
        missing += sum(r["reply"] is None for r in rows)
        panel(file, (r["reply"]["usage"] for r in rows if r["reply"]))
    worked = read(HERE / "example.json")
    hosted = read(HERE / "hosted.json")
    panel(
        "examples_and_stdio",
        (
            r["writer"]["usage"]["tokens"]
            for r in [worked["first"], worked["followup"], hosted["reply"]]
        ),
    )
    interrupts = read(HERE / "interrupted.json")
    if len(interrupts) != missing:
        raise ValueError("Unaccounted request.")
    holds = [r["reserved_units"] for r in interrupts if r["reserved_units"]]
    totals = Counter()
    for t in groups.values():
        totals.update(t)
    peak = totals["peak_units"] + sum(holds)
    return dict(
        model="deepseek-flash",
        units_per_cny=SCALE,
        groups=groups,
        completed=dict(totals),
        unresolved_slots=missing,
        open_reservations=holds,
        including_reservations_cny=peak / SCALE,
        scope="Receipt estimate at the repository's peak rates. Excludes Codex usage, third-party services and historical collection.",
    )


if __name__ == "__main__":
    print(json.dumps(charges(), indent=2))
