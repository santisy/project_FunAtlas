"""Rebuild both evidence windows for the optional source search, without a database."""

from funatlas.studio.design_dialogue import offer, writer_input
from funatlas.studio.design_evidence import channels_for
from funatlas.studio.discovery import describe
from funatlas.studio.source_review import constrained, may_refine, refinement_input

from .host import verify


def window(pack, result, scope, keys, context):
    rows = describe(pack, result.edition, keys).records
    verify(len(rows) == len(keys) == len(set(keys)) <= 10, "Bad source window")
    for row in rows:
        verify(not scope.apps or row.app in scope.apps, "Different reference game")
        verify(not scope.channels or row.source in scope.channels, "Different reference source")
        verify(not scope.genres or pack.genres.get(row.app) in scope.genres, "Different genre")
    verify(offer(pack, rows, context) == rows, "Supplementary evidence exceeds budget")


def verify_review(pack, request, history, result, records, validate, *, same_game=False):
    """Bind public requests, selected sources, discarded search windows and prompt hashes.

    The digests attest to model inputs. They do not attest to unpublished drafts or rankings.
    """
    trace = result.source_review
    scope = trace.original_scope
    verify(may_refine(request, scope, pack), "Ineligible source review")
    verify(trace.original_keys or (not request.channel and scope.channels), "Empty open search")
    if request.app:
        verify(scope.apps == [request.app], "Original game mismatch")
    if request.genre:
        verify(scope.genres == [request.genre], "Original genre mismatch")
    if request.channel:
        verify(scope.channels == channels_for([request.channel]), "Original source mismatch")
    verify(
        len(trace.original_citations) == len(set(trace.original_citations)) <= 3
        and set(trace.original_citations) <= set(trace.original_keys),
        "Unbound original citation",
    )
    initial = writer_input(request, history, "source", result.context, scope, result.calculation)
    window(pack, result, scope, trace.original_keys, initial)
    queue = list(records)

    def take(stage):
        rows = []
        while queue and queue[0]["stage"] == stage:
            rows.append(queue.pop(0))
        return rows

    validate(take("answer"), "answer", initial, factual=bool(trace.original_keys))
    refinements = take("refine")
    validate(refinements, "refine", refinement_input(initial, request))
    new = set(trace.next_keys).difference(trace.original_keys)
    if trace.query is None:
        verify(not (trace.next_scope or trace.channel or trace.next_keys), "Unexpected second pool")
        verify(
            trace.outcome == "no_search"
            or (trace.outcome == "unavailable" and len(refinements) == 2),
            "Missing follow-up search",
        )
    else:
        scope2 = constrained(scope, request, trace.channel, same_game=same_game)
        verify(trace.next_scope == scope2, "Changed source filter")
        second = {**initial, "prior": list(initial["prior"]), "scope": scope2.model_dump()}
        window(pack, result, scope2, trace.next_keys, second)
        if new:
            writing = take("answer")
            validate(writing, "answer", second, factual=True)
            verify(
                trace.outcome in {"new_citation", "partial", "still_missing"}
                or (trace.outcome == "unavailable" and len(writing) == 2),
                "Unexplained additional draft",
            )
        else:
            verify(trace.outcome == "no_new_records", "Unexpected retry with no new evidence")
    verify(not queue, "Unexpected source review receipt")
    selected = [r.key for r in result.references]
    if trace.outcome in {"new_citation", "partial"}:
        verify(new.intersection(selected), "No new citation")
        verify(
            (trace.outcome == "new_citation" and result.status == "explanation")
            or (
                trace.outcome == "partial"
                and result.status == "insufficient"
                and not trace.original_citations
            ),
            "Wrong replacement status",
        )
        verify(
            result.grounding.scope == trace.next_scope
            and result.retrieved == trace.next_keys
            and result.searches == [" ".join(trace.query.split())[:600].strip()],
            "Answer did not use the second window",
        )
    else:
        verify(
            result.status == "insufficient"
            and result.grounding.scope == scope
            and result.retrieved == trace.original_keys
            and selected == trace.original_citations
            and result.searches == trace.original_searches,
            "Answer drifted from the initial window",
        )
