"""Estimate normalization moments on the scope rather than on the highest scoring items.

A deterministic uniform reference is independent of the question and method. This development
comparison uses the original frozen corpus and the same 96 retired questions.
"""

from __future__ import annotations

from time import perf_counter

import numpy as np

from funatlas.config import Settings
from funatlas.embedding import Encoder
from research.maker_workflows.architecture.common import GENRES, check, digest, read, save

from .acceleration import block, choose, fusion, maxima, prep
from .projection import group
from .token_index import DOCS, LAB, open_index

OUT = LAB / "calibration"


def normalized(values, reference):
    ref = values[reference]
    std = ref.std(axis=0, dtype=np.float64)
    return (values - ref.mean(axis=0, dtype=np.float64)) / np.where(std < 1e-7, 1, std)


def projection(parameters, scores, sample):
    _, splits, weights, base, axes = parameters
    standard = normalized(scores, sample)
    fusion = []
    for i, (s, e, w) in enumerate(zip(splits[:-1], splits[1:], weights, strict=True)):
        token = np.average(standard[:, s:e], weights=w, axis=1)
        fusion.append(normalized(base[i] + normalized(token, sample), sample))
    return [fusion[a] + (fusion[b] + fusion[c]) / 2 for a, b, c in axes]


def shortlist(parameters, depth):
    _, _, _, base, axes = parameters
    scores = fusion(base, axes)
    # Keep the strongest in each role. One rare term should not be crowded out by two broad lists.
    ids = set()
    for v in scores:
        ids.update(np.argsort(-v, kind="stable")[:depth].tolist())
    return sorted(ids)


def run():
    plan = read(LAB / "client/requests.json")
    notes = read(DOCS)
    docs, matrix, tokens, pieces, offsets = open_index()
    model = Encoder(Settings().cache)
    vocab = model.tokenizer.get_vocab_size()
    results = {}
    durations = {}
    for g in GENRES:
        positions = [i for i, k in enumerate(docs) if notes[k]["genre"] == g]
        scope = group(positions, matrix, docs, tokens, pieces, offsets, vocab)
        try:
            cuts = np.append(scope.starts, len(scope.tokens))
            draws = sorted(
                range(len(scope.keys)), key=lambda i: digest(["reference-01", scope.keys[i]])
            )
            for q, t in plan.items():
                if t["genre"] != g:
                    continue
                params, time = prep(scope, model, t)
                results[q] = {}
                durations[q] = {}
                for depth in (96, 192, 384):
                    for m in (0, 64, 128, 256):
                        start = perf_counter()
                        chosen = shortlist(params, depth)
                        reference = draws[:m] if m else chosen
                        ids = np.asarray(sorted(set(chosen + reference)), dtype=np.intp)
                        rows, starts = block(scope.tokens, cuts, ids)
                        count = len(rows)
                        sim = maxima(rows, starts, params[0], len(starts))
                        values = (
                            params[0],
                            params[1],
                            params[2],
                            [col[ids] for col in params[3]],
                            params[4],
                        )
                        scores = projection(values, sim, np.searchsorted(ids, reference))
                        at = np.searchsorted(ids, chosen)
                        refs = choose(
                            [row[at] for row in scores],
                            [scope.keys[i] for i in chosen],
                            notes,
                            limit=24,
                        )
                        label = f"{depth}.{m}"
                        results[q][label] = refs
                        durations[q][label] = dict(
                            n=len(ids),
                            candidates=len(chosen),
                            tokens=count,
                            ms=round((perf_counter() - start + sum(time.values())) * 1000, 3),
                        )
        finally:
            scope.close()
        print(g, len(results), flush=True)
    check(set(results) == set(plan), "Unexpected cohort")
    save(OUT / "results.json", results)
    if not (OUT / "times.json").exists():
        save(OUT / "times.json", durations)
    print("Digest", digest(results), flush=True)


def evaluate():
    from statistics import mean, median

    from research.maker_workflows.architecture.development import items
    from research.maker_workflows.architecture.outcomes import holm, pair

    wide = read(LAB / "client/wide.json")
    truth = {"dev1" + k: set(v["keys"]) for k, v in items()["pairs"].items()}
    outcomes = read(OUT / "results.json")
    times = read(OUT / "times.json")
    check(set(outcomes) == set(truth), "Different cases")
    labels = sorted(next(iter(outcomes.values())), key=lambda k: list(map(int, k.split("."))))
    results = {}
    detail = {}
    for option in labels:
        data = {}
        for k, gold in truth.items():
            docs = outcomes[k][option]
            shown = wide[k][:24]
            data[k] = dict(
                found=gold <= set(docs),
                first=gold <= set(docs[:8]),
                exact=docs == shown,
                overlap=len(set(docs) & set(shown)) / 24,
                change=int(gold <= set(docs)) - int(gold <= set(shown)),
            )
        duration = [t[option]["ms"] for t in times.values()]
        results[option] = dict(
            first=sum(d["first"] for d in data.values()),
            found=sum(d["found"] for d in data.values()),
            overlap=round(mean(d["overlap"] for d in data.values()), 4),
            documents=round(mean(t[option]["n"] for t in times.values()), 1),
            ms=round(median(duration), 1),
            p95=round(float(np.percentile(duration, 95)), 2),
            paired=pair({k: d["change"] for k, d in data.items()}, {}),
        )
        detail[option] = data
    adjusted = holm({key: r["paired"]["p"] for key, r in results.items()})
    for key, r in results.items():
        r["paired"]["adjusted"] = adjusted[key]
        print(
            key,
            {i: v for i, v in r.items() if i != "paired"},
            r["paired"]["wins"],
            r["paired"]["losses"],
        )
    save(OUT / "scores.json", dict(results=results, rows=detail))


if __name__ == "__main__":
    run()
    evaluate()
