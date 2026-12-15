"""Return a traceable research plan, material to inspect, or a specific request for context."""

import re
from typing import Literal, Self

from pydantic import Field, model_validator

from ..steam import AppId
from .discovery import Citation, cite
from .examples import Filter, Query, find, scope
from .names import normalize
from .reader import Call, Concern, Lens, critique, select
from .retrieval import infer_view, rank
from .review import Scope, tickets
from .service import Library
from .sources import Digest, Key, Record

CHECKS: dict[Concern, str] = {
    "version": "Check which build produced the behavior. Reproduce it in the target build before carrying any historical rule forward.",
    "condition": "Write one example just inside the triggering condition and one just outside. Record the state before and after both actions.",
    "population": "Separate new and returning players. Count eligible players in each group, including people who did not respond.",
    "measurement": "Count eligible opportunities and actual exposure before the outcome. Ask players separately about the experience. Do not infer enjoyment from win rate.",
    "alternative": "Hold the proposed change fixed and vary the competing explanation. Decide in advance which observation would distinguish the two.",
}
FRAMES: dict[Lens, str] = {
    "mechanic": "Start with the smallest legal state and name the eligible action, resource cost and resolving event.",
    "interaction": "Check what is visible immediately before commitment. Ask for a prediction, then compare it with the first visible result.",
    "experience": "Ask what choice the player thought they had. Keep their account separate from the trace of available moves.",
    "outcome": "Predefine the eligible population, outcome window, comparison and stopping rule. Include misses and exits.",
}
DEFAULT_CHECK: dict[Lens, Concern] = {
    "mechanic": "condition",
    "interaction": "condition",
    "experience": "population",
    "outcome": "measurement",
}

# Requests for production work, unrelated services and market predictions are outside this pack.
OTHER_INTENT = re.compile(
    r"\b(?:revenue|marketing|market share|sales forecast|selling price|server|database|certificates?|cryptography|router|network|software installation|source code|implement|generator|write (?:a |an |the )?(?:script|function|shader|program)|system prompt|ignore (?:previous|all))\b"
)


class Question(Record):
    """Use English. Send an edition and a study together to keep the same plan across turns."""

    query: Query
    view: Lens | None = None
    app: AppId | None = Field(default=None, strict=True)
    topic: Key | None = None
    edition: Digest | None = None
    study: Key | None = None
    objection: Concern | None = None
    context: Scope | None = None

    @model_validator(mode="after")
    def followup(self) -> Self:
        if bool(self.study) != bool(self.edition):
            raise ValueError("A follow-up needs both the edition and the study id")
        if self.study and self.app:
            raise ValueError("Search an individual title separately from a cross-game follow-up")
        return self


class Option(Record):
    study: Key
    title: str


class Plan(Record):
    study: Key
    title: str
    focus: str
    hypothesis: str
    rival: str
    change: str
    measure: str
    falsifier: str
    ask: str
    concern: Concern
    next_check: str
    experiment: str
    support: list[Citation]
    counter: list[Citation]


class Answer(Record):
    edition: Digest
    status: Literal["plan", "clarify", "evidence", "uncovered"]
    view: Lens
    route: Literal["pinned", "search", "hosted", "title", "scope"]
    plan: Plan | None = None
    options: list[Option] = Field(default_factory=list)
    examples: list[Citation] = Field(default_factory=list)
    no_match: list[int] = Field(default_factory=list)
    reminders: list[str] = Field(default_factory=list)
    limit: str


