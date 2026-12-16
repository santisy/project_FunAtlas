"""Isolated study writer for a first-turn experiment. No serving path imports this file."""

from typing import Any

from ..flash import Completion, payload
from .design_dialogue import WRITE, Decision
from .engine import RETRY, RETRY_RECORD, Call, Receipt, generate

LIMIT = 4096
REPAIR = "\nKeep the original task and constraints. Fix only the required JSON structure and reference format."

# Keep the production output contract and source-role policy exactly as supplied to the baseline.
PROMPT = (
    WRITE[: WRITE.index("Answer the current decision first.")]
    + """For design advice, give one testable proposal. Only the maker's rules authorize actions. Identify the actual current setting and the exact different setting you endorse. Change one permitted variable. Preserve all other rules, inputs and outcomes fixed by the brief. Check joint constraints and reachable states in both builds. Give a concise numerical or concrete feasibility check when relevant. If no comparison fits, clarify the binding constraint. Never invent a workaround.
Explain one voluntary decision with two possible actions in each build. Separate observations from possible feelings. Give two credible reasons for the same decision. Predict a different observable effect under each reason and explain the direction. Use one common measurement per comparable eligible opportunity that can vary in both builds. State the observation that would reverse the recommendation. Stop there. Every part of the reply must respect the same limits.
Check external records only for relevance to that decision. Give a transfer question about a prerequisite or limit. Omit weak connections. Never claim a playtest or causation. Use null for unused blocks. Keep each field under 35 words except answer. Supply only the public proposal or explanation. Never include private reasoning.
"""
    + WRITE[WRITE.index("Evidence may be irrelevant.") :]
)


def request(text: str, *, retry: bool = False) -> dict[str, Any]:
    prompt = PROMPT + (RETRY + RETRY_RECORD + REPAIR if retry else "")
    return payload(prompt, text, output="json_object", thinking=True, limit=LIMIT)


def write(call: Call, receipts: list[Receipt], context: dict[str, Any]) -> Decision:
    """Use the original Decision validator, transfer checks and single format retry."""
    if context["turn"] != 1 or context["previous_suggestion"] or context["prior"]:
        raise ValueError("Expected a first-turn design request")

    def enabled(stage: str, body: dict[str, Any]) -> Completion:
        system, user = body["messages"]
        candidate = request(user["content"], retry=system["content"] != PROMPT)
        if system != candidate["messages"][0]:
            raise ValueError("Unexpected change in the format retry policy")
        return call(stage, candidate)

    return generate(
        enabled,
        receipts,
        "deliberate",
        PROMPT,
        context,
        Decision,
        LIMIT,
        require_questions=True,
        retry_extra=REPAIR,
    )
