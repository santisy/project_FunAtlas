"""Turn complete finite action trees into local clarifications with reproducible witnesses."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, Self

from pydantic import Field, model_validator

from funatlas.studio.sources import Digest, Key, Record

from ..common import check, digest
from ..lab.checks import Amount, State
from ..lab.paths import Actions, Path, PathReport, Paths, analyze, graph, order, solve
from ..lab.session import Session
from .core import Situation, decision, evidence, strategy


class Question(Record):
    revision: Digest
    tree: Digest
    menu: Actions
    known: State = Field(default_factory=dict)
    askable: list[Key] = Field(default_factory=list, max_length=6)

    @model_validator(mode="after")
    def valid_input(self) -> Self:
        if not self.menu or len(set(self.menu)) != len(self.menu):
            raise ValueError("Use the complete set of distinct available actions")
        if len(set(self.askable)) != len(self.askable) or set(self.known).intersection(
            self.askable
        ):
            raise ValueError("Ask only about distinct unknown fields")
        return self


class Example(Record):
    path: Path
    visible: State
    preserves: Actions
    continuation: Path | None


class Clarification(Record):
    revision: Digest
    tree: Digest
    artifact: Digest | None
    origin: str
    receipt: Digest
    status: Literal["preserve", "closed", "ask", "unresolved", "unseen", "incomplete"]
    reason: Literal[
        "common_move", "no_success", "mixed", "incompatible", "gap", "no_match", "unknown_field"
    ]
    matches: int | None
    resolved_after_questions: int
    common_moves: Actions
    ask: Key | None
    max_questions: int
    next_check: Path | None
    examples: list[Example]
    guidance: str = (
        "One declared tree and goal only. A shared move keeps at least one winning continuation "
        "at every matching prefix. It does not guarantee that later choices will work. The example "
        "paths are witnesses. They cannot identify the current situation. If asked, obtain the actual "
        "value in this build, add it to known and remove it from askable. Missing information must "
        "stay unresolved. No result establishes authenticity, player preference or safety in a different build."
    )


def atom(value):
    if isinstance(value, Amount):
        return ("amount", value.unit, value.value)
    return ("bool" if type(value) is bool else "token", None, value)


@dataclass(frozen=True)
class Index:
    report: PathReport
    points: list[Situation]
    values: dict[tuple[str, ...], State]
    continuations: dict[tuple[str, ...], Path]

    @classmethod
    def build(cls, tree: Paths, report: PathReport):
        if report.root.gaps:
            return cls(report, [], {}, {})
        nodes, choices = graph(tree.positions)
        labels = solve(tree.goal, nodes, choices)
        points = []
        values = {}
        continuations = {}
        for path in sorted(nodes, key=order):
            menu = tuple(choices[path])
            if not menu:
                continue
            wins = frozenset(a for a in menu if labels[(*path, a)].reached)
            values[path] = nodes[path].model_copy(deep=True).state
            for a in wins:
                continuations[(*path, a)] = labels[(*path, a)].witness
            points.append(
                Situation(path, menu, wins, {k: atom(v) for k, v in values[path].items()})
            )
        return cls(report, points, values, continuations)

    def ask(self, request: Question) -> Clarification:
        anchor = self.report
        check(
            anchor.receipt == request.tree and request.revision == anchor.revision,
            "Unknown playtest receipt for this revision",
        )
        base = dict(
            revision=anchor.revision,
            tree=anchor.receipt,
            artifact=anchor.artifact,
            origin=anchor.origin,
            matches=None,
            resolved_after_questions=0,
            common_moves=[],
            ask=None,
            max_questions=0,
            next_check=None,
            examples=[],
        )

        def reply(status, reason, **kwargs):
            payload = {**base, "status": status, "reason": reason, **kwargs}
            record = request.model_dump()
            for key in ("menu", "askable"):
                record[key].sort()
            stamp = digest(["clarify-v1", record, payload])
            return Clarification(receipt=stamp, **payload)

        if anchor.root.gaps:
            return reply("incomplete", "gap", next_check=anchor.root.next_check)
        rows = [r for r in self.points if r.menu == tuple(sorted(request.menu))]
        if not rows:
            return reply("unseen", "no_match", matches=0)
        # Never ignore a row because an ostensibly known field is absent or in different units.
        for name, value in sorted(request.known.items()):
            expected = atom(value)
            for row in rows:
                if name not in row.values or row.values[name][:2] != expected[:2]:
                    return reply("incomplete", "unknown_field", next_check=list(row.path))
        rows = [r for r in rows if all(r.values[k] == atom(v) for k, v in request.known.items())]
        if not rows:
            return reply("unseen", "no_match", matches=0)
        direct = decision(rows)
        if not direct.answers:
            for name in sorted(request.askable):
                types = set()
                for row in rows:
                    if name not in row.values:
                        return reply(
                            "incomplete",
                            "unknown_field",
                            matches=len(rows),
                            next_check=list(row.path),
                        )
                    types.add(row.values[name][:2])
                    if len(types) > 1:
                        return reply(
                            "incomplete",
                            "unknown_field",
                            matches=len(rows),
                            next_check=list(row.path),
                        )
        plan = direct if direct.answers else strategy(rows, tuple(request.askable))
        status = plan.outcome if plan.answers else "ask" if plan.ask else "unresolved"
        reason = {"preserve": "common_move", "closed": "no_success"}.get(plan.outcome, plan.outcome)
        examples = []
        for row in evidence(rows):
            winner = min(plan.shared or row.wins, default=None)
            sample = self.continuations.get((*row.path, winner)) if winner else None
            display = {
                k: v.model_dump() if isinstance(v, Amount) else v
                for k, v in self.values[row.path].items()
                if k in request.known or k in request.askable
            }
            examples.append(
                dict(
                    path=list(row.path),
                    visible=display,
                    preserves=sorted(row.wins),
                    continuation=sample,
                )
            )
        return reply(
            status,
            reason,
            matches=len(rows),
            resolved_after_questions=plan.resolved,
            common_moves=list(plan.shared),
            ask=plan.ask,
            max_questions=plan.worst,
            examples=examples,
        )


class ObservationSession(Session):
    """Remember only this process's latest bounded set of trees. Never read paths from a tool."""

    def __init__(self, book):
        super().__init__(book)
        self.trees: dict[str, Index] = {}

    def set_brief(self, request):
        result = super().set_brief(request)
        self.trees.clear()
        return result

    def remember(self, tree: Paths) -> PathReport:
        report = analyze(tree, self.version)
        item = Index.build(tree, report.model_copy(deep=True))
        self.trees.pop(report.receipt, None)
        self.trees[report.receipt] = item
        if len(self.trees) > 4:
            del self.trees[next(iter(self.trees))]
        return report

    def ask(self, request: Question) -> Clarification:
        check(self.version == request.revision, "Read the latest brief revision")
        check(request.tree in self.trees, "Unknown playtest receipt for this revision")
        return self.trees[request.tree].ask(request)
