"""Evidence retrieval for open-ended design conversations.

Rank source-backed passages, never the list of prepared exercises. Queries from
the planner can describe different explanations of the same player behavior.
"""

import re
from collections import Counter, defaultdict
from collections.abc import Sequence
from itertools import zip_longest

from pydantic import Field

from ..steam import AppId
from .depth import CURRENT
from .discovery import Evidence, Kind, describe
from .examples import Query
from .fieldwork import EXPANDED
from .genres import Genre
from .mechanics import affinity, facets
from .records import Operator, Phase
from .retrieval import rank, validate_genre
from .revision_types import ReviewState, snapshot
from .service import Library
from .sources import Key, Record


class Search(Record):
    query: Query
    app: AppId | None = None
    genre: Genre | None = Field(default=None, exclude_if=lambda v: v is None)
    kind: Kind | None = None
    topic: Key | None = None
    phase: Phase | None = None
    operator: Operator | None = None
    limit: int = Field(default=8, ge=1, le=16, strict=True)


def sources(
    lib: Library,
    request: Search,
    *,
    extra: Sequence[str] = (),
    pins: Sequence[str] = (),
    use_affinity: bool = True,
    reviews: ReviewState | None = None,
    across_genres: bool = False,
) -> list[Evidence]:
    """Fuse independent searches. Every candidate belongs to the pinned edition."""
    pack = lib.pack
    reviews = reviews or snapshot(lib)
    if request.topic and request.topic not in pack.topics:
        raise ValueError("Unknown topic")
    if request.app and request.app not in pack.catalog:
        raise ValueError("Game is outside this edition")
    if any(k not in pack.apps for k in pins):
        raise ValueError("Unknown evidence key")
    if set(pins).intersection(reviews.excluded):
        raise ValueError("A pinned note was excluded by the reviewed project")
    if request.app and any(pack.apps[k] != request.app for k in pins):
        raise ValueError("Pinned references and game scope disagree")
    selected = [request.app] if request.app else []
    validate_genre(pack, request.genre, [*selected, *(pack.apps[k] for k in pins)])

    scores: defaultdict[str, float] = defaultdict(float)
    with lib.read() as conn:
        for phrase in dict.fromkeys([request.query, *extra]):
            result = rank(
                conn,
                lib,
                phrase,
                study=False,
                apps=[request.app] if request.app else None,
                genres=[request.genre] if request.genre else [],
                balanced=across_genres,
                excluded=reviews.excluded,
                topic=request.topic,
                phase=request.phase,
                operator=request.operator,
                kind=request.kind,
            )
            # Prefer agreement, but keep space for a semantic match with different wording.
            for weight, ranking in ((1.0, result.lexical), (0.9, result.vector)):
                for i, key in enumerate(ranking[:24]):
                    scores[key] += weight / (10 + i)

    # Mix independent games and evidence roles. A developer description is a lead.
    chosen = list(dict.fromkeys(pins))
    games = Counter(pack.apps[k] for k in chosen)
    groups = Counter(pack.genres[pack.apps[k]] for k in chosen) if across_genres else Counter()
    kinds = Counter(pack.notes[k].kind if k in pack.notes else "lead" for k in chosen)
    pool = set(scores).difference(chosen)

    weighted: dict[str, float] = {}
    for key in pool:
        kind = pack.notes[key].kind if key in pack.notes else "lead"
        score = scores[key] * (1.22 if kind != "lead" else 1.0)
        if use_affinity and pack.plan.pack in (CURRENT, EXPANDED):
            row = pack.notes[key] if key in pack.notes else pack.proposals[key]
            overlap = max(
                affinity(q, row.statement, pack.changes.get(key)) for q in [request.query, *extra]
            )
            score *= 1 + 1.75 * overlap
        weighted[key] = score

    def priority(key: str) -> tuple[int, float, str]:
        kind = pack.notes[key].kind if key in pack.notes else "lead"
        discount = 1 + 0.8 * games[pack.apps[key]] + 0.12 * kinds[kind]
        count = groups[pack.genres[pack.apps[key]]] if across_genres else 0
        return count, -weighted[key] / discount, key

    while pool and len(chosen) < request.limit:
        key = min(pool, key=priority)
        chosen.append(key)
        games[pack.apps[key]] += 1
        if across_genres:
            groups[pack.genres[pack.apps[key]]] += 1
        kinds[pack.notes[key].kind if key in pack.notes else "lead"] += 1
        pool.remove(key)
    return describe(pack, lib.edition, chosen).records


