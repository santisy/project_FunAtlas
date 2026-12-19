"""One maker conversation. Never infer approval or a game rule from an analogy."""

from __future__ import annotations

import secrets
from dataclasses import dataclass
from time import perf_counter
from typing import Any, Literal

from pydantic import Field

from funatlas.studio import revisions
from funatlas.studio.revision_types import ReviewState
from funatlas.studio.sources import Digest, Key, Record
from funatlas.studio.statement_search import expression

from . import advice, precedent
from .journal import Decision, Journal
from .report import compact
from .search import Query, Scope, Search, Selection, Text


class Ask(Record):
    question: Text
    search_terms: Text | None = None
    scope: Scope | None = None
    previous: Digest | None = None
    limit: int = Field(default=4, ge=1, le=8, strict=True)
    send_to_flash: bool = Field(default=False, strict=True)
    purpose: precedent.Purpose = "change"


class Challenge(Record):
    turn: Digest
    key: Key
    category: Literal["scope", "source", "outdated", "conflict"]
    observation: str = Field(min_length=8, max_length=500)


@dataclass(frozen=True)
class Turn:
    context: str
    cursor: str | None
    request: Ask
    query: Query
    hit: Selection


@dataclass(frozen=True)
class Context:
    stamp: str
    cursor: str | None
    reviews: ReviewState
    blocked: frozenset[str]
    brief: dict[str, Any] | None
    trial: dict[str, Any] | None


