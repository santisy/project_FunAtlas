"""Audit real ranked pools at common cutoffs with immutable query plans. No model dispatch."""

import argparse
from statistics import mean

from funatlas.studio import account_reader
from funatlas.studio.design_dialogue import research
from funatlas.studio.design_evidence import combine
from funatlas.studio.engine import Request
from funatlas.studio.retrieval import fuse
from funatlas.studio.revision_types import ReviewState
from funatlas.studio.source_review import interpret
from research.evidence_loop.meter import Tape

from . import sessions
from .bench import ROOT, read
from .replication import save
from .vectors import temporary

K = (1, 3, 6, 10, 24, 48)


def audit(lib, name, q, task, target, results):
    (fields,) = sessions.requests(task)
    del fields["new_project"]
    request = Request.model_validate(fields)
    call = Tape(ROOT / "calls" / name / q / "plan", f"{name}-{q}-plan", None)
    plan, retained = interpret(call, [], request, [], lib.pack)
    call.complete()
    pool = research(lib, request, plan, retained, 1, reviews=ReviewState())
    before, after = [results[q][a]["turns"][0]["result"] for a in sessions.ARMS]
    if after and after["searches"][: len(pool.phrases)] != pool.phrases:
        raise ValueError("Rebuilt a different search")
    lanes = {}
    state = ReviewState()
    ranks = pool.rankings
    terms = [r.lexical for r in ranks]
    dense = [r.vector for r in ranks]
    scores = combine(ranks)
    sparse = lib.statements.search(pool.phrases, pool.scope, state, limit=48)
    merged = account_reader.candidates(lib, pool, state)
    lanes["full_text"] = terms[0] if terms else []
    lanes["cosine"] = dense[0] if dense else []
    lanes["cosine_fused"] = fuse(*dense)
    lanes["bm25"] = lib.statements.search([task["question"]], pool.scope, state, limit=48)
    lanes["bm25_all"] = sparse
    lanes["rrf2"] = fuse(*terms, *dense)
    lanes["rrf3"] = fuse(*terms, *dense, sparse)
    lanes["weighted"] = sorted(scores, key=lambda k: (-scores[k], k))
    lanes["diverse"] = [r.key for r in pool.candidates(lib)]
    lanes["merged"] = merged
    windows = {}
    for method, keys in lanes.items():
        if len(keys) != len(set(keys)):
            raise ValueError("Duplicate in scoring")
        shown, _ = account_reader.window(lib, request.question, keys)
        windows[method] = [d.key for d in shown]
    assessment = (after or {}).get("assessment", {})
    if assessment and assessment["candidates"] != windows["merged"]:
        raise ValueError("Ranking did not reconstruct the full model input")

    def citation(arm):
        return [] if not arm else [r["key"] for r in arm["references"]]

    windows.update(
        original_input=before["retrieved"] if before else [],
        original_cited=citation(before),
        reader_input=assessment.get("shortlist", []),
        reader_cited=citation(after),
    )
    return dict(
        phrases=pool.phrases,
        target=target,
        cosine=[r.cosine.get(target) for r in ranks],
        score=scores.get(target),
        ranks={
            m: keys.index(target) + 1 if target in keys else None for m, keys in windows.items()
        },
        candidates=windows,
    )


def run(name="replicate"):
    path = ROOT / name
    draw = read(
        ROOT / ("replication" if name == "replicate" else "bridge-authors") / "targets.json"
    )
    items = read(path / "tasks.json")
    results = read(path / "results.json")
    with temporary() as lib:
        rows = {r["id"]: audit(lib, name, r["id"], items[r["id"]], r["key"], results) for r in draw}
    table = {}
    for method in next(iter(rows.values()))["ranks"]:
        ranks = [r["ranks"][method] for r in rows.values()]
        table[method] = dict(
            hits={str(k): sum(bool(r and r <= k) for r in ranks) for k in K},
            mrr=mean(1 / r if r else 0.0 for r in ranks),
            avg_size=mean(len(r["candidates"][method]) for r in rows.values()),
        )
        print(method, list(table[method]["hits"].values()), round(table[method]["mrr"], 3))
    save(path / "retrieval.json", dict(cases=rows, summary=table))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--bridge", action="store_true")
    run("bridge" if p.parse_args().bridge else "replicate")
