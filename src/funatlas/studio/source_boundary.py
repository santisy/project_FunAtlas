"""Bind public answers to what a maker can inspect. No model is asked to certify itself."""

from typing import Literal

from .channel_search import InspectionRequest
from .design_evidence import provenance
from .discovery import cite, describe
from .engine import Advice
from .gaps import missing
from .pack import Pack
from .sources import Record


class CitationCheck(Record):
    state: Literal["attached", "no_citation", "empty_selection"]
    inspect_evidence: InspectionRequest | None
    guidance: str


def enforce[T: Advice](pack: Pack, result: T) -> tuple[T, CitationCheck | None]:
    """Validate identity and scope. A matching record cannot certify an interpretation."""
    ground = result.grounding
    if not ground or ground.intent != "source":
        return result, None
    keys = [r.key for r in result.references]
    if (
        len(keys) != len(set(keys))
        or not set(keys) <= set(result.retrieved)
        or [s.key for s in result.sources] != keys
        or [s.key for s in ground.origins] != keys
    ):
        raise ValueError("Source was never presented or has inconsistent citations")
    rows = describe(pack, result.edition, result.retrieved).records
    checked = provenance(pack, ground.scope, rows, keys, ground.intent)
    if checked != ground.model_copy(update={"project": None}):
        raise ValueError("Active record provenance does not match")
    if keys:
        for ref, source in zip(result.references, result.sources, strict=True):
            if cite(pack, source.key) != source or source.statement != ref.excerpt:
                raise ValueError("Cited statement does not match the edition")
        return result, CitationCheck(
            state="attached",
            inspect_evidence=InspectionRequest(edition=result.edition, keys=keys),
            guidance=(
                "The keys, source text and scope match the supplied records. The answer is a "
                "model interpretation. Check each condition and outcome against the same "
                "account before using it as evidence."
            ),
        )
    # A model can still assert facts inside 'insufficient' or even a clarifying question.
    # Never pass prose from that draft on as an observation or save it as the prior answer.
    question: str | None
    if rows:
        answer = (
            "I could not support the requested detail with a citation from this search. "
            "The attached inspection request opens possible leads only."
        )
        question = "Which action, timing or comparison matters most to your decision?"
    elif not any(
        (
            ground.scope.conflict,
            ground.scope.apps,
            ground.scope.catalog_only,
            ground.scope.unresolved,
        )
    ):
        answer = "I could not verify the requested detail in the records selected by this search."
        question = "Which interaction or game should I look for next?"
    else:
        msg = missing(pack, dict(scope=ground.scope.model_dump(), turn=result.turn))
        answer, question = msg.answer, msg.question
    result = result.model_copy(
        update=dict(
            status="insufficient",
            answer=answer,
            question=question,
            revision="This turn still needs a supporting record." if result.turn > 1 else None,
            source_correction=None,
            experiment=None,
            mechanism=None,
            contrast=None,
            memory="The requested detail still needs a supporting record.",
        )
    )
    return result, CitationCheck(
        state="no_citation" if rows else "empty_selection",
        inspect_evidence=InspectionRequest(edition=result.edition, keys=result.retrieved[:8])
        if rows
        else None,
        guidance="No cited record supports an answer on this turn. This does not establish absence elsewhere.",
    )
