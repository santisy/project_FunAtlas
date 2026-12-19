"""Fix an evidence menu without looking at tasks, then rank original summaries only."""

from __future__ import annotations

import math
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

from funatlas.config import Settings
from funatlas.embedding import Encoder
from funatlas.studio import case_index
from funatlas.studio.case_rank import lexical
from funatlas.studio.statement_search import expression
from research.data_recovery.news_inventory import safe
from research.design_knowledge.audit import library

from .author import TASKS
from .common import HERE, WORK, check, digest, fingerprint, read, save, seal, sort_key
from .extraction import RESULTS
from .frame import STUDY

INDEX = Path(".cache/work/paired_search/updates.f32")
MENU = WORK / "pairs.json"
RANKS = WORK / "retrieval.json"


def terms(text):
    return frozenset(t.strip('"') for t in expression([text]).split(" OR ") if t)


def contrast(note, addition, candidate):
    """A same-game negative control. Gate on length and content words, never on the task."""
    a, b = terms(note + " " + addition), terms(candidate)
    if not b or not safe(candidate) or not a:
        return None
    target = len(addition.split())
    gap = abs(target - len(candidate.split()))
    overlap = len(a & b) / len(a | b)
    if gap > max(4, math.floor(target / 3)) or overlap > 0.15:
        return None
    return gap, round(overlap, 6)


def match(pack, results, keys):
    by_app = defaultdict(list)
    for k in pack.changes:
        by_app[pack.apps[k]].append(k)
    pairs, unavailable = {}, {}
    for key in keys:
        item = results[key]["window"]
        if item["status"] != "supported":
            continue
        app = pack.apps[key]
        primary = pack.notes[key]
        other = [k for k in by_app[app] if k != key]
        options = []
        for k in other:
            row = pack.notes[k]
            if primary.digest == row.digest and max(primary.span.start, row.span.start) < min(
                primary.span.end, row.span.end
            ):
                continue
            stats = contrast(primary.statement, item["detail"], row.statement)
            if stats is not None:
                gap, jac = stats
                topics = len(set(primary.topics) & set(row.topics))
                options.append((gap, jac, topics, k))
        if not options:
            unavailable[key] = "no match" if other else "only change"
            continue
        gap, jac, shared, control = min(options)
        pairs[key] = dict(
            app=app,
            genre=pack.genres[app],
            original=primary.statement,
            added=item["detail"],
            kind=item["kind"],
            control=pack.notes[control].statement,
            control_id=control,
            word_gap=gap,
            overlap=jac,
            shared_topics=shared,
        )
    return dict(pairs=pairs, unavailable=unavailable)


def ranking(keys, dense, sparse):
    """Full dense order plus ranks for actual lexical matches. Stable ties by identifier."""
    check(len(keys) == len(dense) == len(sparse), "Index and scores disagree")
    check(np.isfinite(dense).all() and np.isfinite(sparse).all(), "Non-finite ranking")
    order = sorted(range(len(keys)), key=lambda i: (-float(dense[i]), keys[i]))
    bm25 = sorted(
        (i for i in range(len(keys)) if sparse[i] > 0), key=lambda i: (-float(sparse[i]), keys[i])
    )
    score = {i: 1 / (60 + r) for r, i in enumerate(order, 1)}
    for r, i in enumerate(bm25, 1):
        score[i] += 1 / (60 + r)

    def by_id(ids):
        return [keys[i] for i in ids]

    return {
        "dense": by_id(order),
        "bm25": by_id(bm25),
        "hybrid": by_id(sorted(order, key=lambda i: (-score[i], keys[i]))),
    }


def assign(orders, pairs):
    result = {}
    for label, keys in orders.items():
        rank, key = next(((i, k) for i, k in enumerate(keys, 1) if k in pairs), (None, None))
        result[label] = dict(top=keys[:8], rank=rank, selected=key)
    return result


def main():
    seal(
        "08-before-match",
        program=fingerprint(HERE / "assignment.py"),
        source=fingerprint(RESULTS),
        selection=fingerprint(STUDY),
        briefs=fingerprint(TASKS),
        index=fingerprint(INDEX),
    )
    pack = library()
    menu = match(pack, read(RESULTS), read(STUDY)["study"])
    save(MENU, menu)
    pairs = menu["pairs"]
    print(
        "Eligible",
        len(pairs),
        Counter(menu["unavailable"].values()),
        "word gaps",
        Counter(p["word_gap"] for p in pairs.values()),
        flush=True,
    )
    seal("09-before-retrieval", menu=digest(menu))
    idx = case_index.load(INDEX, pack)
    encoder = Encoder(Settings().cache)
    tasks = read(TASKS)
    result = {}
    for task, row in tasks.items():
        if row["status"] != "ok":
            continue
        question = row["question"]
        query = np.array(encoder.query(question), dtype=np.float64)
        orders = ranking(idx.keys, idx.rows @ query, lexical(pack, list(idx.keys), question))
        result[task] = assign(orders, pairs)
    save(RANKS, result)
    print("Rankings", seal("10-retrieval", ranks=digest(result)))
    for method in ("dense", "bm25", "hybrid"):
        print(
            method,
            len({r[method]["selected"] for r in result.values()} - {None}),
            "unique, top 8",
            sum((r[method]["rank"] or 2347) <= 8 for r in result.values()),
        )


def pick_diagnostic(pairs):
    return sorted(pairs, key=lambda k: sort_key("diagnostic", k))[:72]


if __name__ == "__main__":
    main()
