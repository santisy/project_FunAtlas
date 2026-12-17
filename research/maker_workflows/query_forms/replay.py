"""Cross two historical planner outputs on the exact same questions. No target input."""

from __future__ import annotations

from pathlib import Path

from funatlas.config import Settings
from funatlas.embedding import Encoder
from research.maker_workflows.architecture.common import GENRES, check, digest, read, save
from research.maker_workflows.interaction.projection import group, scale
from research.maker_workflows.interaction.slates import independent, sets
from research.maker_workflows.interaction.token_index import DOCS, LAB, encode, open_index

OUT = Path(".cache/work/query_forms")
HERE = Path("research/maker_workflows/query_forms")


def ordered(spec):
    query = spec["query"]
    terms = sorted(
        zip(spec["parts"], spec["search"], strict=True), key=lambda pair: query.index(pair[0])
    )
    return tuple(t[0] for t in terms), tuple(t[1] for t in terms)


def replay(scope, model, notes, query, plans):
    strings = [s for parts, search in plans.values() for s in (*parts, *search)]
    scores = {
        t: scale(scope.evaluate(t, encode(model, t, question=True))["combined"])
        for t in dict.fromkeys([query, *strings])
    }

    def rank(parts, search):
        local = [
            scores[query] + (scores[a] + scores[b]) / 2 for a, b in zip(parts, search, strict=True)
        ]
        ids = sets(local, 192)
        docs = independent([scope.keys[i] for i in ids], notes, 96)
        check(len(docs) == 96, "Need complete candidate lists")
        return docs

    outputs = {name: rank(*pair) for name, pair in plans.items()}
    outputs["whole"] = rank([query], [query])
    return outputs


def factorial(maker, remote):
    check(set(maker) == set(remote) == {"genre", "query", "parts", "search"}, "Forbidden data")
    check(all(maker[k] == remote[k] for k in ("query", "genre")), "Changed wording")
    result = {
        "client": (maker["parts"], maker["search"]),
        "full": (remote["parts"], remote["search"]),
    }
    if len(maker["parts"]) == len(remote["parts"]):
        forms = {"M": ordered(maker), "F": ordered(remote)}
        for k, (parts, names) in forms.items():
            result[k + "0"] = (parts, parts)
            result["0" + k] = (names, names)
            for r, (_unused, other) in forms.items():
                result[k + r] = (parts, other)
    return result


def generate(inputs):
    docs, corpus, tokens, pieces, cuts = open_index()
    model = Encoder(Settings().cache)
    vocab = model.tokenizer.get_vocab_size()
    notes = read(DOCS)
    out = {}
    for genre in GENRES:
        ids = [i for i, k in enumerate(docs) if notes[k]["genre"] == genre]
        scope = group(ids, corpus, docs, tokens, pieces, cuts, vocab)
        try:
            for key, (g, question, plans) in inputs.items():
                if g == genre:
                    out[key] = replay(scope, model, notes, question, plans)
        finally:
            scope.close()
        print("Forms", genre, len(out), flush=True)
    check(set(inputs) == set(out), "Incomplete comparison")
    return out


def main():
    a, b = [read(LAB / name / "requests.json") for name in ("client", "full")]
    data = {k: (x["genre"], x["query"], factorial(x, b[k])) for k, x in a.items()}
    check(len(data) == 96, "Development only")
    results = generate(data)
    for label in ("client", "full"):
        old = read(LAB / label / "results.json")
        check(
            all(v[label][:24] == old[k]["whole_plus.combined"] for k, v in results.items()),
            "Reference ranking changed",
        )
    save(OUT / "replay.json", results)
    print("Exact original ranks", digest(results))


if __name__ == "__main__":
    main()
