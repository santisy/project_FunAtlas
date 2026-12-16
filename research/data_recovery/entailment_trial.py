"""Diagnostic only. Previous grades on two sets of 160 passes cannot approve a new record."""

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

from . import entailment
from .audit_table import by_group, validated_votes
from .cards import Card
from .decision_pass import PRIVATE
from .reading import Item
from .receipts import session
from .restore import ROOT
from .run import read_lines, save
from .transport import ReservedFlash


def cases(name):
    mapping, votes, _ = validated_votes(name)
    items = {r["id"]: r for r in read_lines(ROOT / "audit" / name / "packet.jsonl")}
    for m in mapping:
        if m["group"] != "passed":
            continue
        data = dict(items[m["id"]])
        ident = data.pop("id")
        item = Item(m["key"], data.pop("passage"))
        yield name, ident, item, Card.model_validate(data), votes[m["key"]]


def run(live, workers):
    sets = ("constraints", "independent")
    data = [row for name in sets for row in cases(name)]
    if len({s[2].key for s in data}) != len(data) or len(data) != 320:
        raise ValueError("Overlapping or incomplete diagnostic")
    trace = []
    with session(live) as cache, ThreadPoolExecutor(max_workers=workers) as pool:
        safe = ReservedFlash(cache)

        def one(args):
            name, ident, item, card, _ = args
            return dict(origin=name, id=ident, **entailment.check(safe, item, card))

        for result in pool.map(one, data):
            trace.append(result)
            if len(trace) % 40 == 0:
                print(len(trace), Counter(r["verdict"] for r in trace), cache.summary(), flush=True)
    save(PRIVATE / "scope-reader.jsonl", trace)
    for name in sets:
        votes = {d[1]: d[-1] for d in data if d[0] == name}
        for passing in (False, True):
            ids = [
                r["id"] for r in trace if r["origin"] == name and (r["verdict"] == "ok") == passing
            ]
            if ids:
                print(
                    name,
                    passing,
                    len(ids),
                    {k: v["both_yes"] for k, v in by_group(ids, votes).items()},
                )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--live", action="store_true")
    cli.add_argument("--workers", type=int, choices=range(1, 40), default=12)
    a = cli.parse_args()
    run(a.live, a.workers)
