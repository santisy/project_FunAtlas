"""First split development arm for byte-exact offline replay."""

from funatlas.studio.experiment_writer import (
    CHECK,
    DRAFT,
    REPAIR,
    TEST,
    Any,
    Call,
    Change,
    Decision,
    Forecast,
    Receipt,
    encode,
    generate,
)


def propose(call: Call, receipts: list[Receipt], context: dict[str, Any]) -> Decision:
    if (
        context["intent"] != "design"
        or not context["game"].strip()
        or context["scope"].get("conflict")
        or any(context.get(k) for k in ("pins", "evidence", "calculation", "payment"))
    ):
        raise ValueError("Expected a game with a permitted, unpinned design question")
    data = {
        k: context[k] for k in ("turn", "game", "prior", "playtest", "ask", "previous_suggestion")
    }
    if len(encode(data)) > 7200:
        raise ValueError("Shorten the game brief or playtest note")
    initial = generate(call, receipts, "draft-edit", DRAFT, data, Change, 950, retry_extra=REPAIR)
    if initial.explanation:
        return initial.explanation
    assert initial.proposal is not None
    audit = data | dict(
        draft=initial.proposal.model_dump(), program_checks=initial.proposal.preflight(data)
    )
    reviewed = generate(call, receipts, "check-edit", CHECK, audit, Change, 980, retry_extra=REPAIR)
    if reviewed.explanation:
        return reviewed.explanation
    assert reviewed.proposal is not None
    locked = data | dict(edit=reviewed.proposal.model_dump())
    forecast = generate(call, receipts, "forecast", TEST, locked, Forecast, 980, retry_extra=REPAIR)
    return forecast.render(reviewed.proposal, data)
