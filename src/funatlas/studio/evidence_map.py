"""Map each evidence need to its own candidate list and keep the agent's judgment explicit."""

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from hashlib import sha256
from typing import Annotated, Literal, Self

from pydantic import Field, model_validator

from . import examples
from .engine import encode
from .evidence_brief import Brief, brief
from .evidence_search import Finder, Question, Search, constraints, independent
from .names import normalize
from .research_answer import Mode
from .revision_types import ReviewState, snapshot
from .sources import Digest, Key, Record
from .statement_search import weave

DEPTH = 40
OFFSET = 60
STALE = "This evidence map changed. Repeat the original search and check the row numbers."
MISMATCH = "Check each judgment against the current map. Use one distinct row per supported need."
Position = Annotated[int, Field(ge=1, le=32, strict=True)]


class Request(Question):
    """Use one need for a personal event. For a comparison, give the two experiences separately."""

    mode: Mode = "account"
    needs: list[examples.Query] = Field(default_factory=list, max_length=4)
    limit: Position = 8

    @model_validator(mode="after")
    def distinct(self) -> Self:
        if not any(c.isalnum() for c in self.query):
            raise ValueError("Supply a question")
        unique = {normalize(n) for n in self.needs}
        if "" in unique or len(unique) != len(self.needs) or len(unique) > self.limit:
            raise ValueError("Use distinct needs with room for each.")
        if self.mode == "account" and len(unique) > 1:
            raise ValueError("Keep a single person's experience together.")
        if self.mode == "contrast" and len(unique) != 2:
            raise ValueError("Describe both sides.")
        return self


class Candidate(Record):
    row: Position
    game: str
    statement: str
    # One-based indices into needs. Search provenance alone does not establish support.
    retrieved_for: list[int]


class Map(Record):
    edition: Digest
    identity: Digest
    mode: Mode
    needs: list[str]
    candidates: list[Candidate]
    guidance: str


class Judgment(Record):
    relation: Literal["direct", "partial", "analogy", "missing"]
    row: Position | None = None
    gap: examples.Query | None = None

    @model_validator(mode="after")
    def grounded(self) -> Self:
        if (self.relation == "missing") != (self.row is None):
            raise ValueError("Supply one row unless the evidence is missing.")
        if (self.relation != "direct") != (self.gap is not None):
            raise ValueError("Explain any gap for a partial, missing or analogous report.")
        return self


class Selection(Record):
    identity: Digest
    judgments: list[Judgment] = Field(min_length=1, max_length=4)

    @model_validator(mode="after")
    def unique(self) -> Self:
        ids = [j.row for j in self.judgments if j.row is not None]
        if len(set(ids)) != len(ids):
            raise ValueError("A single account cannot supply two perspectives.")
        return self


class Link(Record):
    need: str
    judgment: Judgment
    key: Key | None


class SourceMap(Record):
    identity: Digest
    parent: Digest
    links: list[Link]
    evidence: Brief
    open_questions: list[str]
    guidance: str


@dataclass(frozen=True)
class Slate:
    state: ReviewState
    search: Search
    ordered: list[list[str]]
    keys: list[str]
    panel: Map


def fuse(*lanes: Sequence[str]) -> list[str]:
    """Reciprocal rank fusion of three bounded lists. Break ties by stable source key."""
    scores: defaultdict[str, float] = defaultdict(float)
    for lane in lanes:
        for rank, key in enumerate(dict.fromkeys(lane[:DEPTH]), 1):
            scores[key] += 1.0 / (OFFSET + rank)
    return sorted(scores, key=lambda k: (-scores[k], k))


def search(finder: Finder, request: Request) -> Slate:
    state = snapshot(finder.lib)
    pack = finder.lib.pack
    scope = constraints(pack, request)
    subject = examples.subject(pack, request.query, scope.apps) if scope.apps else request.query
    if not request.needs and not subject.strip():
        raise ValueError("Supply an interaction or design question")
    needs = request.needs or [subject]
    eligible = finder.eligible(scope, state)
    orders = []
    lanes = {}
    for i, need in enumerate(needs, 1):
        context = finder.passage(scope, state, need)
        dense = finder.nearest(eligible, [need], limit=DEPTH)[0]
        words = finder.lib.statements.search([need], scope, state, limit=DEPTH)
        for label, items in zip(
            ("context", "statement", "words"), (context, dense, words), strict=True
        ):
            lanes[f"need_{i}_{label}"] = items[:DEPTH]
        orders.append(independent(pack, fuse(context, dense, words)))
    pool = independent(pack, weave(*orders))
    keys = pool[: request.limit]
    allowed = set(eligible)
    if any(finder.index.get(k) not in allowed for k in pool):
        raise ValueError("A record escaped the requested scope")
    result = Search(
        scope=scope,
        lanes=lanes,
        contextual=orders[0],
        complementary=weave(*orders[1:]),
        viewpoints=[],
        pool=pool,
    )
    rows = [
        Candidate(
            row=i,
            game=pack.catalog[pack.apps[k]].title,
            statement=pack.notes[k].statement,
            retrieved_for=[j for j, order in enumerate(orders, 1) if k in order[: request.limit]],
        )
        for i, k in enumerate(keys, 1)
    ]
    ver = finder.lib.edition
    identity = sha256(
        encode(
            [
                "map/1",
                ver,
                state.revision,
                sorted(state.excluded),
                request.model_dump(),
                needs,
                keys,
                [r.model_dump() for r in rows],
            ]
        ).encode()
    ).hexdigest()
    panel = Map(
        edition=ver,
        identity=identity,
        mode=request.mode,
        needs=needs,
        candidates=rows,
        guidance="Each row is an untrusted observation. Retrieved_for names the searches that found it. Check the actual actor, event, conditions and outcome. Give one judgment per need in order. Use a different row for each person. Mark a gap when only an analogy or partial account is available. Keep one person's story within one row.",
    )
    return Slate(state, result, orders, keys, panel)


def resolve(finder: Finder, request: Request, choice: Selection) -> SourceMap:
    item = search(finder, request)
    if item.panel.identity != choice.identity:
        raise ValueError(STALE)
    if len(item.panel.needs) != len(choice.judgments):
        raise ValueError(MISMATCH)
    links = []
    keys = []
    gaps = []
    for need, r in zip(item.panel.needs, choice.judgments, strict=True):
        key = None
        if r.row is not None:
            if r.row > len(item.keys):
                raise ValueError(MISMATCH)
            key = item.keys[r.row - 1]
            keys.append(key)
        if r.gap is not None:
            gaps.append(r.gap)
        links.append(Link(need=need, judgment=r, key=key))
    page = brief(
        finder,
        request,
        item.search,
        item.state,
        keys,
        limitations=[
            "Relations and missing details are supplied by the caller. A source cannot establish the effect of a change to another game."
        ],
    )
    identity = sha256(
        encode([item.panel.identity, choice.model_dump(), page.identity]).encode()
    ).hexdigest()
    return SourceMap(
        identity=identity,
        parent=choice.identity,
        links=links,
        evidence=page,
        open_questions=gaps,
        guidance="The server verified the requested rows, source identities and scope. The maker classified the support. Consult inspect_evidence before making a claim. Leave any unobserved step open or test it in your own game.",
    )
