"""A read-only handoff experiment. Selecting a record never validates a claim."""

from dataclasses import dataclass

from funatlas.studio.discovery import Citation, cite
from funatlas.studio.pack import Pack

from .panel import canonical, sha


@dataclass(frozen=True, slots=True)
class ListItem:
    slot: int
    game: str
    statement: str


@dataclass(frozen=True, slots=True)
class Offer:
    binding: str
    accounts: tuple[ListItem, ...]


def offer(
    pack: Pack, question: str, genre: str, keys: tuple[str, ...], *, excluded: frozenset[str]
) -> Offer:
    if not question.strip() or not genre or len(keys) > 24 or len(set(keys)) != len(keys):
        raise ValueError("Invalid question or candidate list")
    accounts = []
    fingerprints = []
    for i, k in enumerate(keys, 1):
        if k in excluded or k not in pack.notes:
            raise ValueError("Unknown or excluded record")
        note = pack.notes[k]
        source = pack.sources[note.source]
        item = cite(pack, k)
        if item.genre != genre or source.channel not in {"review", "discussion"}:
            raise ValueError("Evidence must be in the requested genre and player channel")
        fingerprints.append((source.sha256, note.span.sha256, item.model_dump(mode="json")))
        accounts.append(ListItem(i, item.game, item.statement))
    binding = sha(canonical(["maker-handoff-v1", pack.revision, question, genre, fingerprints]))
    return Offer(binding, tuple(accounts))


def inspect_selection(
    pack: Pack,
    question: str,
    genre: str,
    keys: tuple[str, ...],
    binding: str,
    slot: int,
    *,
    excluded: frozenset[str],
) -> Citation | None:
    """Reject stale results, including changes of question, scope, order or source."""
    current = offer(pack, question, genre, keys, excluded=excluded)
    if current.binding != binding or type(slot) is not int or not 0 <= slot <= len(keys):
        raise ValueError("Stale handoff or invalid selection")
    # The returned citation includes original limitations, even when the client voted direct.
    return cite(pack, keys[slot - 1]) if slot else None
