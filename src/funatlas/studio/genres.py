"""Primary discovery cohorts are disjoint. Store tags remain independent and can overlap."""

from typing import Literal, cast

Genre = Literal["deckbuilder", "puzzle", "management", "idle", "arcade", "tabletop"]

LABELS: dict[str, str] = {
    "deckbuilder": "Roguelike deckbuilding",
    "puzzle": "Puzzles and matching",
    "management": "Casual management",
    "idle": "Idle and incremental",
    "arcade": "Arcade and reaction",
    "tabletop": "Cards, dice and board games",
}


def genre_of(groups: dict[int, str], app: int) -> Genre | None:
    if not groups:
        return None
    if groups.get(app) not in LABELS:
        raise ValueError("Unknown or absent catalog genre")
    return cast(Genre, groups[app])


def genre_ids(groups: dict[int, str], genre: Genre | None) -> list[int] | None:
    if genre is None:
        return None
    if not groups:
        raise ValueError("Genre scope requires the expanded edition")
    return [app for app, key in groups.items() if key == genre]