PATCH_REQUEST = re.compile(
    r"\b(?:patch(?:es)?|changelog|release notes?|dated (?:change|update)s?)\b", re.I
)


def patch_request(question: str) -> str:
    """Isolate the explicit source request from a long design brief or follow-up."""
    sentences = re.split(r"(?<=[.!?])\s+|\n+", question.strip())
    matching = [s for s in sentences if PATCH_REQUEST.search(s)]
    return " ".join(re.split(r",\s*even (?:outside|beyond)\b", s, flags=re.I)[0] for s in matching)[
        :600
    ].strip()


def patch_examples(lib: Library, focus: str, expansions: Sequence[str]) -> list[Evidence]:
    """Give each explicit mechanism an opportunity to surface a dated counterexample.

    Search the question and the model's phrases separately. Fusing them first can
    obscure a small clause in a comparison. These remain candidates for inspection.
    """
    if not focus:
        return []
    terms = facets(focus)
    phrases = [focus, *[q for q in expansions if not terms or facets(q).intersection(terms)]]
    lists = [sources(lib, Search(query=q, kind="change", limit=8)) for q in dict.fromkeys(phrases)]
    pool = {item.key: item for group in zip_longest(*lists) for item in group if item is not None}
    wanted = set(terms)
    selected: list[Evidence] = []
    backup: list[Evidence] = []
    for item in pool.values():
        transition = lib.pack.changes[item.key]
        # A patch that fixed an error is not a fixed or guaranteed outcome.
        statement = (
            re.sub(r"\bfixed\b", "", item.statement, flags=re.I)
            if transition.operator == "repair"
            else item.statement
        )
        actual = facets(statement) | {transition.operator}
        overlap = wanted.intersection(actual)
        if overlap:
            selected.append(item)
            wanted.difference_update(overlap)
        elif terms.intersection(actual):
            backup.append(item)
    unique = {item.key: item for item in [*selected, *backup, *pool.values()]}
    return list(unique.values())[:4]


def contextual_sources(
    lib: Library,
    question: str,
    history: str,
    expansions: Sequence[str],
    pins: Sequence[str] = (),
    *,
    separate_patches: bool = True,
) -> tuple[str, list[Evidence]]:
    """Keep the designer's words. Reserve four of ten places for other perspectives."""
    clean = " ".join(question.split())[:600]
    budget = max(0, min(240, 599 - len(clean)))
    context = " ".join(history.split())[:budget]
    direct = (context + " " + clean).strip()
    primary = sources(lib, Search(query=direct, limit=10), pins=pins)
    related = sources(lib, Search(query=expansions[0], limit=10), extra=expansions[1:])
    ordered = [*primary[:6], *related, *primary[6:]]
    if (
        separate_patches
        and lib.pack.plan.pack in (CURRENT, EXPANDED)
        and (focus := patch_request(question))
    ):
        dated = patch_examples(lib, focus, expansions)
        # Preserve supplied evidence, then prefer dated reports before store leads.
        ordered = [
            *primary[: len(pins)],
            *dated,
            *(r for r in ordered if r.kind == "change"),
            *ordered,
        ]
    unique: dict[str, Evidence] = {}
    for row in ordered:
        unique.setdefault(row.key, row)
    return direct, list(unique.values())[:10]
