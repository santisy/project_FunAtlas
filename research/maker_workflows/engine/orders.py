"""Explain every rank in the 36 known-record comparisons from the raw lists."""

import argparse
from collections import defaultdict
from math import isfinite

from funatlas.studio.design_dialogue import research
from funatlas.studio.engine import Request
from funatlas.studio.revision_types import ReviewState
from funatlas.studio.source_review import interpret
from research.evidence_loop.meter import Tape

from . import sessions
from .bench import ROOT, read
from .grades import fp, require
from .replication import save
from .vectors import temporary

SETS = ("replicate", "bridge")
ORDERS = ROOT / "orders.json"


def reconstruct(lib, name, q, task):
    (fields,) = sessions.requests(task)
    del fields["new_project"]
    request = Request.model_validate(fields)
    tape = Tape(ROOT / "calls" / name / q / "plan", f"{name}-{q}-plan", None)
    plan, retained = interpret(tape, [], request, [], lib.pack)
    tape.complete()
    state = ReviewState()
    pool = research(lib, request, plan, retained, 1, reviews=state)
    rows = []
    require(not pool.pins and not pool.scope.balanced, "Expected unpinned rank audit")
    for phrase, ranking in zip(pool.phrases, pool.rankings, strict=True):
        rows.append(
            dict(
                phrase=phrase,
                text=ranking.lexical,
                vector=ranking.vector,
                cosine=[ranking.cosine[k] for k in ranking.vector],
            )
        )
    return dict(
        scope=pool.scope.model_dump(mode="json"),
        rows=rows,
        statements=lib.statements.search(pool.phrases, pool.scope, state, limit=48),
    )


def votes(lists, offset, weights=None):
    result = defaultdict(float)
    for order, mass in zip(lists, weights or [1.0] * len(lists), strict=True):
        require(len(order) == len(set(order)), "Repeated key")
        for position, key in enumerate(order, 1):
            result[key] += mass / (offset + position)
    return result


def scores(entry):
    text = [r["text"] for r in entry["rows"]]
    vector = [r["vector"] for r in entry["rows"]]
    for r in entry["rows"]:
        values = r["cosine"]
        require(
            len(values) == len(r["vector"])
            and all(isfinite(v) for v in values)
            and values == sorted(values, reverse=True),
            "Cosine order changed",
        )
    per_phrase = [votes([t, v], 4, [1.0, 1.5]) for t, v in zip(text, vector, strict=True)]
    all_keys = set().union(*per_phrase)
    weighted = {
        key: per_phrase[0].get(key, 0)
        + 0.5 * max((m.get(key, 0) for m in per_phrase[1:]), default=0)
        for key in all_keys
    }
    return dict(
        cosine_fused=votes(vector, 60),
        rrf2=votes(text + vector, 60),
        rrf3=votes([*text, *vector, entry["statements"]], 60),
        weighted=weighted,
    )


def verify(raw):
    count = phrases = positions = 0
    require(set(raw) == set(SETS), "Missing order study")
    for name, cases in raw.items():
        expected = read(ROOT / name / "retrieval.json")["cases"]
        require(set(cases) == set(expected), "Missing target")
        for q, data in cases.items():
            audit = expected[q]
            require([r["phrase"] for r in data["rows"]] == audit["phrases"], "Query changed")
            count += 1
            phrases += len(data["rows"])
            ref = audit["candidates"]
            for k, order in (
                ("full_text", data["rows"][0]["text"]),
                ("cosine", data["rows"][0]["vector"]),
                ("bm25_all", data["statements"]),
            ):
                require(ref[k] == order[: len(ref[k])], "First lookup drift")
            values = scores(data)
            require(
                audit["score"] == values["weighted"].get(audit["target"]), "Different target sum"
            )
            for k, pool in values.items():
                ranked = sorted(pool, key=lambda x: (-pool[x], x))
                require(ranked[: len(ref[k])] == ref[k], f"Different order {name}/{q} {k}")
                positions += len(ref[k])
    require(count == 36, "Unexpected study size")
    return dict(targets=count, phrases=phrases, positions=positions, sha256=fp(raw))


def run():
    data = {}
    with temporary() as lib:
        for name in SETS:
            items = read(ROOT / name / "tasks.json")
            keys = read(ROOT / name / "retrieval.json")["cases"]
            data[name] = {q: reconstruct(lib, name, q, items[q]) for q in keys}
    print(verify(data))
    save(ORDERS, data)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--rebuild", action="store_true")
    if parser.parse_args().rebuild:
        run()
    else:
        print(verify(read(ORDERS)))
