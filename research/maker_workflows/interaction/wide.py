"""Open a larger reading room on the legacy probes. The first 24 must match the measured slate."""

from funatlas.config import Settings
from funatlas.embedding import Encoder
from research.maker_workflows.architecture.common import GENRES, check, digest, read, save

from .projection import group, scale
from .slates import independent, sets
from .token_index import DOCS, LAB, encode, open_index


def expand(model, index, notes, request, *, count=96):
    q = request["query"]
    clauses = request["parts"]
    search = request["search"]
    values = {
        t: scale(index.evaluate(t, encode(model, t, question=True))["combined"])
        for t in dict.fromkeys([q, *clauses, *search])
    }
    needs = [
        values[q] + (values[t] + values[search[min(i, len(search) - 1)]]) / 2
        for i, t in enumerate(clauses)
    ]
    positions = sets(needs, count * 2)
    return independent([index.keys[j] for j in positions], notes, limit=count)


def run(folder):
    spec = read(folder / "requests.json")
    recorded = read(folder / "results.json")
    notes = read(DOCS)
    docs, corpus, rows, pieces, cuts = open_index()
    model = Encoder(Settings().cache)
    vocab = model.tokenizer.get_vocab_size()
    answers = {}
    for genre in GENRES:
        ids = [i for i, k in enumerate(docs) if notes[k]["genre"] == genre]
        scope = group(ids, corpus, docs, rows, pieces, cuts, vocab)
        try:
            for q, case in spec.items():
                if case["genre"] == genre:
                    keys = expand(model, scope, notes, case)
                    check(keys[:24] == recorded[q]["whole_plus.combined"], "Changed top 24")
                    check(len(keys) == 96, "Insufficient candidates")
                    answers[q] = keys
        finally:
            scope.close()
        print("Expanded", len(answers), flush=True)
    check(set(answers) == set(recorded), "Missing cases")
    save(folder / "wide.json", answers)
    print("Full slates", digest(answers))


if __name__ == "__main__":
    run(LAB / "client")
