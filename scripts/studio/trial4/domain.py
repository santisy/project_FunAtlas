"""Build and verify the finite flight deck before showing it to a player."""

import json
import re
import shutil
from collections import Counter
from functools import cache
from pathlib import Path
from tempfile import TemporaryDirectory

from funatlas.studio.reader import no_duplicates

from ..arena_site import read, sha
from ..host import digest, verify
from ..isolation import ROOT, binary, inside, isolate
from ..portable import b64

HERE = Path(__file__).parent
INPUT = ROOT / "eval/v04/trials"
REPORTS = ROOT / "docs/v04/trials"
PAIRS = ("creation", "revision")
ART = ("sky", "ship", "cards")
SEEDS = (733, 1991)
WIDTHS = (3, 3, 2, 3, 3, 3)
GOAL = 22
TOTAL = 486
ORIGINAL = (("Glide", 0), ("Sprint", 4), ("Lift", 2), ("Tailwind", 1), ("Storm Run", 5))


def embedded(data):
    """A data block cannot terminate its script or introduce markup."""
    text = json.dumps(data, ensure_ascii=True, separators=(",", ":"))
    return text.replace("<", r"\u003c").replace(">", r"\u003e").replace("&", r"\u0026")


def page(data=None, *, paired=False):
    """All modes use the same renderer. Only the isolated maker can execute route.js."""
    html = (HERE / "index.html").read_text()
    styles = (HERE / "game.css").read_text()
    controller = (HERE / "game.js").read_text()
    if paired:
        styles += (HERE / "app.css").read_text()
        for name in ("journal.js", "ballot.js", "app.js"):
            controller += (HERE / name).read_text()
        manifest = read(INPUT / "web/manifest.json")
        for name in ART:
            original = (INPUT / "assets" / f"{name}.png").read_bytes()
            web = (INPUT / "web" / f"{name}.webp").read_bytes()
            verify(manifest[name] == {"png": sha(original), "webp": sha(web)}, "Artwork drift")
            styles = styles.replace(f"assets/{name}.png", "data:image/webp;base64," + b64(web))
    else:
        controller += (HERE / "start.js").read_text()
    source = '<script src="route.js"></script>' if data is None else ""
    return (
        html.replace("/* styles */", styles)
        .replace("/* controller */", controller)
        .replace("<!-- rule preview -->", source)
        .replace(
            'id="data" type="application/json">null',
            'id="data" type="application/json">' + embedded(data),
        )
    )


def checker(pair):
    code = (HERE / "check.cjs").read_text()
    if pair == "revision":
        return code.replace(
            "const original = null;", "const original = " + embedded(ORIGINAL) + ";"
        )
    return code


def artwork(chart, seed, path):
    return [
        (chart["cards"][i]["name"], chart["cards"][i]["art"])
        for i in chart["skies"][str(seed)][path]["cards"]
    ]


def check_artwork(chart):
    """Revisions change interactions while fixing card identity and placement."""
    for seed in SEEDS:
        for path in paths():
            if len(path) == 6:
                continue
            if len(path) == 2:
                expected = ORIGINAL[3:]
            elif len(path) < 2:
                expected = ORIGINAL[:3]
            else:
                expected = (*ORIGINAL[:2], ORIGINAL[3 + int(path[2])])
            verify(artwork(chart, seed, path) == list(expected), "Reassigned draft illustration")


def compile_route(source: Path, *, pair=None):
    """Run the same Node checker in a fresh, networkless, key-free, read-only workspace."""
    verify(not source.is_symlink() and source.stat().st_size < 48000, "Invalid route.js")
    with TemporaryDirectory() as temp:
        work = Path(temp)
        shutil.copyfile(source, work / "route.js")
        (work / "check.cjs").write_text(checker(pair))
        prefix = isolate([(binary("node"), "/opt/bin/node"), (work, "/game")])
        compiled = inside(
            prefix, "node", "--max-old-space-size=128", "check.cjs", "--json", timeout=20
        )
    chart = json.loads(compiled.stdout, object_pairs_hook=no_duplicates)
    validate(chart)
    if pair == "revision":
        check_artwork(chart)
    return chart


def paths():
    level = [""]
    yield from level
    for width in WIDTHS:
        level = [p + str(i) for p in level for i in range(width)]
        yield from level


def _line(text, limit):
    return (
        isinstance(text, str)
        and text.strip() == text
        and 0 < len(text) <= limit
        and not re.search(r"[<>|\x00-\x1f\u2028\u2029]", text)
        and all(len(word) <= 15 for word in text.split())
    )


def _number(value, end):
    return type(value) is int and 0 <= value < end


