"""A versioned view of published notes. Editorial questions never become observations."""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from collections.abc import Callable
from contextlib import closing
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path
from typing import Any, Literal

from pydantic import Field, TypeAdapter

from funatlas.studio import discovery, interactions, snapshot, updates
from funatlas.studio.pack import Pack
from funatlas.studio.reader import no_duplicates
from funatlas.studio.revisions import code
from funatlas.studio.sources import Digest, Key, Record
from research.decision_evidence import context
from research.decision_evidence.lab import linked
from research.decision_evidence.lab.library import Released, Supplement
from research.decision_evidence.transfer.full import ROLES

from . import screen
from .reviewed import admissible, restored

read_context: Callable[[Pack], dict[str, dict[str, Any]]] = context.load
QUESTIONS = Path(__file__).with_name("tradeoffs.json")
Role = Literal["developer", "rule", "player"]
Admission = Literal["snapshot", "local_review", "operator_update"]
Kind = Literal["rule_and_player", "different_reactions", "player_and_change"]


class Tradeoff(Record):
    key: Key
    topics: tuple[Key, ...] = Field(min_length=1)
    question: str = Field(min_length=12)
    benefit: str = Field(min_length=12)
    risk: str = Field(min_length=12)
    alternative: str = Field(min_length=12)
    test: str = Field(min_length=12)


class Link(Record):
    kind: Kind
    first: Key
    second: Key
    mechanic: str = Field(min_length=1)
    receipt: Digest

    def other(self, key: str) -> str:
        if key not in {self.first, self.second}:
            raise ValueError("A link must contain the requested note.")
        return self.second if self.first == key else self.first


class IndexRow(Record):
    key: Key
    role: Role
    admission: Admission
    tradeoffs: tuple[Key, ...]
    annotation: Supplement | None
    receipt: Digest


def themes(pack: Pack) -> dict[str, Tradeoff]:
    data = json.loads(QUESTIONS.read_bytes(), object_pairs_hook=no_duplicates)
    values = TypeAdapter(list[Tradeoff]).validate_python(data)
    index = {v.key: v for v in values}
    if (
        len(index) != len(values)
        or any(len(set(v.topics)) != len(v.topics) for v in values)
        or {t for v in values for t in v.topics} != pack.topics.keys()
    ):
        raise ValueError("Provide unique questions and cover all known design topics.")
    return index


def role(pack: Pack, key: str) -> Role:
    value = ROLES[pack.sources[pack.notes[key].source].channel]
    if value == "rule":
        return "rule"
    if value == "developer":
        return "developer"
    if value == "player":
        return "player"
    raise ValueError("Unknown evidence role.")


def connections(
    p: Pack, allowed: frozenset[str], pairs: tuple[linked.Pair, ...]
) -> tuple[Link, ...]:
    """Retain only independent documents with known roles on the same title."""
    output: list[Link] = []
    seen = set()

    def add(kind: Kind, a: str, b: str, mechanic: str) -> None:
        if a not in allowed or b not in allowed:
            return
        expected = {
            "rule_and_player": ("rule", "player"),
            "different_reactions": ("player", "player"),
            "player_and_change": ("player", "developer"),
        }
        identity = frozenset((a, b))
        if (
            p.apps[a] != p.apps[b]
            or p.notes[a].digest == p.notes[b].digest
            or (role(p, a), role(p, b)) != expected[kind]
            or identity in seen
        ):
            raise ValueError("Invalid knowledge link.")
        seen.add(identity)
        output.append(
            Link(
                kind=kind,
                first=a,
                second=b,
                mechanic=mechanic,
                receipt=code([p.revision, kind, a, b, mechanic]),
            )
        )

    for pair in pairs:
        add("rule_and_player", pair.rule, pair.player, pair.operation)
    for view in p.views:
        add("different_reactions", view.positive, view.negative, view.mechanic)
    for event in p.timeline:
        add("player_and_change", event.review, event.change, event.mechanic)
    return tuple(output)


