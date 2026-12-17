"""Compare every eligible statement. No target, evaluation, citation choice or feedback input."""

import argparse
from time import perf_counter

from funatlas.config import Settings
from funatlas.embedding import Encoder
from research.maker_workflows.architecture.common import (
    GENRES,
    check,
    digest,
    read,
    save,
)

from .projection import group
from .slates import panels
from .token_index import DOCS, LAB, encode, open_index


def ranking(scope, notes, case, model):
    check(set(case) == {"genre", "query", "parts", "search"}, "Unknown field")
    q = case["query"]
    parts = case["parts"]
    search = case["search"]
    check(all(t in q for t in parts), "Edited fragment")
    t0 = perf_counter()
    queries = {s: encode(model, s, question=True) for s in dict.fromkeys([q, *parts, *search])}
    t1 = perf_counter()
    values = {s: scope.evaluate(s, e) for s, e in queries.items()}
    t2 = perf_counter()
    out = panels(
        scope.keys, notes, values[q], [values[p] for p in parts], [values[s] for s in search]
    )
    t3 = perf_counter()
    return out, dict(encode=t1 - t0, match=t2 - t1, choose=t3 - t2, records=len(scope.keys))


def run(label):
    home = LAB / label
    requests = read(home / "requests.json")
    notes = read(DOCS)
    docs, corpus, rows, pieces, cuts = open_index()
    model = Encoder(Settings().cache)
    vocab = model.tokenizer.get_vocab_size()
    result = {}
    ms = {}
    for g in GENRES:
        ids = [i for i, k in enumerate(docs) if notes[k]["genre"] == g]
        scope = group(ids, corpus, docs, rows, pieces, cuts, vocab)
        try:
            for q, spec in requests.items():
                if spec["genre"] != g:
                    continue
                result[q], ms[q] = ranking(scope, notes, spec, model)
        finally:
            scope.close()
        print("Finished", g, "records", len(ids), "total cases", len(result), flush=True)
    check(set(result) == set(requests), "Missing queries")
    save(home / "results.json", result)
    timing = home / "durations.json"
    if not timing.exists():
        save(timing, ms)
    print("Rankings", len(result), digest(result))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("name", choices=["full", "client"])
    run(ap.parse_args().name)
