"""A fixed reading budget on old questions. Never load source identities into the reranker."""

import argparse
from pathlib import Path
from time import perf_counter

import numpy as np

from funatlas.config import Settings
from funatlas.embedding import Encoder
from research.maker_workflows.architecture.common import GENRES, check, digest, read, save
from research.maker_workflows.interaction.projection import group
from research.maker_workflows.interaction.slates import independent
from research.maker_workflows.interaction.token_index import DOCS, LAB, encode, open_index
from research.maker_workflows.interaction.wide import expand

from .cover import options

ROOT = Path(".cache/work/set_coverage")
HERE = Path("research/maker_workflows/set_coverage")


def run(spec, folder, known=None):
    notes = read(DOCS)
    docs, corpus, rows, pieces, cuts = open_index()
    model = Encoder(Settings().cache)
    vocab = model.tokenizer.get_vocab_size()
    records = {}
    durations = {}
    for genre in GENRES:
        ids = [i for i, k in enumerate(docs) if notes[k]["genre"] == genre]
        scope = group(ids, corpus, docs, rows, pieces, cuts, vocab)
        try:
            local = np.concatenate([pieces[cuts[i] : cuts[i + 1]] for i in ids])
            index = {k: i for i, k in enumerate(scope.keys)}
            for key, case in spec.items():
                if case["genre"] != genre:
                    continue
                check(set(case) == {"genre", "query", "parts", "search"}, "Extra field")
                pool = known[key] if known else expand(model, scope, notes, case)
                check(len(pool) == 96 and pool == independent(pool, notes, 96), "Unexpected sample")
                at = np.array([index[k] for k in pool], dtype=np.intp)
                start = perf_counter()
                texts = list(dict.fromkeys([case["query"], *case["parts"], *case["search"]]))
                encoded = {t: encode(model, t, question=True) for t in texts}
                words = {k: scope.lexical(k) for k in texts}
                ranks = options(scope, local, at, words, encoded, case)
                durations[key] = perf_counter() - start
                check(
                    all(
                        len(p) == len(set(p)) == 24 and set(p) <= set(range(96))
                        for p in ranks.values()
                    ),
                    "Invalid reranking",
                )
                records[key] = dict(
                    prefix=pool[:24],
                    **{name: [pool[j] for j in order] for name, order in ranks.items()},
                )
        finally:
            scope.close()
        print(genre, len(records), flush=True)
    check(set(spec) == set(records), "Missing request")
    save(folder / "rank.json", records)
    if not (folder / "time.json").exists():
        save(folder / "time.json", durations)
    print("Reranked", len(records), digest(records))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("name", choices=("client", "full"))
    args = parser.parse_args()
    home = LAB / args.name
    data = read(home / "requests.json")
    known = read(home / "wide.json") if args.name == "client" else None
    run(data, ROOT / args.name, known)
