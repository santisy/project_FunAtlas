"""Keep facts attached to their individual citations when the requested inference is missing."""

from typing import Any

from .design_dialogue import Decision
from .engine import Call, Receipt, generate
from .source_answer import SOURCE, SOURCE_REPAIR

LIMITS = (
    SOURCE
    + """
The client displays each selected record separately, including speaker, scope and version. If an essential detail is missing, use insufficient. Answer only the specific gap in one or two sentences. Name the requested detail and the evidence needed to resolve it. Leave all nearby facts, quotations and anecdotes in their cited records. Avoid retelling what happened, combining multiple experiences or adding unrelated details. Include a partial reference only if it directly establishes a prerequisite of the question. Omit unrelated matches. For an explanation preserve the exact actors, conditions, sequence and source. Never merge accounts."""
)


def limited_fact(call: Call, receipts: list[Receipt], context: dict[str, Any]) -> Decision:
    return generate(
        call,
        receipts,
        "answer",
        LIMITS,
        context,
        Decision,
        1700,
        require_questions=True,
        retry_extra=SOURCE_REPAIR,
    )
