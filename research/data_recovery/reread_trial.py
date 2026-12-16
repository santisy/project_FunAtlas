"""Measure a stricter reading on existing development cases, without changing a single grade."""

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

from . import reread
from .audit_table import by_group, validated_votes
from .cards import Card
from .decision_pass import PRIVATE
from .reading import Item
from .receipts import session
from .restore import ROOT
from .run import read_lines, save


def cases():
    for name in ("cost-1", "cost-2", "independent"):
        masks, votes, _ = validated_votes(name)
        items = {x["id"]: x for x in read_lines(ROOT / "audit" / name / "packet.jsonl")}
        for m in masks:
            if m["group"] == "held":
                continue
            row = dict(items[m["id"]])
            ident = row.pop("id")
            item = Item(m["key"], row.pop("passage"))
            yield (
                "cost" if name.startswith("cost") else name,
                ident,
                item,
                Card.model_validate(row),
                votes[item.key],
            )


def trial(live, workers):
    source = list(cases())
    if len(source) != 397 or len({s[2].key for s in source}) != 397:
        raise ValueError("Incomplete calibration")
    with session(live) as cache, ThreadPoolExecutor(max_workers=workers) as pool:

        def read(args):
            group, ident, item, card, _ = args
            return dict(group=group, id=ident, **reread.read(cache, item, card))

        results = []
        for row in pool.map(read, source):
            results.append(row)
            if len(results) % 50 == 0:
                print(
                    len(results),
                    Counter(r["decision"] for r in results),
                    cache.summary(),
                    flush=True,
                )
        print(cache.summary())
    save(PRIVATE / "reread-trial.jsonl", results)
    for group in ("cost", "independent"):
        votes = {x[1]: x[-1] for x in source if x[0] == group}
        for desc, decisions in (
            ("all", None),
            ("content", ("ok", "mode", "topic")),
            ("full", ("ok",)),
        ):
            ids = [
                r["id"]
                for r in results
                if r["group"] == group and (not decisions or r["decision"] in decisions)
            ]
            if ids:
                print(
                    group,
                    desc,
                    len(ids),
                    {k: v["both_yes"] for k, v in by_group(ids, votes).items()},
                )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--live", action="store_true")
    cli.add_argument("--workers", type=int, choices=range(1, 41), default=12)
    a = cli.parse_args()
    trial(a.live, a.workers)
