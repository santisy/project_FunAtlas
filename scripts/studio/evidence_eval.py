"""Known-item search over the whole evidence edition. Each target was read before writing its query."""

import argparse
import csv
import json
from hashlib import sha256
from pathlib import Path

from funatlas.config import Settings
from funatlas.studio.examples import Filter, find
from funatlas.studio.retrieval import fuse, rank
from funatlas.studio.service import open_library

from .release import RESULTS

PATH = Path("eval/v02/evidence.tsv")
GROUPS = {"p": "player", "c": "change", "l": "lead"}
MODES = ("lexical", "vector", "fusion", "service")


def score(values):
    def row(items):
        n = len(items)
        return dict(
            n=n,
            hit1=items.count(1),
            hit5=n - items.count(None),
            reciprocal_rank_at_5=round(sum(1 / i for i in items if i is not None) / n, 4),
        )

    return {
        g: {m: row([v["rank_at_5"][m] for v in values if g in ("all", v["group"])]) for m in MODES}
        for g in ("all", *GROUPS.values())
    }


def position(key, ranking):
    return ranking.index(key) + 1 if key in ranking[:5] else None


def measure(lib):
    digest = sha256(PATH.read_bytes()).hexdigest()
    if digest != PATH.with_suffix(".sha256").read_text().split()[0] or not lib.encoder:
        raise ValueError("Expected the fixed evidence question set and pinned encoder")
    values = []
    with PATH.open() as f:
        for row in csv.DictReader(f, delimiter="\t"):
            key, q = row["key"], row["query"]
            group = GROUPS[row["id"][0]]
            kind = (
                "lead"
                if key in lib.pack.proposals
                else "change"
                if key in lib.pack.changes
                else "player"
            )
            if key not in lib.pack.apps or kind != group:
                raise ValueError("Foreign reference")
            with lib.read() as conn:
                ranks = rank(conn, lib, q, study=False)
            examples = find(lib, Filter(query=q, limit=5))
            expanded = find(lib, Filter(query=q, limit=5, match="semantic"))
            if [e.key for e in expanded.results] != ranks.vector[:5]:
                raise ValueError("Unexpected scoping in the unscoped semantic search")
            methods = dict(
                lexical=ranks.lexical,
                vector=ranks.vector,
                fusion=fuse(ranks.lexical, ranks.vector),
                service=[e.key for e in examples.results],
            )
            values.append(
                dict(
                    id=row["id"],
                    key=key,
                    group=group,
                    rank_at_5={m: position(key, order) for m, order in methods.items()},
                    first={m: (order[0] if order else None) for m, order in methods.items()},
                )
            )
    if len({x["id"] for x in values}) != len(values) or len({x["key"] for x in values}) != len(
        values
    ):
        raise ValueError("Duplicate query or key")
    return dict(
        edition=lib.edition,
        query_sha256=digest,
        items=len(lib.pack.apps),
        scope="Authored known-item retrieval. Every fourth note and every eightieth lead starting at offset four. No scope hints. Other correct examples may exist. No claim of external validity.",
        summary=score(values),
        results=values,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--write", action="store_true")
    args = p.parse_args()
    with open_library(Settings()) as library:
        report = measure(library)
    path = RESULTS / "evidence.json"
    if args.write:
        path.write_text(json.dumps(report, indent=2) + "\n")
    elif json.loads(path.read_bytes()) != report:
        raise ValueError("Result drift")
    print(json.dumps(report["summary"]["all"]))
