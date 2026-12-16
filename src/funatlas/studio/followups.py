"""Candidate rule-change instructions for a follow-up under the same feasibility checks."""

from typing import Any

from . import design_dialogue as dialog
from .engine import Call, Discarded, Receipt, generate

FOLLOWUP = dialog._WRITER.substitute(
    fields=dialog._COMPARISON,
    decision="""Answer the maker's latest choice first. Separate locked rules, current behavior and changes they ask to try. A requested change is a permitted hypothesis unless explicitly forbidden. Give a concrete rule and compare it with the proposed alternative. Never turn a current cost, outcome, prior suggestion or observation into a requirement. Explain what changes from the last reply and why. Preserve the newest constraints throughout. Check binding quantities in units, including payment order, reserves, overlap and equality. Count a cost only on paths that incur it. Ask one question when a needed rule is missing.
For a proposal include mechanism, contrast and experiment. Test one change against baseline. Name the decision it might erase. Give rival predictions on a reachable measure per opportunity and a result that would reverse the advice. Respect fixed inputs, displays and timing. Never invent trials or infer feelings. Use prior calculations only at their stated scope. Use null for unused fields. Keep fields under 35 words except answer.""",
)
REWRITE = dialog._WRITER.substitute(
    fields=dialog._COMPARISON,
    decision="""Repair the rejected condition without discussing it. Answer the newest choice under all stated limits. A change the maker asks to try is a hypothesis. A previous suggestion grants no rules. Preserve only the constraints the maker actually locked. Check real quantities and timing. Revise the previous recommendation explicitly. If blocked, explain and ask what can move. For proposals give mechanism, contrast and experiment on one legal change, rival predictions per opportunity and a result that would reverse the advice. Never invent playtests. Use null for unused fields. Keep fields under 35 words except answer.""",
)


def write(call: Call, receipts: list[Receipt], context: dict[str, Any]) -> dialog.Decision:
    """Preserve the archived writer and compare the two prompts on the same typed context."""
    data = context
    for retry in range(2):
        result = generate(
            call,
            receipts,
            "answer",
            REWRITE if retry else FOLLOWUP,
            data,
            dialog.Decision,
            1700,
            require_questions=True,
            retry_extra=dialog.WRITE_REPAIR,
        )
        if not dialog.needs_check(data, result):
            return result
        draft = dialog.proposal_view(data, result)
        before = len(receipts)
        try:
            report = generate(
                call,
                receipts,
                "feasibility",
                dialog.CHECK,
                dialog.check_input(data, draft),
                dialog.Feasibility,
                160,
                retry_extra=dialog.CHECK_REPAIR,
            )
            if not report.problem:
                return result
            message = f"{report.bound} {report.problem}"
            problem = " ".join(message.split()).replace('"', "'").replace("\\", "/")
        except RuntimeError:
            if len(receipts) - before != 2:
                raise
            problem = dialog.UNCHECKED
        discarded = Discarded(problem=problem, draft=draft)
        receipts[-1] = receipts[-1].model_copy(update={"discarded": discarded})
        if retry or problem == dialog.UNCHECKED:
            return dialog.abstention()
        data = {**context, "rejected_condition": problem}
    raise AssertionError("Unreachable")