@dataclass(frozen=True)
class Knowledge:
    base: snapshot.Snapshot
    pack: Pack
    questions: dict[str, Tradeoff]
    index: dict[str, IndexRow]
    links: tuple[Link, ...]
    highlights: dict[str, interactions.Hint]
    revision: str
    hosted: frozenset[str] | None = None

    @cached_property
    def neighbors(self) -> dict[str, list[Link]]:
        result = defaultdict(list)
        for edge in self.links:
            result[edge.first].append(edge)
            result[edge.second].append(edge)
        return dict(result)

    @cached_property
    def by_app(self) -> dict[int, frozenset[str]]:
        keys = self.index.keys()
        return {
            app: frozenset(k for k in values if k in keys)
            for app, values in self.pack.anchors.items()
        }

    def related(self, keys: list[str], available: set[str]) -> list[Link]:
        return list(
            dict.fromkeys(
                link
                for k in keys
                if k in available
                for link in self.neighbors.get(k, [])
                if link.other(k) in available
            )
        )

    def inspect(self, key: str, receipt: str | None = None) -> dict[str, Any]:
        item = self.index.get(key)
        if not item or (receipt is not None and item.receipt != receipt):
            raise ValueError("The citation is missing or belongs to a different edition.")
        row = discovery.describe(self.pack, self.pack.revision, [key]).records[0]
        return {
            "dataset": self.pack.revision,
            "edition": self.revision,
            "reference": item.model_dump(mode="json"),
            "evidence": row.model_dump(mode="json", exclude_none=True),
            "audit": self.base.grades.get(key),
            "highlight": self.highlights[key].model_dump(mode="json")
            if key in self.highlights
            else None,
        }

    def summary(self) -> dict[str, Any]:
        return {
            "edition": self.revision,
            "dataset": self.pack.revision,
            "base": self.base.pack.revision,
            "catalog": len(self.pack.catalog),
            "records": len(self.pack.apps),
            "store_leads": len(self.pack.proposals),
            "topics": len(self.pack.topics),
            "tradeoffs": len(self.questions),
            "references": len(self.index),
            "titles": len({self.pack.apps[k] for k in self.index}),
            "roles": dict(Counter(v.role for v in self.index.values())),
            "links": dict(Counter(e.kind for e in self.links)),
            "admission": dict(Counter(v.admission for v in self.index.values())),
            "linked_titles": len({self.pack.apps[e.first] for e in self.links}),
            "context": dict(
                Counter(v.annotation.kind for v in self.index.values() if v.annotation)
            ),
            "withheld": len(self.pack.notes) - len(self.index),
        }


def assemble(book: Released, update: Path | None = None) -> Knowledge:
    """Attach operator-approved child editions after checking all original link identities."""
    base = book.pack
    if base is None:
        raise ValueError("Use the complete bundled edition to build the companion.")
    bundle = snapshot.Snapshot(base, snapshot.manifest(), book.grades)
    if bundle.manifest.revision != base.revision:
        raise ValueError("The reference snapshot changed.")
    supplemental = restored(book)
    pairs = linked.validate(
        book, json.loads(linked.DATA.read_bytes(), object_pairs_hook=no_duplicates)
    )
    return _combine(bundle, book.allowed, supplemental, pairs, book.more, update)


def _combine(
    bundle: snapshot.Snapshot,
    original: frozenset[str],
    supplemental: frozenset[str],
    pairs: tuple[linked.Pair, ...],
    more: dict[str, dict[str, Any]],
    update: Path | None,
    hosted: frozenset[str] | None = None,
) -> Knowledge:
    base = bundle.pack
    edges = connections(base, original | supplemental, pairs)
    questions = themes(base)
    highlights = interactions.load(base)
    pack = updates.load(base, update).pack if update else base
    allowed = (original | supplemental).union(
        k for k in pack.notes.keys() - base.notes.keys() if admissible(pack.notes[k].statement)
    )
    rows = {}
    for key in sorted(allowed):
        note = pack.notes[key]
        extra = more.get(key)
        tags = tuple(q for q, t in questions.items() if set(t.topics).intersection(note.topics))
        if note.digest != pack.sources[note.source].sha256:
            raise ValueError("The note changed its source.")
        admission: Admission = (
            "local_review"
            if key in supplemental
            else "operator_update"
            if key not in base.notes
            else "snapshot"
        )
        stamp = code(
            [
                pack.revision,
                key,
                note.digest,
                note.span.sha256,
                note.statement,
                note.limit,
                tags,
                extra,
                admission,
            ]
        )
        rows[key] = IndexRow(
            key=key,
            role=role(pack, key),
            admission=admission,
            tradeoffs=tags,
            annotation=Supplement.model_validate(extra) if extra is not None else None,
            receipt=stamp,
        )
    revision = code(
        [
            "funatlas-companion-1",
            pack.revision,
            [q.model_dump(mode="json") for q in questions.values()],
            [e.receipt for e in edges],
            [v.receipt for v in rows.values()],
        ]
    )
    return Knowledge(bundle, pack, questions, rows, edges, highlights, revision, hosted)


def rebuild(update: Path | None = None) -> Knowledge:
    with closing(Released()) as book:
        return assemble(book, update)


def load(update: Path | None = None) -> Knowledge:
    """The pinned release can reuse its decisions. New branches get the full pipeline."""
    if update is not None:
        return rebuild(update)
    bundle = snapshot.load()
    data = screen.read(bundle.pack)
    visible = bundle.pack.notes.keys() - set(data["withheld"])
    supplemental = frozenset(data["reviewed"])
    original = frozenset(visible - supplemental)
    hosted = original.difference(data["additional_local"])
    packet = json.loads(linked.DATA.read_bytes(), object_pairs_hook=no_duplicates)
    pairs = tuple(linked.Pair(**r) for r in packet["links"])
    knowledge = _combine(
        bundle, original, supplemental, pairs, read_context(bundle.pack), None, hosted
    )
    if knowledge.revision != data["edition"]:
        raise ValueError("The reference edition no longer matches the checked decisions.")
    return knowledge
