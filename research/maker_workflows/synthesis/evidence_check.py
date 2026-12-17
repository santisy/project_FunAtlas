"""Second reading of a published statement without the draft or the other candidates."""

import json
from typing import Any

from funatlas.flash import payload
from funatlas.studio.reader import no_duplicates
from funatlas.studio.support_check import PROMPT, Support


def request(query: str, statement: str) -> dict[str, Any]:
    return payload(
        PROMPT,
        json.dumps(
            {"question": query, "statement": statement}, ensure_ascii=False, separators=(",", ":")
        ),
        limit=350,
        output="json_object",
    )


def assess(query: str, statement: str, text: str) -> Support | None:
    try:
        return Support.model_validate(
            json.loads(text, object_pairs_hook=no_duplicates),
            context={"question": query, "statement": statement},
        )
    except ValueError:
        return None


def limitation(query: str, result: Support | None) -> str | None:
    if result is None:
        return (
            "The requested condition and response could not both be checked against this account."
        )
    if result.fit == "complete":
        return None
    if result.fit == "unrelated":
        return "This account does not establish the requested interaction."
    return "Check " + result.limitation(query) + "."