class Conversation:
    """Owned by a single local stdio client. Callers must serialize operations."""

    def __init__(
        self, search: Search, *, journal: Journal | None = None, writer: advice.Call | None = None
    ):
        self.search = search
        self.journal = journal
        self.writer = writer
        self.session_id = secrets.token_hex(16)
        self.turns: dict[str, Turn] = {}
        self.disputed: set[str] = set()
        self.runtime: str | None = None
        self.build_epoch = 0
        self.browser: dict[str, Any] | None = None

    @property
    def project(self) -> Journal:
        if not self.journal:
            raise ValueError("Choose a project at launch to retain local history.")
        return self.journal

    def context(self) -> Context:
        state = self.journal.state() if self.journal else None
        reviews = self.journal.project() if self.journal else ReviewState()
        blocked = self.disputed.union(reviews.excluded)
        cursor = state.cursor if state else None
        stamp = revisions.code(
            [
                self.session_id,
                self.search.k.revision,
                [state.scope, state.review_events] if state else None,
                reviews.revision,
                sorted(blocked),
                self.runtime,
                self.build_epoch,
                self.browser.get("report") if self.browser else None,
            ]
        )
        return Context(
            stamp,
            cursor,
            reviews,
            frozenset(blocked),
            state.brief if state else None,
            state.last_trial if state else self.browser,
        )

    def turn(self, ident: str) -> Turn:
        if ident not in self.turns:
            raise ValueError("Use a recent turn from this client session.")
        return self.turns[ident]

    def inspect(self, key: str, receipt: str | None = None) -> dict[str, Any]:
        context = self.context()
        if key in context.blocked:
            raise ValueError("This source is excluded or disputed. Ask again for alternatives.")
        data = self.search.k.inspect(key, receipt)
        data["project_observations"] = [r.text for r in context.reviews.shared(key)]
        data["connections"] = [
            e.model_dump()
            for e in self.search.k.neighbors.get(key, [])
            if e.other(key) not in context.blocked
        ]
        return data

    def consult(self, request: Ask) -> dict[str, Any]:
        start = perf_counter()
        if request.send_to_flash and self.writer is None:
            raise ValueError("Hosted writing is disabled at launch. Use local references.")
        prior = self.turn(request.previous) if request.previous else None
        ctx = self.context()
        changed = bool(prior and prior.context != ctx.stamp)
        # Only an explicit continuation inherits scope. Supplying {} deliberately clears it.
        scope = (
            request.scope if request.scope is not None else prior.hit.scope if prior else Scope()
        )
        terms = request.search_terms or request.question
        query = Query(text=terms, scope=scope, limit=request.limit)
        hit = self.search.run(
            query,
            blocked=ctx.blocked,
            public=request.send_to_flash,
            subject=request.question,
            inherited=prior is not None and request.scope is None,
        )
        # A short follow-up may have no words shared with any note. Carry the earlier
        # search forward only on a current turn and never across a new scope.
        carried = False
        if (
            prior
            and not changed
            and not hit.keys
            and hit.eligible
            and request.scope is None
            and not request.search_terms
            and request.question.isascii()
            and not expression([request.question])
            and hit.scope == prior.hit.scope
        ):
            old = Query(text=prior.query.text, scope=scope, limit=request.limit)
            fresh = self.search.run(old, blocked=ctx.blocked, public=request.send_to_flash)
            if fresh.keys:
                hit, query, carried = fresh, old, True
        data = self.search.render(hit)
        for row in data["references"]:
            key = row["key"]
            note = self.search.k.pack.notes[key]
            if note.experience:
                row["reported_experience"] = note.experience.model_dump(exclude_none=True)
            if labels := ctx.reviews.shared(key):
                row["project_observations"] = [r.text for r in labels]
        elapsed = round((perf_counter() - start) * 1000, 2)
        writing = None
        if request.send_to_flash and self.writer:
            if hit.keys:
                draft = precedent.consult if request.purpose == "precedent" else advice.consult
                writing = draft(self.writer, self.search, request.question, hit.keys)
            else:
                writing = {"status": "no request sent", "reason": hit.issue}
        proposals = self.journal.history(limit=3)["maker_proposals"] if self.journal else []
        end = self.context()
        if ctx.stamp != end.stamp or ctx.cursor != end.cursor:
            raise ValueError("Project state changed during consultation. Ask again.")
        ident = revisions.code([ctx.stamp, request.model_dump(), hit.keys, writing])
        self.turns[ident] = Turn(ctx.stamp, ctx.cursor, request, query, hit)
        if len(self.turns) > 64:
            self.turns.pop(next(iter(self.turns)))
        prior_keys = set(prior.hit.keys) if prior else set()
        return {
            "turn": ident,
            "edition": self.search.k.revision,
            "question": request.question,
            "purpose": request.purpose,
            "previous": request.previous,
            "earlier_context_changed": changed,
            "carried_search": carried,
            "search_terms": query.text,
            "new_keys": [k for k in hit.keys if k not in prior_keys],
            "dropped_keys": sorted(prior_keys.difference(hit.keys)),
            "project_rules": ctx.brief,
            "prior_maker_proposals": proposals,
            "project_revision": ctx.cursor,
            "current_playtest": compact(ctx.trial) if ctx.trial else None,
            **data,
            "writer": writing,
            "search_ms": elapsed,
            "next_step": (
                precedent.GUIDE
                if hit.keys and request.purpose == "precedent"
                else "Use these as possible analogies. Keep the fixed rules. Check each limit, give a competing explanation and name the observation that would change your recommendation."
                if hit.keys
                else "Ask for a player action, trigger or constraint. A missing match cannot establish that a mechanic fails."
            ),
        }

    def challenge(self, item: Challenge) -> dict[str, Any]:
        turn = self.turn(item.turn)
        if item.key not in turn.hit.keys or self.context().stamp != turn.context:
            raise ValueError("Challenge a reference in a current turn.")
        request = revisions.Submission(
            evidence=item.key, category=item.category, observation=item.observation
        )
        ticket = self.journal.project.submit(request) if self.journal else None
        self.disputed.add(item.key)
        revised = self.consult(
            Ask(
                question=turn.request.question,
                search_terms=turn.query.text,
                scope=turn.hit.scope,
                limit=turn.request.limit,
                previous=item.turn,
                purpose=turn.request.purpose,
            )
        )
        return {
            "withdrawn_in_session": item.key,
            "review": ticket.model_dump() if ticket else None,
            "impact": "Reconsider conclusions that used this note. The dispute does not correct the public record. No automatic hosted call was made.",
            "reconsider": revised,
        }

    def remember(self, turn_id: str, edit: Decision) -> dict[str, Any]:
        prior = self.turn(turn_id)
        ctx = self.context()
        if ctx.stamp != prior.context or not set(edit.references) <= set(prior.hit.keys):
            raise ValueError("Use current references from a single consultation.")
        if prior.cursor is None:
            raise ValueError("Choose a project at launch to retain local history.")
        return self.project.decide(
            edit, prior.cursor, question=prior.request.question, turn=turn_id
        )
