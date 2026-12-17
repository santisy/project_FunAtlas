"""A bounded verification can fail without turning truncated text into advice."""

from typing import Any

from ..flash import Completion, payload, request_digest
from .design_model import DesignModel
from .engine import Call, Receipt


class OutputLimit(RuntimeError):
    """The provider returned a billable, incomplete attempt. Its text is unusable."""


def reasoned(call: Call, receipts: list[Receipt]) -> Call:
    """Preserve billing, provenance and a validated fallback for a token limit only."""

    def run(stage: str, request: dict[str, Any]) -> Completion:
        system, user = request["messages"]
        body = payload(
            system["content"],
            user["content"],
            output="json_object",
            limit=request["max_tokens"],
            thinking=True,
        )
        body["reasoning_effort"] = "low"
        # The high-level model raises on every non-stop result. Ask its metered API
        # for the receipt so that a discarded attempt remains visible to the maker.
        result = call.measure(stage, body) if isinstance(call, DesignModel) else call(stage, body)
        if result.input_sha256 != request_digest(body):
            raise RuntimeError("The model receipt failed validation.")
        if result.finish == "stop":
            return result
        if result.finish != "length":
            raise RuntimeError("Flash did not complete this turn. Try a shorter question.")
        receipts.append(
            Receipt(
                stage=stage + "-limit",
                model=result.model,
                fingerprint=result.fingerprint,
                input_sha256=result.input_sha256,
                prompt_tokens=result.usage.prompt_tokens,
                completion_tokens=result.usage.completion_tokens,
                cache_hits=result.usage.prompt_cache_hit_tokens,
                ms=result.ms,
            )
        )
        raise OutputLimit("The result exceeded the output limit.")

    return run
