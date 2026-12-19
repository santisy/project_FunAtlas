"""A development diagnostic over every previously reviewed rule/player and opposed pair."""

from __future__ import annotations

import argparse
from collections import defaultdict
from contextlib import closing
from pathlib import Path
from statistics import median
from time import perf_counter

from funatlas.config import Settings
from funatlas.embedding import Encoder
from scripts.companion.knowledge import load
from scripts.companion.search import Query, Scope, Search
from scripts.companion.semantic import Semantic

from .meter import HERE, save


def evaluate(knowledge, semantic):
    # One query per unique first note. Group all acceptable second documents for that query.
    sources = defaultdict(set)
    for e in knowledge.links:
        if e.kind in ("rule_and_player", "different_reactions"):
            sources[e.first].add(e.second)
    p = knowledge.pack
    by_document = defaultdict(set)
    for key in knowledge.index:
        by_document[p.notes[key].digest].add(key)
    records = []
    with closing(Search(knowledge)) as lexical, closing(Search(knowledge, semantic)) as hybrid:
        for i, (origin, targets) in enumerate(sorted(sources.items()), 1):
            blocked = by_document[p.notes[origin].digest]
            for same in (False, True):
                q = Query(
                    text=p.notes[origin].statement,
                    scope=Scope(app=p.apps[origin] if same else None, role="player"),
                )
                for name, engine in (
                    ("plain", lexical),
                    ("companion", lexical),
                    ("optional_e5", hybrid),
                ):
                    t = perf_counter()
                    result = engine.run(q, auto=False, plain=name == "plain", blocked=blocked)
                    took = 1000 * (perf_counter() - t)
                    if blocked.intersection(result.keys) or any(
                        origin in {e.first, e.second} for e in result.links
                    ):
                        raise ValueError("The withheld row entered the result.")
                    records.append(
                        dict(
                            query=origin,
                            app=p.apps[origin],
                            role=knowledge.index[origin].role,
                            targets=sorted(targets),
                            method=name,
                            scope="same title" if same else "any title",
                            eligible=result.eligible,
                            selected=list(result.keys),
                            match=bool(targets.intersection(result.keys)),
                            ms=round(took, 3),
                        )
                    )
            if i % 20 == 0:
                print("queries", i, "of", len(sources), flush=True)
    return records


def summarize(rows):
    groups = defaultdict(list)
    for r in rows:
        groups[r["scope"], r["method"]].append(r)
    return [
        dict(
            scope=scope,
            method=method,
            n=len(items),
            hit4=sum(r["match"] for r in items),
            median_ms=median(r["ms"] for r in items),
            trivial=sum(r["eligible"] <= 4 for r in items),
            nontrivial_hit4=sum(r["match"] and r["eligible"] > 4 for r in items),
        )
        for (scope, method), items in groups.items()
    ]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--vectors", required=True, type=Path)
    p.add_argument("--out", type=Path, default=HERE / "recall.json")
    args = p.parse_args()
    k = load()
    semantic = Semantic(k, Encoder(Settings().cache), args.vectors)
    rows = evaluate(k, semantic)
    result = summarize(rows)
    save(args.out, dict(edition=k.revision, summary=result, rows=rows))
    for r in result:
        print(r)


if __name__ == "__main__":
    main()
