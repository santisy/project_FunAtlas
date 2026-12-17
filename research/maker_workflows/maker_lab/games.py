"""Six tiny playable systems. A preset and a two-move prefix fully specify a replay.

A single implementation drives the maker's public traces, the game exports and
the additional stress cases. Assessment lives in a separate module.
"""

from __future__ import annotations

from dataclasses import dataclass
from itertools import product
from random import Random

from research.maker_workflows.architecture.common import GENRES, check, digest

CODES = "ABCDEFGH"
SIGNALS = ("deckbuilder", "puzzle", "arcade")
TURNS = (0, 1)
VISIBLE = 10
MORE = 8


@dataclass(frozen=True)
class System:
    name: str
    pitch: str
    actions: tuple[str, str, str]
    extra: tuple[str, str]
    knobs: tuple[str, str]
    shifts: tuple[str, str]
    concern: str


GAMES = {
    "deckbuilder": System(
        "Thorn Letters",
        "A duel. Bank armor or ink, then play one attack. Break the seal and survive the thorn "
        "counter together. A cursed attack is blocked. The herald and card icon give tells.",
        ("Quill", "Blot", "Stab"),
        ("Plate", "Ink"),
        ("early tell", "card icon"),
        (
            "A new enemy deals one less damage but needs one extra seal hit.",
            "The ink card now absorbs a thorn, but the enemy has tougher thorns.",
        ),
        "Can players use enemy intent to plan a combo without making defense automatic?",
    ),
    "puzzle": System(
        "Clockwork Orchard",
        "Lock a red or gold gear, then turn the orchard ring zero, one or two clicks. "
        "An apple drops through either open chute. The start dial and final dial offer clues.",
        ("Stay", "Once", "Twice"),
        ("Red", "Gold"),
        ("start dial", "final dial"),
        (
            "Gold now moves back one instead of forward two. Red keeps spinning forwards.",
            "A closed chute now leaves just one exit.",
        ),
        "When do puzzle clues help someone plan a move instead of just trying every option?",
    ),
    "arcade": System(
        "Cloud Skates",
        "Take a short or a long jump, then steer once to land in a free lane. A wind flag "
        "shows before takeoff. A moving shadow appears in midair. Side lanes wrap around.",
        ("Left", "Line", "Right"),
        ("Hop", "Leap"),
        ("wind flag", "shadow"),
        (
            "Landing a long jump now adds one lane of rightward drift.",
            "A gust on a short jump now pushes backwards instead of forwards.",
        ),
        "Can early warning cues help players steer around a hazard during a jump?",
    ),
    "management": System(
        "Parcel Picnic",
        "Staff one service counter for a shift. Bulk loads quickly, Care packs gently and "
        "Relay can trade throughput for intact parcels as demand changes.",
        ("Bulk", "Relay", "Care"),
        ("shipped", "intact"),
        ("sorting slots", "padding rolls"),
        (
            "Oversized parcels now take one more slot to load.",
            "Relay bags now consume one more padding roll.",
        ),
        "When does trading speed for service quality keep a management game interesting?",
    ),
    "idle": System(
        "Dew Loom",
        "Set a loom before going offline. Spin sells thread, Sow stocks bulbs and Split "
        "divides work between them. Growth may hit a storage cap during the break.",
        ("Spin", "Split", "Sow"),
        ("sales", "bulbs"),
        ("shelf width", "watering cycles"),
        (
            "The break is one tick longer. The buyer now caps sales two units earlier.",
            "A new bulb bin adds two places but consumes the first tick.",
        ),
        "Do players enjoy upgrading offline production when storage fills up during a break?",
    ),
    "tabletop": System(
        "Aviary Auction",
        "Commit to an auction before two dice land. Bid for plumage, collect nesting material "
        "or hedge. The sum and doubles change what a bid returns.",
        ("Bid", "Hedge", "Nest"),
        ("plumes", "straw"),
        ("bid tokens", "nest tokens"),
        (
            "A high roll now needs a total of nine instead of seven.",
            "Doubles now double the hedge bonus instead of the nest bonus.",
        ),
        "Can committing before dice are rolled leave a meaningful safe versus risky choice?",
    ),
}
check(set(GAMES) == set(GENRES), "One game per genre")


def _rng(key, *parts):
    return Random(digest([key, *parts]))


@dataclass(frozen=True)
class Board:
    genre: str
    key: str
    change: int
    presets: dict[str, tuple[int, int]]
    deals: tuple[tuple[int, int, int], ...]

    @property
    def system(self):
        return GAMES[self.genre]

    @property
    def signals(self):
        return self.genre in SIGNALS


