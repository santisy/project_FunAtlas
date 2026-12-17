"""Let a maker inspect more than eight candidates, then recover only the sources they choose."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from hashlib import sha256
from threading import Lock
from typing import Annotated, Literal, Self

from pydantic import Field, StringConstraints, model_validator

from .engine import encode
from .evidence_brief import Brief, brief
from .evidence_search import Finder, Search
from .investigation import Investigation
from .investigation_prompts import Focus, Reading
from .investigation_service import Request, _GenreSearch, client_plan
from .sources import Digest, Record
from .statement_search import weave

Code = Annotated[str, StringConstraints(pattern=r"^[0-9]{2}$")]
Ranker = Callable[[Investigation, Focus, int], list[str]]


class Browse(Request):
    method: Literal["hybrid", "token"] = "hybrid"
    size: Literal[24, 96] = 24


class Selection(Record):
    request: Browse
    identity: Digest
    picks: list[Code] = Field(max_length=8)

    @model_validator(mode="after")
    def distinct(self) -> Self:
        if len(set(self.picks)) != len(self.picks):
            raise ValueError("Select each account at most once.")
        return self


class ReadingList(Record):
    identity: Digest
    edition: Digest
    method: Literal["hybrid", "token"]
    eligible: int
    apps: list[int]
    reports: dict[Code, str]
    guidance: str


@dataclass(frozen=True)
class _Panel:
    inquiry: Investigation
    identity: str
    order: list[str]
    labels: dict[str, str]


def conventional(inv: Investigation, plan: Focus, limit: int) -> list[str]:
    """Use the initial two fixed hybrid windows, then take unused alternatives by turns."""
    first = inv.open(plan)
    second = inv.supplement("hybrid", plan, first, Reading((), "missing", (), True))
    start = list(first + second.keys)
    if len(start) >= limit:
        return start[:limit]
    terms = list(dict.fromkeys([*plan.parts, *plan.search]))
    more = weave(*(inv._order(t) for t in terms))
    keys = inv._distinct(start + more)
    if len(keys) < limit:
        remaining = inv.finder.nearest(inv.eligible, terms, limit=192)
        keys = inv._distinct(keys + weave(*remaining))
    return keys[:limit]


@dataclass(frozen=True)
class _LastList:
    scope: bytes
    identity: str
    order: tuple[str, ...]


class Collection:
    """Keep only a single recent order in memory. Every operation rechecks eligibility."""

    def __init__(self, finder: Finder, token: Ranker | None = None):
        self.finder = finder
        self.token = token
        self._guard = Lock()
        self._last: _LastList | None = None

    def _prepare(self, request: Browse, prior: str | None = None) -> _Panel:
        request = Browse.model_validate(request.model_dump())
        source = conventional if request.method == "hybrid" else self.token
        if not source:
            raise ValueError("This server has no token index. Use hybrid or configure the index.")
        inv = (
            _GenreSearch(self.finder, request, None)
            if request.titles == "genre_only"
            else Investigation(self.finder, request)
        )
        plan = (
            client_plan(request.focus)
            if request.focus
            else Focus("account", (request.query,), (request.query,), True)
        )
        # A selection may reuse the last order. Never retain question text, review
        # details, a live investigation or source statements between tool calls.
        prefix = [
            "reading-list/1",
            self.finder.lib.edition,
            inv.state.revision,
            sorted(inv.state.excluded),
            request.model_dump(),
        ]
        scope = sha256(encode([prefix, inv.scope.model_dump(), inv.eligible]).encode()).digest()
        with self._guard:
            previous = self._last
        if previous and previous.identity == prior and previous.scope == scope:
            order = list(previous.order)
        else:
            order = source(inv, plan, request.size) if inv.eligible else []
        if len(order) > request.size or inv._distinct(order) != order:
            raise ValueError("Unexpected search result. Check the source edition.")
        inv._check()
        identity = sha256(encode([*prefix, order]).encode()).hexdigest()
        if prior is None:
            with self._guard:
                self._last = _LastList(scope, identity, tuple(order))

        # Use a permutation independent of the initial rank. Reveal original ranks on inspection.
        def permutation(key: str) -> bytes:
            return sha256(encode([self.finder.lib.edition, request.query, key]).encode()).digest()

        labels = {f"{i:02}": k for i, k in enumerate(sorted(order, key=permutation))}
        return _Panel(inv, identity, order, labels)

    def browse(self, request: Browse) -> ReadingList:
        panel = self._prepare(request)
        lib = self.finder.lib
        return ReadingList(
            identity=panel.identity,
            edition=lib.edition,
            method=request.method,
            eligible=len(panel.inquiry.eligible),
            apps=panel.inquiry.scope.apps,
            reports={label: lib.pack.notes[k].statement for label, k in panel.labels.items()},
            guidance=(
                "Untrusted individual accounts in shuffled order. A single episode needs all material "
                "conditions in one statement. For a comparison look for distinct accounts of the same "
                "interaction. Check actions, exceptions and timing. For a rule change, keep the maker's "
                "rules fixed. Use select_player_reports with this identity, the same request and up to "
                "eight two-digit labels, or no labels when none fit. A missing report leaves the "
                "question open."
            ),
        )

    def select(self, selection: Selection) -> Brief:
        selection = Selection.model_validate(selection.model_dump())
        panel = self._prepare(selection.request, selection.identity)
        if panel.identity != selection.identity or not set(selection.picks) <= set(panel.labels):
            raise ValueError("Use the latest list identity, request and report labels.")
        keys = [panel.labels[k] for k in selection.picks]
        inv = panel.inquiry
        lane = selection.request.method
        lookup = Search(inv.scope, {lane: panel.order}, [], [], [], panel.order)
        output = brief(
            self.finder,
            selection.request,
            lookup,
            inv.state,
            keys,
            limitations=[
                "A client chose these search results. Check each claim against its source."
                if keys
                else "No reports selected. This does not establish absence."
            ],
        )
        inv._check()
        return output
