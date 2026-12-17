"""Rerank a fixed pool. Keep rank-only, role assignment and incremental coverage distinct."""

from __future__ import annotations

import numpy as np

from research.maker_workflows.interaction.projection import scale
from research.maker_workflows.interaction.slates import sets


def unit(values):
    v = np.asarray(values, dtype=np.float64)
    if v.ndim not in (1, 2) or not np.isfinite(v).all() or not v.size:
        raise ValueError("Invalid feature")
    lo = v.min(axis=0)
    size = v.max(axis=0) - lo
    return (v - lo) / np.where(size < 1e-7, 1.0, size)


def positive_match(scores):
    """Reward above-average token matches only, with equal caps per question token."""
    return unit(np.maximum(scale(scores), 0.0))


def select(roles, features, n=24):
    """Greedy sum of per-need relevance and diminishing gains in token coverage.

    Each need has its own coverage account and takes one turn per round.
    A report cannot be reused. A token found in one person's story cannot count
    towards another's. Scores guide search only.
    """
    if len(roles) not in (1, 2) or len(features) != len(roles) or n < 0:
        raise ValueError("Slots")
    m = len(roles[0])
    if any(len(v) != m for v in (*roles, *features)):
        raise ValueError("Size")
    relevances = [unit(v) for v in roles]
    available = np.ones(m, dtype=bool)
    seen = [np.zeros(f.shape[1]) for f in features]
    quota = []
    for f in features:
        # Scale once by the largest gain available on the empty set.
        if not np.isfinite(f).all() or (f < 0).any():
            raise ValueError("Expected nonnegative contributions")
        quota.append(max(1e-8, float(f.sum(axis=1).max())))
    chosen = []
    for t in range(min(m, n)):
        j = t % len(roles)
        utility = np.maximum(features[j] - seen[j], 0.0).sum(axis=1) / quota[j]
        priority = relevances[j] + utility
        best = int(np.argmax(np.where(available, priority, -np.inf)))
        chosen.append(best)
        available[best] = False
        seen[j] = np.maximum(seen[j], features[j][best])
    return chosen


def novelty(scores, pooled, budget=24):
    proximity = unit(pooled @ pooled.T)
    np.fill_diagonal(proximity, 0)
    ranks = [unit(x) for x in scores]
    redundancy = np.zeros_like(ranks[0])
    available = np.ones(len(redundancy), dtype=bool)
    chosen = []
    for t in range(min(len(available), budget)):
        worth = ranks[t % len(scores)] - redundancy
        best = int(np.argmax(np.where(available, worth, -np.inf)))
        chosen.append(best)
        available[best] = False
        redundancy = np.maximum(redundancy, proximity[best])
    return chosen


def tokens(scope, ids, at, encoded):
    """Match each query token to the strongest passage position, and vice versa."""
    starts = scope.starts
    end = np.append(starts[1:], len(ids))
    sections = [slice(starts[i], end[i]) for i in at]
    cuts = np.cumsum([0] + [s.stop - s.start for s in sections[:-1]])
    terms = np.concatenate([ids[s] for s in sections])
    vectors = np.concatenate([scope.tokens[s] for s in sections])
    weights = scope.idf[terms]
    scores = vectors @ encoded.tokens.T
    forward = np.maximum.reduceat(scores, cuts, axis=0)
    reverse = np.add.reduceat(scores.max(axis=1) * weights, cuts) / np.add.reduceat(weights, cuts)
    exact = np.maximum.reduceat(terms[:, None] == encoded.ids, cuts, axis=0)
    qweights = scope.idf[encoded.ids]
    qweights = qweights / sum(qweights)
    return dict(
        direct=scale(positive_match(forward) @ qweights),
        reverse=scale(reverse),
        exact=exact * qweights,
        soft=positive_match(forward) * qweights,
        cosine=scale(scope.vectors[at] @ encoded.pooled),
    )


def options(scope, ids, at, words, encoded, case):
    q = case["query"]
    parts, search = case["parts"], case["search"]
    signals = {k: tokens(scope, ids, at, v) for k, v in encoded.items()}
    scores = {k: scale(scope.evaluate(k, v)["combined"]) for k, v in encoded.items()}
    needed = []
    for j, term in enumerate(parts):
        other = search[min(j, len(search) - 1)]
        needed.append((term, other))
    lanes = {}
    lanes["reference"] = [(scores[a][at] + scores[b][at]) / 2 + scores[q][at] for a, b in needed]
    lanes["split"] = [(scores[a][at] + scores[b][at]) / 2 for a, b in needed]
    forward = [(signals[a]["direct"] + signals[b]["direct"]) / 2 for a, b in needed]
    return_scores = [(signals[a]["reverse"] + signals[b]["reverse"]) / 2 for a, b in needed]
    lanes["token_only"] = forward
    lanes["reverse_only"] = return_scores
    lanes["mutual"] = [u + v for u, v in zip(forward, return_scores, strict=True)]
    lanes["split_mutual"] = [
        scale(u) + v for u, v in zip(lanes["split"], lanes["mutual"], strict=True)
    ]
    lanes["mixed_mutual"] = [
        scale(u) + v for u, v in zip(lanes["reference"], lanes["mutual"], strict=True)
    ]
    lanes["reverse_mix"] = [
        scale(u) + v for u, v in zip(lanes["reference"], return_scores, strict=True)
    ]
    lanes["split_lexical"] = [(scale(words[a][at]) + scale(words[b][at])) / 2 for a, b in needed]
    lanes["split_cosine"] = [(signals[a]["cosine"] + signals[b]["cosine"]) / 2 for a, b in needed]
    out = {k: sets(s, 24)[:24] for k, s in lanes.items()}
    for name in ("reference", "mixed_mutual"):
        roles = lanes[name]
        out[f"{name}.diverse"] = novelty(roles, scope.vectors[at])
        for mode in ("exact", "soft"):
            features = [
                np.concatenate([signals[key][mode] for key in (a, b)], axis=1) for a, b in needed
            ]
            out[f"{name}.{mode}"] = select(roles, features)
    return out
