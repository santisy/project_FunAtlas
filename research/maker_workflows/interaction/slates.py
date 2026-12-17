"""Whole question, independent clauses, and two competing ways to preserve both."""

from __future__ import annotations

import numpy as np

from funatlas.studio.names import normalize
from funatlas.studio.statement_search import weave

from .projection import scale


def independent(keys, notes, limit=24):
    seen = set()
    results = []
    for k in keys:
        n = notes[k]
        attr = {
            ("document", n["document"]),
            ("span", n["span"]),
            ("text", normalize(n["statement"])),
        }
        if attr & seen:
            continue
        seen |= attr
        results.append(k)
        if len(results) >= limit:
            break
    return results


def order(values):
    return np.argsort(-np.asarray(values), kind="stable").tolist()


def matches(primary, follow):
    """Assign each slot to its strongest remaining report. Each need gets the same number of turns."""
    return weave(order(primary), order(follow))


def sets(scores, m=24):
    """Maximize the sum of a pair's within-role strengths, with distinct candidates.

    On conflict for the best record only one choice is necessary. Compare assigning it
    to the first role against assigning it to the second. Retry after excluding the pair.
    This exact rule applies to separable two-slot utility. It does not measure truth.
    """
    if len(scores) == 1:
        return order(scores[0])
    a, b = scores
    x = order(a)
    y = order(b)
    claimed = set()
    slate = []
    i = j = 0
    while len(slate) < min(len(x), m):
        while x[i] in claimed:
            i += 1
        while y[j] in claimed:
            j += 1
        r, s = x[i], y[j]
        if len(x) - len(slate) == 1:
            slate.append(r)
            break
        if r == s:
            u, v = i + 1, j + 1
            while x[u] in claimed:
                u += 1
            while y[v] in claimed:
                v += 1
            if a[r] + b[y[v]] >= a[x[u]] + b[s]:
                s = y[v]
            else:
                r = x[u]
        slate.extend([r, s])
        claimed.update((r, s))
    return slate[:m]


def panels(keys, notes, whole, parts, rewrites):
    if len(parts) not in (1, 2) or len(rewrites) not in (1, 2):
        raise ValueError("One or two needs")
    offered = {}

    def emit(method, positions):
        offered[method] = independent([keys[i] for i in positions[:80]], notes)

    for lane in whole:
        base = order(whole[lane])
        emit("whole." + lane, base)
        individual = [scale(p[lane]) for p in parts]
        lifted = [
            np.mean([s, scale(rewrites[min(j, len(rewrites) - 1)][lane])], axis=0)
            for j, s in enumerate(individual)
        ]
        emit("clause." + lane, weave(*[order(s) for s in individual]))
        emit("alternate." + lane, weave(*[order(s) for s in lifted]))
        if lane in ("pooled", "late", "hybrid", "combined"):
            # Keep the same whole-query top 80 for this variant. Rerank only within it.
            high = np.asarray(base[:80])
            pos = sets([v[high] for v in lifted], 80)
            emit("rerank." + lane, high[pos])
            emit("assign." + lane, sets(lifted, 80))
            emit("whole_plus." + lane, sets([s + scale(whole[lane]) for s in lifted], 80))
    return offered
