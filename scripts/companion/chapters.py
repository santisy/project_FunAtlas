"""Build a short reading list from the visible sources on a design question."""

from collections import Counter
from typing import Any

from .knowledge import Link
from .search import Scope
from .session import Conversation


def chapter(s: Conversation, scope: Scope, offset: int = 0) -> dict[str, Any]:
    """Group checked links separately from unpaired observations. Never infer a relationship."""
    engine = s.search
    k = engine.k
    p = k.pack
    key = scope.tradeoff
    if not key or key not in k.questions:
        raise ValueError("Unknown tradeoff. Request the list of design questions.")
    available = engine.eligible(scope, s.context().blocked, False)
    links = [e for e in k.links if {e.first, e.second} <= available]
    connected = {i for e in links for i in (e.first, e.second)}
    singles = available - connected

    def priority(i: str) -> tuple[bool, bool, bool, str]:
        item = k.index[i]
        n = p.notes[i]
        paired = bool(n.experience and n.experience.condition and n.experience.response)
        return (item.annotation is None, i not in k.highlights, not paired, item.receipt)

    chapters: list[tuple[Link | None, tuple[str, ...]]] = [
        (e, (e.first, e.second))
        for e in sorted(
            links,
            key=lambda e: (
                e.kind != "different_reactions",
                e.kind != "player_and_change",
                e.receipt,
            ),
        )
    ]
    chapters.extend((None, (i,)) for i in sorted(singles, key=priority))
    entries = []
    for edge, ids in chapters[offset : offset + 3]:
        cards = []
        for i in ids:
            item = engine.card(i)
            if a := k.index[i].annotation:
                item["context"] = a.model_dump()
            if exp := p.notes[i].experience:
                item["reported_experience"] = exp.model_dump(exclude_none=True)
            cards.append(item)
        entries.append({"connection": edge.model_dump() if edge else None, "references": cards})
    return dict(
        edition=k.revision,
        editorial=k.questions[key].model_dump(),
        scope=scope.model_dump(exclude_none=True),
        coverage=dict(
            games=len({p.apps[i] for i in available}),
            references=len(available),
            roles=dict(Counter(k.index[i].role for i in available)),
            links=dict(Counter(e.kind for e in links)),
        ),
        order="Opposing views, dated changes, rule pairs, then individual notes with explicit context first. The same source can occur in several pairs.",
        readings=entries,
        next_offset=offset + 3 if offset + 3 < len(chapters) else None,
        limit="The design question and test are suggestions. Read each source's limit. Two reports can concern different versions or play conditions.",
    )
