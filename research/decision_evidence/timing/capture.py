"""Parse visible noodle menus and orders, without relying on internal card or player state."""

from __future__ import annotations

import gzip
import json
import re
from collections import Counter
from dataclasses import dataclass

from ..questions.study import BASE
from ..secondary import digest, require

PIN = "0e00a7af2cfc558449aeef2c26bcaeb118dd7d63bc8ae6fac0ae19dd66846cfa"
VARIANTS = ("spoon", "neighbors")
RECIPES = {
    "spoon": (("Noodles", "Egg", "Broth"), ("Noodles", "Fish cake", "Scallion", "Broth")),
    "neighbors": (
        ("Egg", "Egg", "Scallion", "Chili"),
        ("Fish cake", "Fish cake", "Scallion", "Chili"),
    ),
}
CATS = ("Miso", "Nori")
SERVED = re.compile(r"([A-Za-z ]+) for (Miso|Nori) \((new match|extra)\)")
SPOON = re.compile(r"(.+), (.+)\. Next on the spoon: ([A-Za-z ]+)\.")
SWAP = re.compile(
    r"(\d)\. Give (.+?) to Miso and (.+?) to Nori, then swap cards (\d) and (\d)\.(.*)"
)
EXTRAS = re.compile(r" This is (an extra|too many extras) for (Miso|Nori)\.")


@dataclass(frozen=True)
class Board:
    needed: tuple[tuple[str, ...], tuple[str, ...]]
    credit: tuple[int, int]
    spoon: str | None


@dataclass(frozen=True)
class Card:
    served: tuple[str, str]
    helps: tuple[bool, bool]
    first: str


def board(rule, items):
    recipe = RECIPES[rule]
    if rule == "spoon":
        require(
            len(items) == 1 and items[0]["label"] == "The shared order", "Missing shared ticket"
        )
        text = items[0]["text"]
        split = text.index("ON THE SPOON")
        spoon = text[split + 1]
        require(text[0] == "Miso" and text[split + 3] == "Nori", "Ticket order")
        tickets = (text[1:split], text[split + 4 :])
        needs = []
        for raw, order in zip(tickets, recipe, strict=True):
            require([s for s in raw if s != "✓"] == list(order), "Spoon ingredients")
            todo = []
            for item in order:
                i = raw.index(item)
                if i == 0 or raw[i - 1] != "✓":
                    todo.append(item)
            require(len(order) - len(todo) == raw.count("✓"), "Spoon ticks")
            needs.append(tuple(todo))
    else:
        spoon = None
        needs = []
        for box, cat, order in zip(items, CATS, recipe, strict=True):
            title = box["label"]
            if title == cat + " order. Complete":
                remaining = ()
            else:
                prefix = cat + " order. Still needs "
                require(title.startswith(prefix), "Missing order status")
                remaining = tuple(title[len(prefix) :].split(", "))
            require(Counter(remaining) <= Counter(order), "Unknown order")
            require(box["text"] == [cat], "Unidentified ticket holder")
            needs.append(remaining)
    progress = tuple(len(r) - len(rest) for r, rest in zip(recipe, needs, strict=True))
    return Board(tuple(needs), progress, spoon)


def decode(rule, i, item):
    require(item["disabled"] is False, "Disabled move")
    raw = item["label"]
    if rule == "spoon":
        text = SPOON.fullmatch(raw)
        require(text, "No spoon preview")
        recipients = {}
        visible = [str(i)]
        for s in text[1], text[2]:
            match = SERVED.fullmatch(s)
            require(match, "Unrecognized spoon serving")
            food, who, kind = match.groups()
            recipients[who] = (food, kind == "new match")
            visible.extend([food, who])
        require(
            len(recipients) == 2 and visible[1] == text[3] and visible == item["text"],
            "Spoon preview",
        )
        return Card(
            tuple(recipients[cat][0] for cat in CATS),
            tuple(recipients[cat][1] for cat in CATS),
            visible[1],
        )
    text = SWAP.fullmatch(raw)
    require(
        text and text[1] == text[4] == str(i) and int(text[5]) == 1 + i % 4, "Bad neighbor preview"
    )
    extra = {m[2] for m in EXTRAS.finditer(text[6])}
    require(not EXTRAS.sub("", text[6]), "Unknown extra")
    require(
        item["text"][-5:] == [str(i), "Miso", text[2], "Nori", text[3]], "Card text disagreement"
    )
    return Card((text[2], text[3]), tuple(cat not in extra for cat in CATS), text[2])


