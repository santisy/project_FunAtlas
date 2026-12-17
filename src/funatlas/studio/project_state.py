"""Latest versions only. Older proposal text never appears in the active handoff."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from hashlib import sha256

from .engine import encode
from .project_notes import (
    Action,
    ArchivedReport,
    Feedback,
    Handoff,
    Objection,
    Pending,
    Project,
    Proposal,
    Reference,
    Rule,
    Update,
)

Resolve = Callable[[Reference], ArchivedReport | None]
MAX_NAMES = 48


class ChangeError(ValueError):
    """Fixed guidance for a maker who must resynchronize or revise an update."""


@dataclass(frozen=True)
class _Cell:
    serial: int
    kind: str
    action: Action
    requires: dict[str, int]
    binding: str | None


def _hash(value: object) -> str:
    return sha256(encode(value).encode()).hexdigest()


def _rules(cells: dict[str, _Cell]) -> set[str]:
    return {name for name, t in cells.items() if t.kind == "rule" and t.action.kind != "withdraw"}


def _changed(row: _Cell, cells: dict[str, _Cell], pending: dict[str, Pending]) -> list[str]:
    changed = {k for k, v in row.requires.items() if cells[k].serial != v or k in pending}
    # With conservative rule tracking, a later new restriction also requires review.
    if isinstance(row.action, Proposal) and row.action.rules == "all":
        changed.update(_rules(cells) - row.requires.keys())
    return sorted(changed)


@dataclass(frozen=True)
class Page:
    scope: Project
    edition: str
    cells: dict[str, _Cell]
    revision: str | None = None

    def view(self, resolve: Resolve) -> Handoff:
        rules = []
        feedback = []
        proposals = []
        references = []
        pending: dict[str, Pending] = {}
        # Links point to smaller serials. A replacement at a larger serial makes the
        # link obsolete even when the replacement's text equals an earlier value.
        for cell in sorted(self.cells.values(), key=lambda c: c.serial):
            item = cell.action
            if isinstance(item, Objection):
                pending[item.name] = Pending(reason=item.kind, concern=item.reason)
            elif isinstance(item, Rule):
                rules.append(item)
            elif isinstance(item, Feedback):
                feedback.append(item)
            elif isinstance(item, Reference):
                account = resolve(item)
                if not account or _hash(account.model_dump()) != cell.binding:
                    pending[item.name] = Pending(reason="source_review")
                else:
                    references.append(account)
            elif changes := _changed(cell, self.cells, pending):
                pending[item.name] = Pending(reason="changed_inputs", inputs=changes)
            else:
                proposals.append(item)
        signature = [self.revision, {k: t.model_dump() for k, t in pending.items()}]
        return Handoff(
            scope=self.scope,
            edition=self.edition,
            head=_hash(signature) if self.revision else None,
            rules=rules,
            feedback=feedback,
            proposals=proposals,
            references=references,
            pending=pending,
        ).model_copy(deep=True)

    def apply(self, change: Update, resolve: Resolve) -> tuple[Page, Handoff]:
        change = Update.model_validate(change.model_dump())
        if self.scope != change.scope or self.view(resolve).head != change.previous:
            raise ChangeError("Stale revision. Read the current project and build again.")
        cells = self.cells.copy()
        serial = max((c.serial for c in cells.values()), default=0)
        for item in change.actions:
            old = cells.get(item.name)
            kind: str = item.kind
            binding = None
            required: dict[str, int] = {}
            if isinstance(item, Objection):
                if old is None or old.action.kind == "withdraw":
                    raise ChangeError("Challenge or withdraw a current item.")
                kind = old.kind
            elif old and old.kind != kind:
                raise ChangeError(
                    "Keep rules, feedback, references and proposals under distinct names."
                )
            elif isinstance(item, Reference):
                result = resolve(item) if item.edition == self.edition else None
                if result is None:
                    raise ChangeError("Use an eligible player account from this edition.")
                binding = _hash(result.model_dump())
            elif isinstance(item, Proposal):
                names = set(item.requires)
                rules = _rules(cells)
                if item.rules == "all":
                    names.update(rules)
                if not names.issubset(cells) or not names.intersection(rules):
                    raise ChangeError("Declare available inputs including a current game rule.")
                required = {k: cells[k].serial for k in sorted(names)}
            serial += 1
            cells[item.name] = _Cell(serial, kind, item, required, binding)
        if len(cells) > MAX_NAMES:
            raise ChangeError("Use at most 48 different names in one project build.")
        revision = _hash([self.edition, self.revision, change.model_dump()])
        page = Page(self.scope, self.edition, cells, revision)
        handoff = page.view(resolve)
        if any(i.name in handoff.pending and not isinstance(i, Objection) for i in change.actions):
            raise ChangeError("Review changed inputs and submit replacements in dependency order.")
        return page, handoff
