"""Bounded supplemental search with one slot rotation among search paths."""

from collections.abc import Sequence

from .evidence_reader import WINDOW
from .evidence_search import Question, Search, independent
from .examples import subject
from .pack import Pack
from .release import SnapshotLibrary
from .retrieval import fuse, rank
from .revision_types import ReviewState
from .statement_search import weave


def anchored(
    lib: SnapshotLibrary, question: Question, search: Search, reviews: ReviewState
) -> list[str]:
    """Rebuild keyword-anchored candidates from one frozen project view."""
    p = lib.pack
    scope = search.scope
    text = subject(p, question.query, scope.apps)
    if not text:
        return []
    lanes = []
    with lib.read() as conn:
        targets: list[int | None] = [*scope.apps] or [None]
        for app in targets:
            ranks = rank(
                conn,
                lib,
                text,
                apps=[app] if app else None,
                genres=scope.genres,
                channels=scope.channels,
                excluded=reviews.excluded,
                study=False,
            )
            lex = set(ranks.lexical)
            lanes.append([k for k in fuse(ranks.lexical, ranks.vector) if k in lex])
    return weave(*lanes)[:WINDOW]


def compose(
    pack: Pack, result: Search, selected: list[str], added: list[str], old: Sequence[str]
) -> list[str]:
    if (
        len(selected) > 6
        or len(set(selected)) != len(selected)
        or not set(selected) <= set(result.pool)
    ):
        raise ValueError("Invalid candidate set")
    order = weave(added, old, result.lanes["context"], result.complementary)
    return independent(pack, [*selected, *order])[:WINDOW]