def read_tape(rule, engine="chromium", sample=False):
    suffix = "-sample" if sample else ""
    path = BASE / f"{rule}-{engine}{suffix}.json.gz"
    return json.loads(gzip.decompress(path.read_bytes()))


def check_tape(raw, rule, *, partial=False):
    require(
        raw["build"] == PIN and raw["rule"] == rule and raw["sample"] is partial, "Unknown tape"
    )
    nodes = raw["nodes"]
    boards = {p: board(rule, r["board"]) for p, r in nodes.items()}
    cards = {
        p: [decode(rule, i, item) for i, item in enumerate(r["menu"], 1)] for p, r in nodes.items()
    }
    require(boards[""].needed == RECIPES[rule], "Opening recipe")
    marks = terminal = won = transitions = 0
    sizes = Counter()
    for p, r in nodes.items():
        require(p == "" or (p[:-1] in nodes and p[-1] in "1234"), "Unknown input")
        state = boards[p]
        sizes[str(len(p))] += 1
        menu = cards[p]
        if menu:
            require(
                len(p) < 5 and len(menu) == 4 and not r["result"] and r["left"] == 5 - len(p),
                "Illegal menu",
            )
            require(partial or all(p + str(i) in nodes for i in range(1, 5)), "Untested child")
            for i, button in enumerate(menu):
                if rule == "spoon":
                    require(r["menu"][i]["text"][3] == state.spoon, "Unserved spoon")
                else:
                    require(button.served[1] == menu[(i + 1) % 4].first, "Wrong neighbor")
        else:
            require(len(p) == 5 and r["left"] in (0, None), "Unexpected ending")
            terminal += 1
            ready = all(not needed for needed in state.needed)
            require(
                r["result"] == ("Two happy cats!" if ready else "Order incomplete"),
                "Receipt and tickets disagree",
            )
            won += int(ready)
        if not p:
            continue
        before = boards[p[:-1]]
        old = cards[p[:-1]]
        i = int(p[-1]) - 1
        pick = old[i]
        for k, food in enumerate(pick.served):
            expected = list(before.needed[k])
            helped = food in expected
            if helped:
                expected.remove(food)
            require(pick.helps[k] == helped, "Misleading preview")
            require(Counter(state.needed[k]) == Counter(expected), "Wrong item served")
            require(state.credit[k] - before.credit[k] == int(helped), "Wrong new credit")
            marks += 1
        if rule == "spoon":
            require(state.spoon == pick.first, "Spoon was not updated")
        if menu:
            expected = [v.first for v in old]
            if rule == "spoon":
                expected[i] = before.spoon
            else:
                other = (i + 1) % 4
                expected[other], expected[i] = expected[i], expected[other]
            require(expected == [v.first for v in menu], "Menu movement mismatch")
            transitions += 1
    require(
        raw["sequences"] == terminal and 6 * terminal - len(nodes) == raw["repeated"], "Visit count"
    )
    if not partial:
        require(sizes == {str(i): 4**i for i in range(6)} and won == 30, "Published totals differ")
    return dict(
        engine=raw["engine"],
        version=raw["version"],
        rule=rule,
        states=len(nodes),
        counts=dict(sizes),
        terminal=terminal,
        won=won,
        repeated=raw["repeated"],
        recipient_checks=marks,
        updates=transitions,
        observations=digest(nodes),
    )
