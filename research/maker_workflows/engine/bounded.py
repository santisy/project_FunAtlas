"""Replay a measured output-limit response only inside explicit discard handlers."""

from research.evidence_loop.meter import Tape


class BoundedTape(Tape):
    def __call__(self, stage, body):
        if stage in ("experiment", "corroborate", "check-edit") and body.get("thinking") == {
            "type": "enabled"
        }:
            return self.answer(stage, body)
        return super().__call__(stage, body)