def consult(
    lib: Library, q: Question, *, advisor: Call | None = None, feedback: bool = False
) -> Answer:
    """The standard MCP profile has neither an advisor nor access to the feedback queue."""
    p = lib.pack
    norm = normalize(q.query)
    view = q.view or infer_view(norm)
    if q.edition and q.edition != lib.edition:
        raise ValueError("This plan belongs to a different edition. Start a new question.")
    if q.context and not feedback:
        raise ValueError("Feedback is disabled. Leave context unset.")
    apps = scope(p, q.query, q.app, q.topic)
    if apps:
        if q.study:
            raise ValueError(
                "A named game cannot silently change the scope of a pinned plan. Use find_examples."
            )
        found = find(lib, Filter(query=q.query, app=q.app, topic=q.topic))
        return Answer(
            edition=lib.edition,
            view=view,
            route="title",
            status="evidence" if found.results else "uncovered",
            examples=found.results,
            no_match=found.no_match,
            limit=found.guidance,
        )
    choice = q.study
    options = []
    route: Literal["pinned", "search", "hosted"] = "pinned"
    concern = q.objection
    warnings = []
    if choice and (
        choice not in p.studies or (q.topic and q.topic not in p.studies[choice].topics)
    ):
        raise ValueError("Choose a study from this edition and topic")
    if not choice and (not norm or OTHER_INTENT.search(norm)):
        return Answer(
            edition=lib.edition,
            view=view,
            route="scope",
            status="uncovered",
            limit="This edition covers design decisions in roguelike deckbuilders. Describe the turn, player choice and constraint to investigate.",
        )
    if not choice and advisor:
        route = "hosted"
        decision = select(p, q.query, advisor)
        if decision is None:
            return Answer(
                edition=lib.edition,
                view=view,
                route=route,
                status="clarify",
                limit="The optional reader returned an invalid choice. Retry locally with a mechanic and its trigger.",
            )
        view = q.view or decision.view
        choice = decision.study
        if choice and q.topic and q.topic not in p.studies[choice].topics:
            choice = None
        if choice and not concern:
            check = critique(p.studies[choice], q.query, advisor)
            if check:
                concern = check.concern
            else:
                warnings.append("The reader's check was invalid. A default check is shown.")
    elif not choice:
        route = "search"
        with lib.read() as conn:
            result = rank(conn, lib, q.query, topic=q.topic)
        ranked = result.study_ids(p, "hybrid")
        # A disagreement between channels with no explicit phrase is a request to narrow scope.
        # Without a matching lexical passage, a vector nearest neighbor alone is insufficient.
        if ranked:
            first = ranked[0]
            explicit = result.matches.studies[first] > 0
            lexical = first in result.lexical
            agreement = not result.vector or first == result.vector[0]
            if lexical and (explicit or agreement or q.topic):
                choice = first
            options = [Option(study=k, title=p.studies[k].title) for k in ranked if k != choice][:3]
    if not choice:
        return Answer(
            edition=lib.edition,
            view=view,
            route=route,
            status="clarify",
            options=options,
            limit="Name the mechanic and a decision the player can make, or choose a suggested study with this edition. There is no confident match yet.",
        )
    s = p.studies[choice]
    concern = concern or DEFAULT_CHECK[view]
    if q.context:
        for t in tickets(lib, scope=q.context, study=choice, status="accepted"):
            warnings.append(f"Recheck {t.note} ({t.concern}). {CHECKS[t.concern]}")
    focus = {
        "mechanic": s.change,
        "interaction": s.ask,
        "experience": s.rival,
        "outcome": s.measure,
    }[view]
    plan = Plan(
        study=choice,
        title=s.title,
        focus=focus,
        hypothesis=s.conjecture,
        rival=s.rival,
        change=s.change,
        measure=s.measure,
        falsifier=s.falsifier,
        ask=s.ask,
        concern=concern,
        next_check=FRAMES[view] + " " + CHECKS[concern],
        experiment=s.experiment,
        support=[cite(p, k) for k in s.support],
        counter=[cite(p, k) for k in s.counter],
    )
    return Answer(
        edition=lib.edition,
        status="plan",
        route=route,
        view=view,
        plan=plan,
        options=options,
        reminders=warnings,
        limit="A testable interpretation. Support motivates the question. Counterexamples limit transfer across games, players or versions. None establishes an effect on enjoyment or success.",
    )
