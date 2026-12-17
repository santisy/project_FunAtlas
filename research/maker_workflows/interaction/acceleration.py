"""Measure where an exact deployment loses time or an approximate deployment loses evidence."""

from __future__ import annotations

from statistics import mean, median
from time import perf_counter

import numpy as np

from funatlas.config import Settings
from funatlas.embedding import Encoder
from research.maker_workflows.architecture.common import GENRES, check, digest, read, save
from research.maker_workflows.architecture.development import items

from .projection import group, scale
from .slates import independent, sets
from .token_index import DOCS, LAB, encode, open_index

OUT = LAB / "efficiency"


def block(rows, cuts, subset):
    sizes = np.diff(cuts)[subset]
    starts = np.cumsum([0, *sizes[:-1]], dtype=np.intp)
    indices = np.repeat(cuts[subset].astype(np.intp) - starts, sizes) + np.arange(
        sum(map(int, sizes))
    )
    return rows[indices], starts


def maxima(rows, starts, qmatrix, units):
    """Compute one global score matrix or use blocks to constrain peak scratch space."""
    total = np.empty((len(starts), len(qmatrix)), np.float32)
    for i in range(0, len(starts), units):
        end = min(len(starts), i + units)
        a = starts[i]
        stop = starts[end] if end < len(starts) else len(rows)
        result = rows[a:stop] @ qmatrix.T
        total[i:end] = np.maximum.reduceat(result, starts[i:end] - a, axis=0)
    return total


def late_scores(maxscores, cuts, weights):
    """Normalize each token over the considered statements, then weight by document frequency."""
    vals = scale(maxscores)
    return [
        scale(np.average(vals[:, a:b], weights=w, axis=1))
        for a, b, w in zip(cuts[:-1], cuts[1:], weights, strict=True)
    ]


def roles(terms, query):
    a = terms.index(query["query"])
    b = query["parts"]
    c = query["search"]
    return [(a, terms.index(x), terms.index(c[min(j, len(c) - 1)])) for j, x in enumerate(b)]


def fusion(lanes, axes):
    sums = [scale(t) for t in lanes]
    return [sums[a] + (sums[b] + sums[c]) / 2 for a, b, c in axes]


def choose(values, keys, notes, limit=96):
    pos = sets(values, limit * 2)
    return independent([keys[j] for j in pos], notes, limit=limit)


def prep(scope, model, case):
    t0 = perf_counter()
    terms = list(dict.fromkeys([case["query"], *case["parts"], *case["search"]]))
    vectors = [encode(model, t, question=True) for t in terms]
    query = np.concatenate([e.tokens for e in vectors])
    splits = np.cumsum([0] + [len(e.tokens) for e in vectors])
    weights = [scope.idf[e.ids] for e in vectors]
    t1 = perf_counter()
    base = [
        scale(scope.lexical(t)) + scale(scope.vectors @ v.pooled)
        for t, v in zip(terms, vectors, strict=True)
    ]
    t2 = perf_counter()
    return (query, splits, weights, base, roles(terms, case)), dict(encode=t1 - t0, base=t2 - t1)


def variants(scope, notes, inputs, rows):
    q, splits, weights, base, axes = inputs
    ids = scope.keys
    starts = scope.starts
    cuts = np.append(starts, len(scope.tokens))
    times = {}
    slates = {}
    n = len(scope.keys)

    def output(method, now, values, sliceids=ids):
        slates[method] = choose(fusion(values, axes), sliceids, notes)
        times[method] = perf_counter() - now

    def mix(m, features):
        return [x + y for x, y in zip(features, late_scores(m, splits, weights), strict=True)]

    t = perf_counter()
    output("no_late", t, base)
    for method in ("batch", "chunk", "half", "quantize"):
        t = perf_counter()
        data = rows[method]
        if method == "quantize":
            data = data.astype(np.float32) * rows["amplitudes"]
        if method == "half":
            data = data.astype(np.float32)
        units = n if method != "chunk" else 256
        m = maxima(data, starts, q, units)
        output(method, t, mix(m, base))
    for window in [128, 256, 512, 1024]:
        t = perf_counter()
        top = np.asarray(sets(fusion(base, axes), min(n, window))[:window], dtype=np.intp)
        batch, ticks = block(scope.tokens, cuts, top)
        m = maxima(batch, ticks, q, len(top))
        features = [x[top] for x in base]
        output(str(window), t, mix(m, features), [ids[i] for i in top])
    return slates, times


def compressed(scope):
    rows = scope.tokens
    amplitudes = np.max(np.abs(rows), axis=1, keepdims=True) / 127.0
    check(np.all(amplitudes > 0), "Bad vector")
    return {
        "batch": rows,
        "chunk": rows,
        "half": rows.astype(np.float16),
        "quantize": np.rint(rows / amplitudes).astype(np.int8),
        "amplitudes": amplitudes,
    }


def run():
    cases = read(LAB / "client/requests.json")
    notes = read(DOCS)
    docs, matrix, tokens, pieces, offsets = open_index()
    model = Encoder(Settings().cache)
    vocab = model.tokenizer.get_vocab_size()
    result = {}
    elapsed = {}
    for g in GENRES:
        positions = [i for i, k in enumerate(docs) if notes[k]["genre"] == g]
        scope = group(positions, matrix, docs, tokens, pieces, offsets, vocab)
        try:
            rows = compressed(scope)
            for k, t in cases.items():
                if t["genre"] != g:
                    continue
                parameters, times = prep(scope, model, t)
                slates, extra = variants(scope, notes, parameters, rows)
                result[k] = slates
                elapsed[k] = times | extra
        finally:
            scope.close()
        print(g, len(result), flush=True)
    check(len(result) == len(cases) == 96, "Size mismatch")
    save(OUT / "results.json", result)
    if not (OUT / "time.json").exists():
        save(OUT / "time.json", elapsed)
    print("Slates", digest(result), flush=True)


def describe():
    original = read(LAB / "client/wide.json")
    observed = read(OUT / "results.json")
    truth = {"dev1" + q: set(p["keys"]) for q, p in items()["pairs"].items()}
    timings = read(OUT / "time.json")
    methods = list(next(iter(observed.values())))
    data = {}
    for name in methods:
        info = {}
        for m in (8, 24, 96):
            equal = sum(x[name][:m] == original[q][:m] for q, x in observed.items())
            overlap = [
                len(set(x[name][:m]) & set(original[q][:m])) / m for q, x in observed.items()
            ]
            fixed = sum(truth[q] <= set(x[name][:m]) for q, x in observed.items())
            info[m] = dict(exact=equal, overlap=round(mean(overlap), 5), both=fixed)
        latency = [round((x["encode"] + x["base"] + x[name]) * 1e3, 3) for x in timings.values()]
        stats = dict(
            median=round(median(latency), 2), p95=round(float(np.percentile(latency, 95)), 2)
        )
        data[name] = dict(result=info, elapsed=stats)
        print(name, info[8], info[24], info[96], stats)
    save(OUT / "scores.json", data)


if __name__ == "__main__":
    run()
    describe()
