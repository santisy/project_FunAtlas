"""Small bounded provider or replay harness for public synthetic design cases only."""

from dataclasses import dataclass
from typing import Any

from funatlas.flash import MODEL, Completion, request_digest
from funatlas.studio.billing import FINGERPRINT, SCALE, charged, reserved
from funatlas.studio.design_model import DesignModel

from .host import verify


@dataclass
class Tape:
    label: str
    model: DesignModel | None = None
    limit: int = SCALE
    spent: int = 0

    def exercise(self, function, context, samples: list[dict[str, Any]]):
        cursor = 0

        def record(stage, body):
            nonlocal cursor
            verify(self.spent + reserved(body) <= self.limit, "Public writer study limit")
            if self.model is not None:
                reply = self.model.measure(self.label + "-" + stage, body)
                samples.append(dict(stage=stage, call=reply.model_dump(mode="json")))
            verify(cursor < len(samples), "Missing writer completion")
            item = samples[cursor]
            cursor += 1
            call = Completion.model_validate(item["call"])
            verify(
                item == dict(stage=stage, call=call.model_dump(mode="json"))
                and call.model == MODEL
                and call.fingerprint == FINGERPRINT
                and call.input_sha256 == request_digest(body)
                and call.usage.prompt_tokens > 0
                and call.usage.completion_tokens > 0
                and charged(call) <= reserved(body),
                "Unbound writer call",
            )
            self.spent += charged(call)
            if call.finish != "stop":
                raise RuntimeError("Incomplete writer reply")
            return call

        receipts = []
        try:
            result = function(record, receipts, context)
        except RuntimeError as exc:
            if str(exc) not in (
                "Flash returned an invalid answer. No turn was saved.",
                "Incomplete writer reply",
            ):
                raise
            result = None
        verify(cursor == len(samples) and cursor > 0, "Extra or missing writer calls")
        return result, receipts
