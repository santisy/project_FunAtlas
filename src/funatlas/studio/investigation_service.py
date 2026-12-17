"""Opt-in two-pass evidence search for a game maker. Plans never become observations."""

from __future__ import annotations

from typing import Annotated, Any, Literal, Self

from pydantic import Field, StringConstraints, model_validator

from ..flash import MODEL, Completion, request_digest
from . import investigation_prompts as prompts
from .billing import FINGERPRINT
from .design_evidence import Scope, channels_for
from .engine import Call, Receipt
from .evidence_brief import Brief, brief
from .evidence_search import Finder, Question, Search
from .examples import Query
from .handbook_search import Shelf
from .investigation import ROUTES, Investigation, Route
from .revision_types import snapshot
from .sources import Digest, Record

SearchText = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, min_length=2, max_length=180, pattern=r"^[^\x00-\x1f\x7f]+$"
    ),
]


class Need(Record):
    clause: Query
    alternate: SearchText


class Focus(Record):
    mode: prompts.Decomposition
    needs: list[Need] = Field(min_length=1, max_length=2)

    @model_validator(mode="after")
    def count(self) -> Self:
        if (self.mode == "account") != (len(self.needs) == 1):
            raise ValueError("Use one complete account or two distinct evidence needs.")
        return self


class Request(Question):
    focus: Focus | None = None
    titles: Literal["infer", "genre_only"] = "infer"

    @model_validator(mode="after")
    def literal(self) -> Self:
        if not any(c.isalnum() for c in self.query):
            raise ValueError("No playable interaction or experience supplied.")
        if self.titles == "genre_only" and (not self.genre or self.app is not None):
            raise ValueError("Genre-only search requires a genre and cannot discard a pinned game.")
        if self.focus:
            for need in self.focus.needs:
                if need.clause not in self.query or not all(
                    any(c.isalnum() for c in s) for s in (need.clause, need.alternate)
                ):
                    raise ValueError("Copy each clause from the original question.")
        return self


class _GenreSearch(Investigation):
    """A game maker can explicitly request a genre irrespective of words shared with titles."""

    def __init__(self, finder: Finder, question: Request, shelf: Shelf | None) -> None:
        if question.titles != "genre_only" or not question.genre or question.app is not None:
            raise ValueError("No explicit genre-only request.")
        if shelf and finder is not shelf.finder:
            raise ValueError("Different handbook edition")
        self.finder = finder
        self.shelf = shelf
        self.question = question
        self.state = snapshot(finder.lib)
        self.scope = Scope(
            apps=[],
            genres=[question.genre],
            channels=channels_for([question.channel]),
            excluded_pins=[],
            unresolved=[],
        )
        self.eligible = finder.eligible(self.scope, self.state)
        self.permitted = set(self.eligible)
        self.visible = shelf.visible(self.eligible) if shelf else []
        self._cache = {}


class Report(Record):
    route: Literal["literal", "hybrid", "follow", "pages", "views"]
    planned_by: Literal["client", "provider", "literal"]
    mode: prompts.Decomposition
    clauses: list[str]
    second_search: list[str]
    first_read: Literal["not_run", "complete", "partial", "missing", "error"]
    pages_visited: int
    handbook: Digest | None
    titles: Literal["infer", "genre_only"]
    eligible: int
    evidence: Brief
    instructions: str


class _Reader:
    """The service controls the provider. No credential or file path is accepted from a client."""

    def __init__(self, call: Call) -> None:
        self.call = call
        self.receipts: list[Receipt] = []

    def request(self, step: str, body: dict[str, Any]) -> Completion:
        expected = request_digest(body)
        reply = self.call("investigate-" + step, body)
        if (
            reply.input_sha256 != expected
            or reply.model != MODEL
            or reply.fingerprint != FINGERPRINT
            or reply.finish != "stop"
        ):
            raise RuntimeError("Cannot verify the response to this evidence request.")
        u = reply.usage
        self.receipts.append(
            Receipt(
                stage=step,
                model=reply.model,
                fingerprint=reply.fingerprint,
                input_sha256=expected,
                prompt_tokens=u.prompt_tokens,
                completion_tokens=u.completion_tokens,
                cache_hits=u.prompt_cache_hit_tokens,
                ms=reply.ms,
            )
        )
        return reply


