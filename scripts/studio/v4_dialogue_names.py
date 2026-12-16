"""Stress-test title collisions by simulating field coverage for every catalog game."""

import argparse
import json
from pathlib import Path

from funatlas.studio.depth import current_pack
from funatlas.studio.names import Names
from funatlas.studio.sources import Game

COMMON = [
    "Should I draw a card with a dead hand?",
    "Does a dead hand feel inevitable?",
    "I spent the last card. What should happen?",
    "Should the last card cost less?",
    "What changes in rounds two and four?",
    "Does waiting three rounds create a choice?",
    "Why choose a blind roll at the end?",
    "Roll one die to set the fee.",
    "May I roll twice if the token costs one?",
    "Would a weaker attack give relief after a difficult fight?",
    "Should my team dogpile the first enemy?",
    "Do I save my sweep for a full board?",
    "Is it worth shielding a unit from frost?",
    "A frozen unit spreads frost to its allies. Is the penalty legible?",
    "Could one card turn a dead bet into an advantage?",
    "A kernel of corn is worth two wheat. Can double payoffs dominate?",
]
PATTERNS = {
    "display": "What changed in {}?",
    "lowercase": "What changed in {}?",
    "quoted": 'Does "{}" show costs?',
    "explicit": "What happened in the game called {} last week?",
    "bare": "What did {} do with its cards?",
}


def promoted(pack, curated):
    # Compare ordinary alias registration against the field policy. No notes are created.
    games = dict(pack.games)
    for app, listing in pack.catalog.items():
        if app not in games:
            games[app] = Game(
                key=f"curated{app}" if curated else f"g{app}",
                app_id=app,
                name=listing.title,
                alias=listing.title[:50],
                news_before=pack.plan.cutoff.date(),
            )
    return Names(pack.catalog, games)


def measure(pack, names):
    collisions = {q: matches for q in COMMON if (matches := names.match(q))}
    summary = {"false_positive": len(collisions), "collisions": collisions, "exact_titles": {}}
    for condition, pattern in PATTERNS.items():
        misses = []
        for app, listing in pack.catalog.items():
            title = listing.title if condition == "display" else listing.title.lower()
            if names.match(pattern.format(title)) != [app]:
                misses.append(app)
        summary["exact_titles"][condition] = {
            "matched": len(pack.catalog) - len(misses),
            "first_misses": sorted(misses)[:5],
        }
    return summary


def run():
    pack = current_pack()
    return {
        "catalog_edition": pack.revision,
        "titles": len(pack.catalog),
        "common_phrases": len(COMMON),
        "all_curated": measure(pack, promoted(pack, True)),
        "field_policy": measure(pack, promoted(pack, False)),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    report = run()
    with args.out.open("x") as file:
        json.dump(report, file, indent=2)
        file.write("\n")
    print(json.dumps(report, indent=2))
