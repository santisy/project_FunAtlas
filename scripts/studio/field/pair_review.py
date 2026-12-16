"""One editorial disposition for every proposed contrast that cleared both model checks."""

import csv
from dataclasses import dataclass, field
from pathlib import Path

from funatlas.studio.records import ViewLink

RETAIN = {"trade-off", "different-perception"}
DECLINE = {
    "different-feature",
    "different-context",
    "missing-appraisal",
    "misleading-label",
    "unclear",
}
FIELDS = ("positive", "negative", "decision", "reason")


@dataclass
class Review:
    choices: dict[tuple[str, str], str]
    seen: set[tuple[str, str]] = field(default_factory=set)

    @classmethod
    def load(cls, path: Path):
        choices = {}
        with path.open(newline="") as f:
            reader = csv.DictReader(f, delimiter="\t")
            if tuple(reader.fieldnames or ()) != FIELDS:
                raise ValueError("Expected two source keys, decision and reason")
            for row in reader:
                key = row["positive"], row["negative"]
                action, reason = row["decision"], row["reason"]
                if (
                    None in row
                    or key in choices
                    or not all(key)
                    or action not in {"retain", "reject"}
                    or reason not in (RETAIN if action == "retain" else DECLINE)
                ):
                    raise ValueError("Invalid or repeated editorial disposition")
                choices[key] = reason
        return cls(choices)

    def accept(self, pair: ViewLink) -> bool:
        key = pair.positive, pair.negative
        if key in self.seen or key not in self.choices:
            raise ValueError("Missing or reused comparison decision")
        self.seen.add(key)
        return self.choices[key] in RETAIN

    def finish(self):
        if self.seen != self.choices.keys():
            raise ValueError("Unused comparison decision")