def board(seed: str, genre: str, block: int):
    key = digest([seed, genre, block])
    rng = _rng(key, "setup")
    specs = rng.sample(list(product(range(3), repeat=2)), len(CODES))
    if genre not in SIGNALS:
        specs = [(x + 1, y + 1) for x, y in specs]
    if genre == "tabletop":
        pool = list(product(range(1, 7), repeat=2))
        deals = [(x, y, int(x == y)) for x, y in pool]
    else:
        deals = list(product(range(4), range(4), range(3)))
    samples = _rng(key, "deals").sample(deals, VISIBLE + MORE)
    return Board(genre, key, rng.randrange(2), dict(zip(CODES, specs, strict=True)), tuple(samples))


def _duel(deal, shift, setup, finish):
    x, y, z = deal
    attack, armor = ((3, 0), (2, 1), (1, 2))[finish]
    seal = x + 1 + int(shift == 1)
    thorn = max(0, y + int(shift == 2) - int(shift == 1))
    attack += int(setup == 1) + int(z == finish)
    if (z + setup + 1) % 3 == finish:
        return False
    armor += 2 if setup == 0 else int(shift == 2)
    return attack >= seal and armor >= thorn


def _orchard(deal, shift, setup, finish):
    start, path, offset = deal
    speed = 1 if not setup else (-1 if shift == 1 else 2)
    landing = (start + speed * finish + setup) % 4
    extra = path if shift == 2 else (path + 1 + offset) % 4
    return landing in (path, extra)


def _skates(deal, shift, setup, finish):
    lane, obstacle, gust = deal
    drift = gust * (2 if setup else (-1 if shift == 2 else 1))
    landing = (lane + finish - 1 + drift + int(setup == 1 and shift == 1)) % 4
    return landing not in (obstacle, (obstacle + 1 + setup) % 4)


def _parcel(deal, shift, knobs):
    x, y, z = deal
    slots, padding = knobs
    demand = 6 + x + z
    bulk = min(demand, 7 + slots - int(shift == 1))
    care = min(demand, 4 + padding - int(shift == 1))
    relay = min(demand, 5 + slots + int(z > 0) - int(shift == 1))
    return (
        (bulk, max(0, bulk - 3 - y + padding)),
        (relay, max(0, relay - max(0, y + z - padding + int(shift == 2)))),
        (care, care),
    )


def _dew(deal, shift, knobs):
    x, y, z = deal
    shelf, water = knobs
    ticks = 3 + x + int(shift == 1) - int(shift == 2)
    limit = 8 + shelf + y - 2 * int(shift == 1)
    space = 7 + z + water + 2 * int(shift == 2)
    return tuple(
        (
            min(limit, ticks * rate + (shelf if rate != 2 else water - 2)),
            min(space, (4 - rate) * ticks + (water if rate != 2 else shelf - 2)),
        )
        for rate in (3, 2, 1)
    )


def _auction(deal, shift, knobs):
    a, b, pair = deal
    bid, nest = knobs
    high = int(a + b >= (9 if shift == 1 else 7))
    return (
        (5 + 3 * high + 2 * bid, 2 + a % 2),
        (4 + bid + b % 3 + high, 4 + nest + pair * (1 + int(shift == 2))),
        (2 + b % 2, 6 + 2 * nest + pair * (2 - int(shift == 2))),
    )


def observe(game: Board, version: int, code: str, case: int, prefix: tuple[str, ...]):
    """Replay the move sequence. Only two public observations are available to the player."""
    check(version in TURNS and code in CODES and 0 <= case < len(game.deals), "Unknown game")
    data = game.system
    deal, settings = game.deals[case], game.presets[code]
    shift = (game.change + 1) * version
    if game.signals:
        x, y, z = deal
        early, late = settings
        if not prefix:
            first = (x % 2, y % 2, z)[early]
            return f"start{first}", data.extra
        setup = data.extra.index(prefix[0])
        if len(prefix) == 1:
            # The selected setup remains visible on screen. Earlier cues disappear.
            clue = (x // 2, (y + setup * z) % 3, (x - y + z + setup) % 3)[late]
            return f"{prefix[0]}{clue}", data.actions
        check(len(prefix) == 2, "Duel, jump or puzzle is over")
        finish = data.actions.index(prefix[-1])
        return {"deckbuilder": _duel, "puzzle": _orchard, "arcade": _skates}[game.genre](
            deal, shift, setup, finish
        )
    if not prefix:
        return "choose", data.actions
    check(len(prefix) == 1, "Outcome already determined")
    action = data.actions.index(prefix[0])
    return {"management": _parcel, "idle": _dew, "tabletop": _auction}[game.genre](
        deal, shift, settings
    )[action]
