"""Local review of a maker's draft. A reported observation can challenge an assumption."""

from hashlib import sha256
from typing import Annotated, Literal, Self

from mcp.server import MCPServer
from mcp.server.mcpserver import Context
from mcp.server.mcpserver.exceptions import ToolError
from pydantic import Field, StringConstraints, model_validator

from . import gateway
from .engine import Prior, encode
from .evidence_brief import Brief, brief
from .evidence_search import Finder, Question, Search, constraints, independent
from .examples import Query
from .mcp import READ
from .names import normalize
from .notices import notice
from .revision_types import ReviewState, snapshot
from .sources import Digest, Key, Record
from .statement_search import weave

Text = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, min_length=2, max_length=1000, pattern=r"^[^\x00-\x1f\x7f]+$"
    ),
]
STALE = "The proposal, project or evidence changed. Run challenge_design again."


class Draft(Record):
    proposal: Text
    test: Text


class Critique(Record):
    """Commit to a fixed rule and a behavioral prediction before searching."""

    rule: Query
    prediction: Query
    risk: Query
    check: Query
    behavior_query: Query
    risk_query: Query

    @model_validator(mode="after")
    def two_queries(self) -> Self:
        terms = [normalize(t) or t.casefold() for t in (self.behavior_query, self.risk_query)]
        if terms[0] == terms[1] or any(not any(ch.isalnum() for ch in v) for v in terms):
            raise ValueError("State two distinct experiences in player language.")
        return self


class Review(Question):
    draft: Draft
    critique: Critique


class Challenge(Record):
    identity: Digest
    behavior: list[Key]
    risk: list[Key]
    evidence: Brief
    instructions: str


class Revision(Record):
    identity: Digest
    action: Literal["keep", "change_test", "revise"]
    final: Draft
    evidence: list[Key] = Field(default_factory=list, max_length=2)
    connection: Text | None = None
    rationale: Text

    @model_validator(mode="after")
    def linked(self) -> Self:
        if bool(self.evidence) != bool(self.connection) or len(set(self.evidence)) != len(
            self.evidence
        ):
            raise ValueError("Give a connection only for distinct cited observations.")
        return self


class Decision(Record):
    """A client-owned proposal and test. Valid citations cannot certify its explanation."""

    identity: Digest
    parent: Digest
    rule: Query
    prediction: Query
    risk: Query
    check: Query
    before: Draft
    result: Revision
    references: Brief
    guidance: str


def gather(finder: Finder, request: Review) -> tuple[Challenge, Search, ReviewState]:
    state = snapshot(finder.lib)
    p = finder.lib.pack
    scope = constraints(p, request)
    eligible = finder.eligible(scope, state)
    texts = [request.critique.behavior_query, request.critique.risk_query]
    close = finder.nearest(eligible, texts)
    lanes = {}
    groups = []
    for label, text, near in zip(("behavior", "risk"), texts, close, strict=True):
        # Only the original request sets scope. Probe text cannot add or remove games.
        lexical = finder.lib.statements.search([text], scope, state)
        passage = finder.passage(scope, state, text)
        lanes.update(
            {label + "_statement": near, label + "_words": lexical, label + "_context": passage}
        )
        groups.append(independent(p, weave(near, lexical, passage)))
    # One account gets one slot even if it occurs in both roles. Shared hits stay visible.
    pool = independent(p, weave(*groups))
    result = Search(
        scope=scope,
        lanes=lanes,
        contextual=groups[0],
        complementary=groups[1],
        viewpoints=[],
        pool=pool,
    )
    keys = pool[:8]
    roles = [[k for k in keys if k in group[:8]] for group in groups]
    limits = [
        "A search label describes the query. It does not establish a player's stance or outcome."
    ]
    if not keys:
        limits.append("No result in this scope. Assess the rules and identify what needs testing.")
    page = brief(finder, request, result, state, keys, limitations=limits)
    identity = sha256(encode(["design-review/1", page.identity, roles]).encode()).hexdigest()
    return (
        Challenge(
            identity=identity,
            behavior=roles[0],
            risk=roles[1],
            evidence=page,
            instructions="Inspect candidates before changing your draft. Keep the fixed rule. Identify a possible failure, the voluntary action and a comparable opportunity to observe it. Use resolve_design_review with the same request to check references. Keeping the draft is valid. No project fact is written.",
        ),
        result,
        state,
    )


def resolve(finder: Finder, request: Review, revision: Revision) -> Decision:
    panel, result, state = gather(finder, request)
    if panel.identity != revision.identity:
        raise ValueError(STALE)
    allowed = {r.key for r in panel.evidence.observations}
    if not set(revision.evidence) <= allowed:
        raise ValueError("Reference outside this review.")
    before = request.draft
    action = (
        "revise"
        if before.proposal != revision.final.proposal
        else ("change_test" if before.test != revision.final.test else "keep")
    )
    if revision.action != action:
        raise ValueError("Decision does not match the supplied edit.")
    refs = brief(finder, request, result, state, revision.evidence)
    c = request.critique
    identity = sha256(
        encode([panel.identity, revision.model_dump(), refs.identity]).encode()
    ).hexdigest()
    return Decision(
        identity=identity,
        parent=panel.identity,
        rule=c.rule,
        prediction=c.prediction,
        risk=c.risk,
        check=c.check,
        before=before,
        result=revision,
        references=refs,
        guidance="The maker supplied the prediction, risks, connection, rationale and final test. Only the source references and text changes were checked. Verify feasibility in the game. No estimate of enjoyment or causal effect.",
    )


def register(service: MCPServer[list[Prior]], finder: Finder) -> None:
    @service.tool(annotations=READ)
    def challenge_design(ctx: Context[list[Prior]], request: Review) -> Challenge:
        """Review a draft before editing. Give query, draft (proposal, test), and critique (rule, prediction, risk, check, behavior_query, risk_query). Use two short player experiences as search text. Reads up to eight local reports. Draft and critique stay local. The original query, genre, app and channel bind scope."""
        gateway._check_arguments(ctx, {"request"})
        try:
            return gather(finder, request)[0]
        except ValueError as exc:
            raise ToolError(notice(exc)) from None

    @service.tool(annotations=READ)
    def resolve_design_review(
        ctx: Context[list[Prior]], request: Review, revision: Revision
    ) -> Decision:
        """Return a client-owned review record. Repeat request and supply revision with identity, action (keep, change_test or revise), final proposal and test, and rationale. Optionally cite up to two evidence keys with their connection. No provider, persistence or automatic adoption."""
        gateway._check_arguments(ctx, {"request", "revision"})
        try:
            return resolve(finder, request, revision)
        except ValueError as exc:
            raise ToolError(
                STALE
                if str(exc) == STALE
                else "Check the review identity, selected reports and description of what changed."
            ) from None
