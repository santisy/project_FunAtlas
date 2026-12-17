"""A compact feasibility and behavioral test under the most recent constraints."""

from typing import Any, Self

from pydantic import ValidationInfo, model_validator

from funatlas.studio.engine import Call, Receipt, generate
from funatlas.studio.experiment_writer import DRAFT, REPAIR, TEST, Change, Forecast

REVISE = (
    DRAFT
    + """
Update the proposal under the complete brief and latest correction. Establish the first reachable decision with two real options. Respect locked variables and the available information at that point. Count every cost once in chronological order. A literal edit may only change allowed words. Do not assume the previous proposal was implemented. Include a short witness for the binding limit."""
)
MEASURE = (
    TEST.replace(
        '"revision":null', '"revision":"what stays or changes and why under the new facts"'
    )
    + """
The controlled comparison is with the actual live setting. Consider how opposite player motives could drive the same eligible action in opposite directions. Do not confuse a new option with a reason to avoid it. Respond to the new observation explicitly in the revision, including any reason to retain the previous edit."""
)


class Revised(Change):
    @model_validator(mode="after")
    def check(self, info: ValidationInfo) -> Self:
        if self.proposal is not None:
            self.proposal.validate_change(info.context)
        return self


def revise(call: Call, receipts: list[Receipt], context: dict[str, Any]):
    if (
        context["turn"] <= 1
        or context["intent"] != "design"
        or not context["game"].strip()
        or context["scope"].get("conflict")
        or any(context.get(k) for k in ("pins", "evidence", "calculation", "payment"))
    ):
        raise ValueError("Expected an unpinned design follow-up with an explicit game")
    data = {
        k: context[k] for k in ("turn", "game", "prior", "playtest", "ask", "previous_suggestion")
    }
    change = generate(call, receipts, "revise-edit", REVISE, data, Revised, 470, retry_extra=REPAIR)
    if change.explanation is not None:
        return change.explanation
    assert change.proposal is not None
    locked = data | dict(edit=change.proposal.model_dump())
    test = generate(
        call, receipts, "revise-test", MEASURE, locked, Forecast, 590, retry_extra=REPAIR
    )
    return test.render(change.proposal, data)
