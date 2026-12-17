"""Preserve one requested, still-eligible source on an exact repeat. Never write to memory."""

from dataclasses import dataclass

from funatlas.studio.pack import Pack

from .handoff import inspect_selection, offer


@dataclass(frozen=True, slots=True)
class Previous:
    project: str
    genre: str
    question: str
    keys: tuple[str, ...]
    binding: str
    slot: int


def revisit(
    old: Pack,
    new: Pack,
    *,
    prior: Previous | None,
    project: str,
    question: str,
    genre: str,
    keys: tuple[str, ...],
    excluded: frozenset[str],
) -> tuple[str, ...]:
    """For eligible first-turn, single-genre player searches only.

    The server supplies the previous receipt. Its hash detects drift and is
    not an authentication mechanism. A different request starts fresh.
    An empty eligible list remains empty. A previously selected source
    need not have been correct and confers no new endorsement.
    """
    offer(new, question, genre, keys, excluded=excluded)
    if (
        not prior
        or not keys
        or not project
        or project != prior.project
        or question != prior.question
        or genre != prior.genre
    ):
        return keys
    original = inspect_selection(
        old, question, genre, prior.keys, prior.binding, prior.slot, excluded=frozenset()
    )
    if not original or original.key in excluded or original.key in keys:
        return keys
    k = original.key
    note = old.notes[k]
    if (
        new.notes.get(k) != note
        or old.sources[note.source] != new.sources.get(note.source)
        or (new.apps.get(k) != original.app or new.genres.get(original.app) != genre)
    ):
        return keys
    replacement = (*keys[:-1], k)
    # Verify the new channel and exact public wording, including the source limits.
    current = offer(new, question, genre, replacement, excluded=excluded)
    updated = inspect_selection(
        new, question, genre, replacement, current.binding, len(replacement), excluded=excluded
    )
    return replacement if updated == original else keys
