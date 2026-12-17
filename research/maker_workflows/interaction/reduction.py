"""Blind computation experiment on 444 search requests. No grades or target keys in this file."""

from __future__ import annotations

import argparse
from time import perf_counter

import numpy as np

from funatlas.config import Settings
from funatlas.embedding import Encoder
from research.maker_workflows.architecture.common import (
    GENRES,
    check,
    digest,
    fingerprint,
    read,
    save,
)

from .acceleration import block, choose, fusion, late_scores, maxima, prep
from .projection import group
from .reading_trial import RUN, verify
from .room import HERE
from .sampling import projection, shortlist
from .token_index import DOCS, LAB, open_index

STUDY = LAB / "reduction"
REG = STUDY / "conditions.json"


def material():
    names = [
        HERE / s
        for s in (
            "acceleration.py",
            "sampling.py",
            "reduction.py",
            "reduction.md",
            "losses.py",
        )
    ]
    names.extend([RUN / "input.json", RUN / "multivector.json", LAB / "calibration/scores.json"])
    return dict(parent=verify(), files={str(p): fingerprint(p) for p in names})


def lock():
    check(read(REG) == material(), "Experiment changed")
    return fingerprint(REG)


def reduce_search(scope, notes, parameters, method, draws):
    queries, splits, weights, base, axes = parameters
    if method == "batch":
        scores = maxima(scope.tokens, scope.starts, queries, len(scope.keys))
        late = late_scores(scores, splits, weights)
        values = fusion([a + b for a, b in zip(base, late, strict=True)], axes)
        return choose(values, scope.keys, notes), len(scope.keys)
    cuts = np.append(scope.starts, len(scope.tokens))
    candidate = shortlist(parameters, 96)
    reference = draws[:128] if method == "sample" else candidate
    use = np.asarray(sorted(set(candidate + reference)), dtype=np.intp)
    rows, starts = block(scope.tokens, cuts, use)
    scores = maxima(rows, starts, queries, len(use))
    spec = (queries, splits, weights, [x[use] for x in base], axes)
    values = projection(spec, scores, np.searchsorted(use, reference))
    at = np.searchsorted(use, candidate)
    return choose([v[at] for v in values], [scope.keys[i] for i in candidate], notes), len(use)


def run(repeat: bool):
    print("Checked registration", lock(), flush=True)
    inputs = read(RUN / "input.json")
    check(
        len(inputs) == 444
        and all(set(row) == {"query", "genre", "parts", "search"} for row in inputs.values()),
        "Unexpected inputs",
    )
    notes = read(DOCS)
    docs, matrix, tokens, pieces, offsets = open_index()
    model = Encoder(Settings().cache)
    vocab = model.tokenizer.get_vocab_size()
    result = {}
    times = {}
    for g in GENRES:
        positions = [i for i, k in enumerate(docs) if notes[k]["genre"] == g]
        scope = group(positions, matrix, docs, tokens, pieces, offsets, vocab)
        try:
            draws = sorted(
                range(len(scope.keys)), key=lambda i: digest(["reference-01", scope.keys[i]])
            )
            for q, t in inputs.items():
                if t["genre"] != g:
                    continue
                params, time = prep(scope, model, t)
                result[q] = {}
                times[q] = {}
                order = sorted(
                    ("batch", "candidate", "sample"), key=lambda m: digest([q, m]), reverse=repeat
                )
                for method in order:
                    start = perf_counter()
                    slate, n = reduce_search(scope, notes, params, method, draws)
                    duration = perf_counter() - start + sum(time.values())
                    check(len(slate) <= 96 and len(set(slate)) == len(slate), "Invalid shortlist")
                    result[q][method] = slate
                    times[q][method] = dict(ms=round(duration * 1000, 3), processed=n)
        finally:
            scope.close()
        print("Processed", len(result), flush=True)
    check(set(result) == set(inputs), "Missing work")
    save(STUDY / "results.json", result)
    save(STUDY / ("reverse.json" if repeat else "initial.json"), times)
    print("Slates", digest(result), lock())


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("mode", choices=("seal", "run", "repeat", "check"))
    cmd = p.parse_args().mode
    if cmd == "seal":
        save(REG, material())
        print(lock())
    elif cmd == "check":
        print(lock())
    else:
        run(cmd == "repeat")
