"""Public, single-turn development inputs. Only Case.parameters() goes to consult_design."""

import csv
import io
import json
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from types import MappingProxyType
from typing import Literal

_ROOT = Path(__file__).resolve().parents[2]
_BRIEFS = _ROOT / "research/maker_questions/briefs.tsv"
_DESIGNS = _ROOT / "eval/v04/first-turn/cases.json"
_BRIEFS_SHA256 = "7147ccd4c74e27de623091969e7e6307604562488afafb0ba325221a7d12bd8d"
_DESIGNS_SHA256 = "9816eb74d3197602f41cf659f580e4f2c6430eac49afcfef66ecf5a4b585a54c"

# Part of every registered maker request in scripts/studio/first_turn/protocol.py.
_TASK = (
    " Recommend one change and a controlled test against the current build."
    " Give two different predictions, a measure per eligible opportunity and a result"
    " that would make you reverse the advice. Use a relevant game example only if it helps."
)


@dataclass(frozen=True, slots=True)
class Case:
    id: str
    group: Literal["maker_questions", "first_turn"]
    genre: str
    question: str
    brief: str = ""
    observation: str = ""

    def parameters(self) -> dict[str, str | bool]:
        """Return fresh MCP arguments without study labels or scoring information."""
        if self.group == "maker_questions":
            return dict(
                question=self.question, genre=self.genre, channel="players", new_project=True
            )
        return dict(
            question=self.question,
            genre=self.genre,
            brief=self.brief,
            observation=self.observation,
            new_project=True,
        )


def _verified(path: Path, expected: str) -> str:
    raw = path.read_bytes()
    if sha256(raw).hexdigest() != expected:
        raise ValueError(f"Public development input changed at {path.name}")
    return raw.decode("utf-8")


def _rows() -> Iterator[tuple[Case, str]]:
    briefs = _verified(_BRIEFS, _BRIEFS_SHA256)
    for row in csv.DictReader(io.StringIO(briefs), delimiter="\t"):
        case = Case(row["id"], "maker_questions", row["genre"], row["question"])
        yield case, row["criterion"]
    designs = json.loads(_verified(_DESIGNS, _DESIGNS_SHA256))
    for position, row in enumerate(designs, 1):
        case = Case(
            id=f"f{position:02}",
            group="first_turn",
            genre=row["genre"],
            question=row["question"] + _TASK,
            brief=row["brief"],
            observation=row["observation"],
        )
        yield case, row["criterion"]


def cases() -> tuple[Case, ...]:
    """Load the 20 player-account questions and 24 design cases in public file order."""
    return tuple(case for case, _ in _rows())


def criteria() -> Mapping[str, str]:
    """Load the original acceptance criteria separately for evaluation only."""
    return MappingProxyType({case.id: criterion for case, criterion in _rows()})
