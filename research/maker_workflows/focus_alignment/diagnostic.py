"""Replay the old public question archive with complete versus compressed need tuples."""

from dataclasses import replace

from funatlas.studio import token_search, token_vectors
from funatlas.studio.investigation_prompts import Focus
from funatlas.studio.investigation_service import Request, _GenreSearch
from research.maker_workflows.architecture.common import GENRES, check, digest, read, save
from research.maker_workflows.architecture.trial import ED, opened
from research.maker_workflows.interaction.token_index import LAB

from .candidate import OUT


def run():
    banks = ("full", "client")
    inputs = {b: read(LAB / b / "requests.json") for b in banks}
    previous = {b: read(LAB / b / "results.json") for b in banks}
    rows = []
    with opened(ED) as (finder, _):
        index = token_vectors.load(
            LAB / "serving.f32", finder.lib.pack, finder.lib.encoder.tokenizer.get_vocab_size()
        )
        engine = token_search.TokenSearch(finder, index)
        for genre in GENRES:
            for bank, work in inputs.items():
                for q, item in work.items():
                    if item["genre"] != genre:
                        continue
                    spec = Request(query=item["query"], genre=genre, titles="genre_only")
                    inv = _GenreSearch(finder, spec, None)
                    parts, rewrites = tuple(item["parts"]), tuple(item["search"])
                    n = max(len(parts), len(rewrites))
                    plan = Focus("contrast" if n == 2 else "account", parts, rewrites, True)
                    new_plan = replace(
                        plan,
                        parts=tuple(parts[i % len(parts)] for i in range(n)),
                        search=tuple(rewrites[i % len(rewrites)] for i in range(n)),
                    )
                    old = previous[bank][q]["whole_plus.combined"]
                    new = engine(inv, new_plan, 96)
                    if plan == new_plan:
                        check(new[:24] == old, "Changed normal rank")
                    else:
                        comparison = engine(inv, plan, 96)[:24]
                        check(comparison in (old, new[:24]), "Changed archive and candidate")
                    rows.append(
                        dict(
                            bank=bank,
                            q=q,
                            lengths=[len(parts), len(rewrites)],
                            old=digest(old),
                            new=digest(new[:24]),
                            swapped={
                                str(k): len(set(old[:k]) - set(new[:k])) for k in (2, 4, 8, 24)
                            },
                        )
                    )
            print(genre, len(rows), flush=True)
    check(len(rows) == 336, "Lost old cases")
    save(OUT / "development.json", rows)
    for name in banks:
        subset = [r for r in rows if r["bank"] == name]
        print(
            name,
            len(subset),
            sum(r["old"] != r["new"] for r in subset),
            {n: sum(t["swapped"][str(n)] for t in subset) for n in (2, 4, 8, 24)},
        )
    print(digest(rows))


if __name__ == "__main__":
    run()
