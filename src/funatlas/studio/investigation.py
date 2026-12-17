"""Split a player's question, judge coverage, then read a second window under the original scope."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Literal

from ..flash import Completion
from . import investigation_prompts as prompt
from .design_evidence import Scope
from .evidence_search import Finder, Question, constraints, independent
from .handbook_search import Shelf, combine
from .revision_types import ReviewState, snapshot
from .statement_search import weave

Route = Literal["hybrid", "follow", "pages", "views"]
ROUTES: tuple[Route, ...] = ("hybrid", "follow", "pages", "views")


@dataclass(frozen=True)
class Supplement:
    method: Route
    queries: tuple[str, ...]
    keys: tuple[str, ...]
    visited: tuple[int, ...]
    linked: tuple[int, ...]
    hints: dict[str, dict[str, str]]


@dataclass(frozen=True)
class Result:
    first: tuple[str, ...]
    additional: Supplement
    retained: tuple[str, ...]
    picked: tuple[str, ...]
    keys: tuple[str, ...]
    failed: tuple[str, ...]


class Investigation:
    """One attempt has no access to any other task, reference answer or target set."""

    def __init__(self, finder: Finder, question: Question, shelf: Shelf | None = None):
        if shelf and finder is not shelf.finder:
            raise ValueError("Different handbook edition")
        self.finder = finder
        self.shelf = shelf
        self.question = question
        self.state: ReviewState = snapshot(finder.lib)
        self.scope: Scope = constraints(finder.lib.pack, question)
        self.eligible = finder.eligible(self.scope, self.state)
        self.permitted = set(self.eligible)
        self.visible = shelf.visible(self.eligible) if shelf else []
        self._cache: dict[str, list[str]] = {}

    def _check(self) -> None:
        if snapshot(self.finder.lib) != self.state:
            raise ValueError("Project exclusions changed. Reopen this investigation.")

    def _distinct(self, keys: Sequence[str], prior: Sequence[str] = ()) -> list[str]:
        if any(self.finder.index[k] not in self.permitted for k in (*keys, *prior)):
            raise ValueError("Source outside the original scope")
        return independent(self.finder.lib.pack, keys, excluding=prior)

    def _order(self, term: str) -> list[str]:
        if term not in self._cache:
            rich = self.finder.passage(self.scope, self.state, term)
            simple = self.finder.nearest(self.eligible, [term])[0]
            words = self.finder.lib.statements.search([term], self.scope, self.state, limit=40)
            self._cache[term] = self._distinct(combine(rich, simple, words))
        return self._cache[term]

    def open(self, plan: prompt.Focus) -> tuple[str, ...]:
        self._check()
        return tuple(self._distinct(weave(*(self._order(t) for t in plan.parts)))[: prompt.WINDOW])

    def read_request(self, plan: prompt.Focus, first: tuple[str, ...]) -> dict[str, Any]:
        self._check()
        if not first or first != self.open(plan):
            raise ValueError("Invalid first window")
        return prompt.inspection(self.finder.lib.pack, self.question, plan, first)

    def supplement(
        self, method: Route, plan: prompt.Focus, first: tuple[str, ...], reading: prompt.Reading
    ) -> Supplement:
        if method not in ROUTES or first != self.open(plan):
            raise ValueError("Unexpected search or prior window")
        use_pages = method in ("pages", "views")
        views = method == "views"
        if use_pages and self.shelf is None:
            raise ValueError("This route requires a validated handbook")
        # In the static control, the second query is fixed before reading. Only its selection
        # reads the four retained reports, like every other arm.
        queries = plan.search if method == "hybrid" or not reading.next else reading.next
        retained = [first[j] for j in reading.keep]
        visited: list[int] = []
        linked: list[int] = []
        branches = []
        for q in queries:
            raw = self._order(q)
            direct = self._distinct(raw, first)
            if use_pages and self.shelf:
                route = self.shelf.route(self.visible, q, raw, first, retained, opinions=views)
                visited.extend(route.visited)
                linked.extend(route.linked)
                branches.append(weave(direct, route.keys))
            else:
                branches.append(direct)
        order = weave(*branches)
        if len(order) < prompt.WINDOW * 2:
            order.extend(weave(*(self._order(t) for t in plan.parts)))
        keys = tuple(self._distinct(order, first)[: prompt.WINDOW])
        hints = (
            self.shelf.hints(self.visible, keys, opinions=views) if self.shelf and use_pages else {}
        )
        return Supplement(
            method,
            tuple(queries),
            keys,
            tuple(dict.fromkeys(visited)),
            tuple(dict.fromkeys(linked)),
            hints,
        )

    def choose_request(
        self, plan: prompt.Focus, first: tuple[str, ...], reading: prompt.Reading, sub: Supplement
    ) -> dict[str, Any]:
        self._check()
        if first != self.open(plan) or list(sub.keys) != self._distinct(sub.keys, first):
            raise ValueError("Invalid candidate window")
        return prompt.selection(
            self.finder.lib.pack,
            self.question,
            plan,
            [first[j] for j in reading.keep],
            sub.keys,
            sub.hints,
        )

    def result(
        self,
        plan: prompt.Focus,
        first: tuple[str, ...],
        reading: prompt.Reading,
        sub: Supplement,
        reply: Completion | None,
    ) -> Result:
        self._check()
        if first != self.open(plan) or list(sub.keys) != self._distinct(sub.keys, first):
            raise ValueError("Candidate window changed")
        picks = prompt.select(reply, prompt.codes(self.question, sub.keys)) if reply else None
        kept = tuple(first[j] for j in reading.keep)
        picked = tuple(sub.keys[j] for j in picks or ())
        # Selection may abstain. Open unused slots to original statements, never generated claims.
        keys = tuple(self._distinct(weave(kept, picked) + weave(first, sub.keys))[: prompt.SEATS])
        failures = tuple(
            name
            for name, valid in (
                ("plan", plan.valid),
                ("read", reading.valid),
                ("select", picks is not None or not sub.keys),
            )
            if not valid
        )
        return Result(first, sub, kept, picked, keys, failures)
