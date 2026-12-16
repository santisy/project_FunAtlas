"""Operator-only search of captured reviews. Return revalidated passages to screening."""

from collections import Counter
from itertools import zip_longest
from pathlib import Path

from funatlas.studio.account_rank import rank_rows
from funatlas.studio.account_terms import Facets
from funatlas.studio.pack import Pack

from .passage_index import Hit, _hit, _open, verify
from .selection import Fragment


def leads(index: Path, genre: str, terms: Facets, *, limit: int = 30) -> list[Hit]:
    groups = [[], [], []]
    with _open(index, genre) as db:
        for language, terms_for, ratio in [
            ("english", terms.english, 2),
            ("schinese", terms.schinese, 1),
        ]:
            seen = set()
            games = Counter()
            rows = rank_rows(db, terms_for, chinese=language == "schinese")
            for row in rows:
                app, sha, start, text, lang = db.execute(
                    "SELECT d.app, d.sha, p.start, p.text, d.language FROM passages p "
                    "JOIN documents d ON p.doc=d.rowid WHERE p.rowid=?",
                    (row,),
                ).fetchone()
                if lang != language:
                    raise ValueError("Wrong language")
                if sha in seen or games[app] >= 3:
                    continue
                hit = _hit(app, language, text, sha.hex(), start)
                groups[len(seen) % 2 if ratio == 2 else 2].append(hit)
                seen.add(sha)
                games[app] += 1
                if len(seen) == limit:
                    break
    return [hit for group in zip_longest(*groups) for hit in group if hit][:limit]


def materialize(hit: Hit, pack: Pack, archive: Path, genre: str, rank: int) -> Fragment:
    """Check catalog, language, capture, timestamps, safety rules and exact UTF-8 span."""
    from funatlas.studio.sources import Span

    if pack.genres.get(hit.app) != genre or pack.catalog[hit.app].status != "released":
        raise ValueError("Unreleased or mismatched game")
    folder = archive / ("steam" if genre == "deckbuilder" else "casual-steam")
    source = verify(hit, folder)
    if source.recommended is None:
        raise ValueError("Unknown recommendation metadata")
    lang = "en" if source.language == "english" else "zh"
    fragment = Fragment(
        source=source,
        span=Span(start=hit.start, end=hit.end, sha256=hit.span),
        text=hit.text,
        stratum=f"{lang}-{'up' if source.recommended else 'down'}",
        rank=rank,
        game=pack.catalog[hit.app].title,
        genre=genre,
    )
    if fragment.key != hit.key:
        raise ValueError("Mismatched fragment")
    return fragment
