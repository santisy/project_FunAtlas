"""Two-stage retrieval over the fixed archive. All passages stay inside the private workspace."""

import argparse
from dataclasses import asdict
from time import perf_counter

import numpy as np

from funatlas.config import Settings
from funatlas.embedding import Encoder
from funatlas.studio.names import normalize
from funatlas.studio.research_plan import Plan
from funatlas.studio.statement_search import expression, weave
from scripts.studio.field.release import SENSITIVE

from .archive import INDEX, PRIVATE, eligible, home, ix
from .cohort import ROOT, development, immutable, read, require
from .raw_panel import grades, issue


def phrase_or(terms):
    phrases = list(dict.fromkeys(normalize(t) for t in terms))
    return " OR ".join(f'"{p}"' for p in phrases if p and all(c == " " or c.isalnum() for c in p))


def expressions(question, plan):
    # Token-level matching lets a player say "skip this tempting card reward".
    routes = {"question": expression([question])}
    if plan:
        for name, op in (("phrases", phrase_or), ("tokens", expression)):
            a, b = op(plan.focus), op(plan.pivot)
            if a and b:
                routes[name] = f"({a}) AND ({b})"
        routes["either"] = phrase_or([*plan.focus, *plan.pivot])
    return {k: expr for k, expr in routes.items() if expr}


def ranked(db, expr, limit):
    data = []
    seen = set()
    # Read index row ids before touching source text. Bound work independently for each probe.
    rs = db.execute(
        "SELECT rowid FROM english WHERE english MATCH ? ORDER BY rank,rowid LIMIT ?",
        (expr, limit * 8),
    )
    for (rowid,) in rs:
        app, lang, sha, start, text = db.execute(
            "SELECT d.app,d.language,d.sha,p.start,p.text FROM passages p JOIN documents d ON d.rowid=p.doc WHERE p.rowid=?",
            (rowid,),
        ).fetchone()
        if sha in seen:
            continue
        h = ix._hit(app, lang, text, sha.hex(), start)
        if not eligible(h) or SENSITIVE.search(h.text):
            continue
        data.append(h)
        seen.add(sha)
        if len(data) == limit:
            break
    rs.close()
    return data


def distinct(candidates, limit):
    docs = set()
    spans = set()
    selected = []
    for h in candidates:
        if h.sha256 in docs or h.span in spans:
            continue
        docs.add(h.sha256)
        spans.add(h.span)
        selected.append(h)
        if len(selected) == limit:
            break
    return selected


def corpus(task, plan, budget):
    query = task["question"]
    with ix._open(INDEX, task["genre"]) as db:
        routes = {name: ranked(db, expr, budget) for name, expr in expressions(query, plan).items()}
    # Keep several windows from the same account until the final choice of window.
    keys = [str(k) for k in ("phrases", "tokens", "question", "either") if k in routes]
    pool = weave(*[[h.key for h in routes[name]] for name in keys])
    bykey = {h.key: h for rows in routes.values() for h in rows}
    return [bykey[k] for k in pool[:budget]], {
        name: [h.key for h in rows] for name, rows in routes.items()
    }


def rerank(encoder, task, plan, candidates):
    probes = [task["question"]] + (plan.probes if plan else [])
    queries = np.array([encoder.query(t) for t in probes], dtype=np.float32)
    # The published quantized model changes slightly with padding and batch order.
    vectors = np.array([encoder.passages([h.text])[0] for h in candidates], dtype=np.float32)
    similarities = queries @ vectors.T

    def order(scores):
        return [candidates[i] for i in np.argsort(-scores, kind="stable")]

    dense = order(similarities[0])
    selected = order(similarities.max(axis=0))
    if plan:
        alternates = [order(v) for v in similarities[1:]]
        varied = weave(*[[h.key for h in rows] for rows in [dense, *alternates]])
        entries = {h.key: h for h in candidates}
        varied = [entries[k] for k in varied]
    else:
        varied = dense
    return {
        "expanded": candidates,
        "dense": dense,
        "best_probe": selected,
        "varied": varied,
    }, similarities.tolist()


def collect(tasks, plans, folder, *, budget=48):
    home()
    encoder = Encoder(Settings().cache)
    out = PRIVATE / folder
    elapsed = {}
    for j, (q, task) in enumerate(tasks.items(), 1):
        start = perf_counter()
        plan = plans[q]
        items, routes = corpus(task, plan, budget)
        require(len(items) >= 8, "Unexpected sparse candidate pool")
        mid = perf_counter()
        methods, scores = rerank(encoder, task, plan, items)
        elapsed[q] = [round((mid - start) * 1000, 3), round((perf_counter() - start) * 1000, 3)]
        immutable(
            out / "pool" / f"{q}.json",
            dict(
                routes=routes,
                scores=scores,
                candidates=[asdict(h) for h in items],
                orders={
                    method: [h.key for h in distinct(rows, budget)]
                    for method, rows in methods.items()
                },
            ),
        )
        if j == 1 or j % 5 == 0:
            print(j, q, len(items), elapsed[q], flush=True)
    run = out / "timings.json"
    if not run.exists():
        immutable(run, elapsed)
    print(
        "median/p95 per question",
        np.quantile(np.array(list(elapsed.values())), [0.5, 0.95], axis=0).tolist(),
    )


def load(folder, tasks):
    out = {}
    for q in tasks:
        r = read(PRIVATE / folder / "pool" / f"{q}.json")
        hits = {x["key"]: ix.Hit(**x) for x in r["candidates"]}
        out[q] = {k: [hits[key] for key in lst] for k, lst in r["orders"].items()}
    return out


def deal(tasks):
    rankings = load("development", tasks)
    arms = {
        method: {q: v[method][:8] for q, v in rankings.items()}
        for method in ("expanded", "dense", "varied")
    }
    issue("alternative", tasks, arms, prior=grades("initial"))


def dev_plans():
    return {
        q: Plan.model_validate(r) if r else None for q, r in read(ROOT / "pilot/plans.json").items()
    }


if __name__ == "__main__":
    args = argparse.ArgumentParser()
    args.add_argument("--collect", action="store_true")
    params = args.parse_args()
    tasks = development()
    if params.collect:
        collect(tasks, dev_plans(), "development")
    deal(tasks)