def client_plan(spec: Focus) -> prompts.Focus:
    # The same interaction may legitimately be the subject of two distinct viewpoints.
    return prompts.Focus(
        spec.mode,
        tuple(dict.fromkeys(s.clause for s in spec.needs)),
        tuple(dict.fromkeys(s.alternate for s in spec.needs)),
        True,
    )


def investigate(
    finder: Finder,
    question: Request,
    *,
    call: Call | None = None,
    route: Route = "hybrid",
    shelf: Shelf | None = None,
) -> Report:
    """With no provider the caller's clauses go directly to local search. No implied API calls."""
    if route not in ROUTES:
        raise ValueError("Unsupported research method.")
    pages = route in ("pages", "views")
    if pages and (shelf is None or call is None):
        raise ValueError("This route needs a verified handbook and a reader.")
    if route != "hybrid" and not call:
        raise ValueError("This route needs a second reading.")
    active = shelf if pages else None
    inv = (
        _GenreSearch(finder, question, active)
        if question.titles == "genre_only"
        else Investigation(finder, question, active)
    )
    reader = _Reader(call) if call else None
    planner: Literal["client", "provider", "literal"]
    if question.focus:
        planner = "client"
        plan = client_plan(question.focus)
    elif reader and inv.eligible:
        planner = "provider"
        plan = prompts.focus(question, reader.request("plan", prompts.initial(question)))
    else:
        planner = "literal"
        plan = prompts.Focus("account", (question.query,), (question.query,), True)
    if snapshot(finder.lib) != inv.state:
        raise ValueError("The project changed while planning. Start a new search.")
    first = inv.open(plan) if inv.eligible else ()
    lanes = {"first": list(first)}
    supplement: list[str] = []
    visited = 0
    problems = []
    extra: list[str] = []
    status: Literal["not_run", "complete", "partial", "missing", "error"] = "not_run"
    inspected = 0
    if reader and first:
        accepted = reader.request("read", inv.read_request(plan, first))
        read = prompts.inspect(accepted, prompts.codes(question, first))
        status = read.status
        second = inv.supplement(route, plan, first, read)
        lanes["second"] = list(second.keys)
        extra = list(second.queries)
        visited = len(second.visited)
        selection = (
            reader.request("select", inv.choose_request(plan, first, read, second))
            if second.keys
            else None
        )
        result = inv.result(plan, first, read, second, selection)
        keys = list(result.keys)
        supplement = [k for k in keys if k in second.keys]
        inspected = len(first) + len(second.keys)
        problems += [
            f"The {stage} response was invalid. A fallback was used." for stage in result.failed
        ]
        if not result.picked and not result.retained:
            problems.append("The reader chose no accounts. Inspect these search hits before use.")
    else:
        keys = list(first[: prompts.SEATS])
        if not keys:
            problems.append(
                "No eligible results for this scope. Review the filters or try other words."
            )
        else:
            problems.append("The caller must check these search results against the question.")
    search = Search(inv.scope, lanes, [], [], [], list(first) + lanes.get("second", []))
    report = brief(
        finder,
        question,
        search,
        inv.state,
        keys,
        inspected=inspected,
        supplement=supplement,
        receipts=reader.receipts if reader else [],
        limitations=problems,
    )
    if snapshot(finder.lib) != inv.state:
        raise ValueError("The project changed while reading. Start a new search.")
    return Report(
        route=route if reader else "literal",
        planned_by=planner,
        mode=plan.mode,
        clauses=list(plan.parts),
        second_search=extra,
        first_read=status,
        pages_visited=visited,
        handbook=shelf.revision if pages and shelf else None,
        titles=question.titles,
        eligible=len(inv.eligible),
        evidence=report,
        instructions=(
            "Read the observations in full. The search phrases, rank and first-pass assessment are "
            "fallible search aids. Keep project rules separate. Name the best supported example, "
            "the missing detail or competing account, and a check that could change your decision. "
            "Do not present a suggested test as an observed result."
        ),
    )
