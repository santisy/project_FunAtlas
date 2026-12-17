"""Offline rank comparison. The optional hosted development pilot uses only public inputs."""

import argparse
from contextlib import ExitStack
from time import perf_counter

from funatlas.encoder_assets import MODEL_REV
from funatlas.flash import Flash
from funatlas.studio import account_reader, snapshot
from funatlas.studio.billing import SCALE
from funatlas.studio.design_evidence import Pool, Scope, combine
from funatlas.studio.indexing import edition_id
from funatlas.studio.release import SnapshotLibrary
from funatlas.studio.retrieval import Matches, Ranking, fuse
from funatlas.studio.revision_types import ReviewState
from research.evidence_loop.meter import Tape

from .bench import EFFECTS, ROOT, public_makers, read, write
from .first_reader import read_early
from .meter import EngineMeter


def positive():
    audit = read(EFFECTS / "supply.json")["cases"]
    return {q: [r["key"] for r in v["records"] if r["released"]] for q, v in audit.items()}


def pos(keys, records):
    return min((1 + keys.index(k) for k in records if k in keys), default=None)


def pool_for(prompt, data, *, vector=True):
    scope = Scope(
        apps=[],
        genres=[prompt["genre"]],
        channels=["discussion", "review"],
        unresolved=[],
        excluded_pins=[],
    )
    ranks = [
        Ranking(keys, data["vector"][i] if vector else [], Matches({}, {}, False), {})
        for i, keys in enumerate(data["lexical"])
    ]
    return Pool(scope, data["phrases"], ranks, [])


def replay(pages=()):
    snap = snapshot.load()
    # No database is used here. Only reconstruct candidates from actual SQL lists.
    lib = SnapshotLibrary(
        snap.pack, edition_id(snap.pack, MODEL_REV), None, None, grades=snap.grades
    )
    truth = positive()
    queries = public_makers()
    vec = read(ROOT / "vectors-original.json")
    text = read(ROOT / "before.json")
    result = {}
    for q, prompt in queries.items():
        v = vec[q]
        if v["lexical"] != text[q]["lexical"] or v["phrases"] != text[q]["phrases"]:
            raise ValueError("Changed text ranking")
        blended = pool_for(prompt, v)
        lexical = pool_for(prompt, v, vector=False)
        rows = [r.key for r in blended.candidates(lib)]
        if rows[: len(v["offered"])] != v["offered"]:
            raise ValueError("Stored order differs")
        answers = {}
        windows = {}

        def compute(name, keys, prompt=prompt, q=q, windows=windows, answers=answers):
            offered, _ = account_reader.window(lib, prompt["question"], keys)
            windows[name] = [r.key for r in offered]
            answers[name] = pos(windows[name], truth[q])

        state = ReviewState()
        compute("text", text[q]["lists"]["standard"])
        compute("cosine", v["vector"][0])
        compute("vector-consensus", fuse(*v["vector"]))
        compute("bm25", lib.statements.search(blended.phrases, blended.scope, state, limit=48))
        compute("hybrid", v["offered"])
        for name, pool in [("lex", lexical), ("hybrid", blended)]:
            scores = combine(pool.rankings)
            compute(name + "-deep", sorted(scores, key=lambda k: (-scores[k], k)))
            compute(name + "-reader", account_reader.candidates(lib, pool, state))
        if pages:
            compute("page-reader", account_reader.candidates(lib, blended, state, pages=pages))
        result[q] = {"windows": windows, "positive": answers, "labels": truth[q]}
    print("Known direct answers only. All questions", len(result))
    for k in result["h01"]["positive"]:
        ranks = [v["positive"][k] for v in result.values() if v["labels"]]
        print(k, [sum(1 for r in ranks if r and r <= n) for n in (1, 3, 10, 24, 48)], ranks)
    write(ROOT / ("screen-pages.json" if pages else "screen.json"), result)
    return lib, result


def pilot(online):
    lib, rows = replay()
    question = public_makers()["h07"]
    pool = pool_for(question, read(ROOT / "vectors-original.json")["h07"])
    with ExitStack() as stack:
        meter = EngineMeter(stack.enter_context(Flash())) if online else None
        for arm in ("hybrid-reader", "hybrid"):
            call = Tape(ROOT / "calls" / "pilot" / arm, "pilot", meter)
            start = perf_counter()
            result = read_early(
                lib,
                call,
                [],
                question["question"],
                pool,
                rows["h07"]["windows"][arm],
                ReviewState(),
            )
            call.complete()
            print(
                arm,
                result.reading.model_dump(),
                len(result.offered),
                call.cost / SCALE,
                round(perf_counter() - start, 3),
            )


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--pilot", action="store_true")
    ap.add_argument("--hosted", action="store_true")
    args = ap.parse_args()
    if args.pilot:
        pilot(args.hosted)
    else:
        replay()
