"""Compare standard sparse, semantic and reciprocal-rank retrieval on development questions."""

from collections import Counter

from funatlas.studio import statement_index
from funatlas.studio.evidence_search import Finder, Question, independent
from funatlas.studio.revision_types import snapshot
from funatlas.studio.statement_search import weave

from .cohort import ROOT, immutable, read, require
from .pilot import opened

FOLDER = ROOT / "mapping"


def fuse(*lists):
    totals = Counter()
    for lane in lists:
        require(len(set(lane)) == len(lane), "Duplicate contribution")
        for i, k in enumerate(lane, 1):
            totals[k] += 1.0 / (60 + i)
    return sorted(totals, key=lambda k: (-totals[k], k))


def measure(cases):
    output = {}
    for arm in next(iter(cases.values())):
        ranks = [row[arm] for row in cases.values()]
        output[arm] = dict(
            hits=[sum(0 < r <= s for r in ranks) for s in (1, 2, 4, 8, 16, 32)],
            mrr=sum(1 / r if 0 < r <= 4 else 0 for r in ranks) / len(ranks),
        )
    return output


def run():
    data = read(ROOT / "published/evidence.json")
    prior = data["ranking"]["earlier"]
    rows = {}
    with opened() as lib:
        finder = Finder(lib, statement_index.load(ROOT / "notes.f32", lib.pack))
        state = snapshot(lib)
        for q, t in data["tasks"]["earlier"].items():
            req = Question(query=t["question"], genre=t["genre"])
            record = finder.find(req, state)
            scope = record.scope
            require(not scope.apps, "Unexpected title in development")
            ids = finder.eligible(scope, state)
            vector = finder.nearest(ids, [req.query], limit=len(ids))[0]
            bm25 = lib.statements.search([req.query], scope, state, limit=len(ids))
            rich = record.lanes["context"]
            require(
                vector[:40] == record.lanes["statement"] and bm25[:40] == record.lanes["words"],
                "Rank changed",
            )
            arms = dict(
                A=prior[q]["A"],
                B=record.contextual,
                title_context=rich,
                statement=vector,
                words=bm25,
                alternate=weave(vector[:40], bm25[:40]),
                two_full=fuse(vector, bm25),
                two_40=fuse(vector[:40], bm25[:40]),
                three_40=fuse(rich[:40], vector[:40], bm25[:40]),
            )
            rows[q] = {}
            for label, lane in arms.items():
                doc = prior[q]["target"]
                shortlist = independent(lib.pack, lane[:80])[:32]
                rows[q][label] = shortlist.index(doc) + 1 if doc in shortlist else 0
    result = measure(rows)
    immutable(FOLDER / "dev.json", dict(rows=rows, summary=result))
    for label, v in result.items():
        print(label, v["hits"], round(v["mrr"], 3))


if __name__ == "__main__":
    run()
