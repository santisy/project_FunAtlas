"""Generate matched 24 and 96 report panels. Only the genre and question-only plans enter."""

from __future__ import annotations

from pathlib import Path

from funatlas.config import Settings
from funatlas.embedding import Encoder
from funatlas.studio.investigation_prompts import Focus, Reading
from funatlas.studio.investigation_service import Request, _GenreSearch
from funatlas.studio.statement_search import weave
from research.maker_workflows.architecture.common import GENRES, check, digest, read, save
from research.maker_workflows.architecture.trial import ED, opened

from .projection import group
from .token_index import DOCS, LAB, open_index
from .wide import expand

AREA = LAB / "extension"
HERE = Path("research/maker_workflows/interaction")


def conventional(finder, request):
    spec = Request(query=request["query"], genre=request["genre"], titles="genre_only")
    search = _GenreSearch(finder, spec, None)
    first = tuple(request["parts"])
    alternate = tuple(request["search"])
    check(1 <= len(first) <= 2 and 1 <= len(alternate) <= 2, "Malformed needs")
    focus = Focus("account" if len(first) == 1 else "contrast", first, alternate, True)
    window = search.open(focus)
    second = search.supplement("hybrid", focus, window, Reading((), "missing", (), True))
    initial = list(window + second.keys)
    queries = list(dict.fromkeys([*first, *alternate]))
    later = weave(*(search._order(t) for t in queries))
    slate = search._distinct(initial + later)
    if len(slate) < 96:
        more = finder.nearest(search.eligible, queries, limit=192)
        slate = search._distinct(slate + weave(*more))
    return slate[:96]


def generate(spec, folder):
    check(all(set(x) == {"query", "genre", "parts", "search"} for x in spec.values()), "Leakage")
    conventional_path = folder / "conventional.json"
    with opened(ED) as (finder, _):
        rows = {}
        for k, r in spec.items():
            rows[k] = conventional(finder, r)
            if len(rows) % 48 == 0:
                print("Conventional", len(rows), flush=True)
    save(conventional_path, rows)
    notes = read(DOCS)
    docs, corpus, tokens, pieces, cuts = open_index()
    model = Encoder(Settings().cache)
    vocab = model.tokenizer.get_vocab_size()
    table = {}
    for genre in GENRES:
        ids = [i for i, k in enumerate(docs) if notes[k]["genre"] == genre]
        scope = group(ids, corpus, docs, tokens, pieces, cuts, vocab)
        try:
            for k, r in spec.items():
                if r["genre"] == genre:
                    table[k] = expand(model, scope, notes, r)
        finally:
            scope.close()
        print("Expanded", len(table), flush=True)
    save(folder / "multivector.json", table)
    check(set(table) == set(spec) == set(rows), "Input loss")
    for q, r in spec.items():
        for keys in (table[q], rows[q]):
            check(
                len(set(keys)) == len(keys) == 96
                and all(notes[k]["genre"] == r["genre"] for k in keys),
                "Scope",
            )
    print("Panels", len(table), digest(table), digest(rows), flush=True)


def validate():
    from .reading import lists

    batch = AREA / "dev"
    spec = read(LAB / "client/requests.json")
    generate(spec, batch)
    archive = lists()
    check(read(batch / "multivector.json") == archive["wide"], "Changed expanded slate")
    conventional = read(batch / "conventional.json")
    matched = sum(values[:24] == archive["static"][k] for k, values in conventional.items())
    print("Conventional prefix", matched, len(conventional), flush=True)


if __name__ == "__main__":
    validate()
