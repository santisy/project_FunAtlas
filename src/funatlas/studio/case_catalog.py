"""Bounded, auditable cross-source candidates. Publication order is optional."""

from collections import defaultdict
from pathlib import Path
from typing import Literal, Self

from pydantic import Field, model_validator

from ..steam import AppId
from . import timeline
from .case_rank import Candidate, Match, Pair
from .evidence_search import Finder
from .examples import Query
from .genres import Genre
from .retrieval import validate_genre
from .revision_types import ReviewState
from .sources import Digest, Key, Record
from .statement_search import PLAYERS


class Request(Record):
    query: Query
    genre: Genre | None = None
    app: AppId | None = Field(default=None, strict=True)
    key: Key | None = None
    review_timing: timeline.Timing | None = None
    channel: Literal["players", "review", "discussion"] = "players"
    limit: int = Field(default=4, ge=1, le=4, strict=True)

    @model_validator(mode="after")
    def valid(self) -> Self:
        if not any(c.isalnum() for c in self.query):
            raise ValueError("Name a mechanic or decision to search")
        if self.channel == "discussion" and self.review_timing:
            raise ValueError("Publication order requires a dated review")
        return self


class Labels(Record):
    dataset: Digest
    procedure: Digest
    operations: tuple[tuple[Key, Key], ...]
    nearby: tuple[tuple[Key, Key], ...] = ()

    @classmethod
    def load(cls, path: Path, expected: str) -> Self:
        from hashlib import sha256

        if path.is_symlink() or not path.is_file() or path.stat().st_size > 16 * 1024**2:
            raise ValueError("Expected a local relation table")
        raw = path.read_bytes()
        if sha256(raw).hexdigest() != expected:
            raise ValueError("Unexpected relation table digest")
        return cls.model_validate_json(raw)

    def assignments(self, revision: str) -> dict[Pair, Match]:
        if self.dataset != revision:
            raise ValueError("Wrong relation edition")
        labels: dict[Pair, Match] = dict.fromkeys(self.operations, "operation")
        labels.update(dict.fromkeys(self.nearby, "nearby"))
        if len(labels) != len(self.operations) + len(self.nearby):
            raise ValueError("Duplicate or conflicting relation")
        return labels


class Catalog:
    def __init__(self, finder: Finder, tags: Labels | None = None):
        self.pack = pack = finder.lib.pack
        self.procedure = tags.procedure if tags else None
        self.players = frozenset(finder.keys)
        accounts: dict[int, list[str]] = defaultdict(list)
        for key in finder.keys:
            if pack.sources[pack.notes[key].source].channel not in PLAYERS:
                raise ValueError("Unexpected player source")
            accounts[pack.apps[key]].append(key)
        relations = tags.assignments(pack.revision) if tags else {}
        pairs: list[Candidate] = []
        for change in sorted(pack.changes):
            for player in accounts[pack.apps[change]]:
                try:
                    signed = timeline.gap(pack, player, change)
                except ValueError:
                    signed = None
                match = relations.pop((change, player), "untagged")
                pairs.append(Candidate(change, player, signed, match))
        if relations:
            raise ValueError("Invalid cross-source pair")
        self.pairs = tuple(pairs)

    def eligible(self, request: Request, state: ReviewState) -> list[Candidate]:
        pack = self.pack
        app = request.app
        pin = request.key
        if pin:
            if pin not in self.players and pin not in pack.changes:
                raise ValueError("Pin a player account or update from this edition")
            if app and pack.apps[pin] != app:
                raise ValueError("The record belongs to another game")
            app = pack.apps[pin]
        if app is not None and app not in pack.catalog:
            raise ValueError("Unknown game")
        validate_genre(pack, request.genre, [app] if app else [])
        banned = set(state.excluded)
        return [
            c
            for c in self.pairs
            if c.change not in banned
            and c.player not in banned
            and (app is None or pack.apps[c.change] == app)
            and (not pin or pin in (c.change, c.player))
            and (not request.genre or pack.genres[pack.apps[c.change]] == request.genre)
            and (
                request.channel == "players"
                or pack.sources[pack.notes[c.player].source].channel == request.channel
            )
            and (
                not request.review_timing
                or (c.timing is not None and (c.timing < 0) == (request.review_timing == "earlier"))
            )
        ]