def validate(chart):
    """Independently check saved data, including every legal state and both weather variants."""
    verify(set(chart) == {"cards", "tips", "skies"}, "Unknown chart format")
    verify(set(chart["skies"]) == {str(seed) for seed in SEEDS}, "Wrong forecasts")
    cards, tips = chart["cards"], chart["tips"]
    verify(isinstance(tips, list) and all(_line(t, 68) for t in tips), "Invalid hint")
    verify(isinstance(cards, list), "Missing cards")
    for card in cards:
        verify(
            set(card) == {"name", "art", "note"}
            and _line(card["name"], 14)
            and _number(card["art"], 6)
            and _line(card["note"], 34),
            "Bad card data",
        )
    for nodes in chart["skies"].values():
        verify(set(nodes) == set(paths()), "Missing or extra decision path")
        for path, data in nodes.items():
            n = len(path)
            km, fuel = data["km"], data["fuel"]
            hand = data["cards"]
            verify(
                set(data) == {"km", "fuel", "cards", "tip"}
                and _number(km, 41)
                and _number(fuel, 10)
                and _number(data["tip"], len(tips))
                and isinstance(hand, list)
                and len(hand) == (WIDTHS[n] if n < len(WIDTHS) else 0)
                and all(_number(i, len(cards)) for i in hand),
                "Malformed state",
            )
            verify(n == 6 or km < GOAL, "Premature finish")
            for field in ("name", "art"):
                verify(len({cards[i][field] for i in hand}) == len(hand), "Duplicate card")
            if n == 0:
                verify((km, fuel) == (0, 4), "Wrong opening balance")
                continue
            prev = nodes[path[:-1]]
            if n == 3:
                verify((km, fuel) == (prev["km"], prev["fuel"]), "Free pick changed counters")
            else:
                verify(1 <= km - prev["km"] <= 9, "Invalid flight distance")
            if 3 <= n < 6:
                offers = [cards[i] for i in nodes[path[:2]]["cards"]]
                add, skip = offers[int(path[2])], offers[1 - int(path[2])]
                verify(
                    any(all(cards[i][k] == add[k] for k in ("name", "art")) for i in hand)
                    and all(cards[i]["name"] != skip["name"] for i in hand),
                    "Wrong deck after upgrade",
                )
        tree = Tree(nodes)
        for i in range(3):
            verify(0 < tree.wins(str(i)) < TOTAL // 3, "Opening has no choice of outcome")
        for i in range(2):
            wins = sum(tree.wins(p) for p in nodes if len(p) == 3 and int(p[2]) == i)
            verify(0 < wins < TOTAL // 2, "Upgrade has no choice of outcome")
        verify(tree.affected_by_upgrade(), "Drafting never changes the outcome")
    primary, alternate = (chart["skies"][str(s)] for s in SEEDS)
    verify(
        any(primary[p][key] != alternate[p][key] for p in primary for key in ("km", "fuel")),
        "Same forecast",
    )


class Tree:
    """All possible continuations, with no claim about the likelihood of a player's choices."""

    def __init__(self, nodes):
        self.nodes = nodes
        self.wins = cache(self._wins)

    def children(self, path):
        return [path + str(i) for i in range(len(self.nodes[path]["cards"]))]

    def _wins(self, path):
        if len(path) == 6:
            return int(self.nodes[path]["km"] >= GOAL)
        return sum(self.wins(p) for p in self.children(path))

    def witness(self, prefix, won=True):
        for path in sorted(self.nodes):
            if len(path) == 6 and path.startswith(prefix) and bool(self.wins(path)) == won:
                return path
        raise ValueError("No witness for requested ending")

    def point_of_no_return(self, path):
        return next((i for i in range(1, len(path) + 1) if not self.wins(path[:i])), None)

    def affected_by_upgrade(self):
        """Count pairs of initial flights with some ending affected by the upgrade."""
        return len(
            {
                p[:2]
                for p in self.nodes
                if len(p) == 6 and p[2] == "0" and self.wins(p) != self.wins(p[:2] + "1" + p[3:])
            }
        )

    def checks(self):
        decisive = 0
        greedy = 0
        for path in self.nodes:
            children = self.children(path)
            if not children or not self.wins(path):
                continue
            choices = [self.wins(p) for p in children]
            decisive += min(choices) == 0
            if len(path) != 2:
                distance = [self.nodes[p]["km"] for p in children]
                greedy += any(
                    k == max(distance) and not n for k, n in zip(distance, choices, strict=True)
                ) and any(k < max(distance) and n for k, n in zip(distance, choices, strict=True))
        loss_at = Counter(
            self.point_of_no_return(path)
            for path in self.nodes
            if len(path) == 6 and not self.wins(path)
        )
        return {
            "states": len(self.nodes),
            "terminal": TOTAL,
            "won": self.wins(""),
            "lost": TOTAL - self.wins(""),
            "firstIrreversible": {str(i): loss_at[i] for i in range(1, 7)},
            "decisiveStates": decisive,
            "costlyFastChoices": greedy,
            "upgradePositionsWithChangedEnding": self.affected_by_upgrade(),
            "winningOpenings": [self.wins(str(i)) for i in range(3)],
            "win": self.witness(""),
            "loss": self.witness("", False),
        }


def proof(chart):
    validate(chart)
    return {
        "digest": digest(chart),
        "routes": {seed: Tree(nodes).checks() for seed, nodes in chart["skies"].items()},
    }
