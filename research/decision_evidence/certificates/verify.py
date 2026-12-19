"""Check a historical replay certificate with Python 3.10+ and the standard library only."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from itertools import zip_longest
from pathlib import Path
from typing import NamedTuple

VERSION = "funatlas-replay-proof-v1"
KEY = re.compile("[a-z][a-z0-9-]{0,59}")
SHA = re.compile("[0-9a-f]{64}")
Route = tuple[str, ...]


class Record(NamedTuple):
    path: Route
    menus: tuple[Route, ...]
    won: bool
    artifact: str


class Invalid(ValueError):
    """The supplied records do not establish this claim."""


def need(ok, why):
    if not ok:
        raise Invalid(why)


def distinct(items):
    result = dict(items)
    need(len(result) == len(items), "Duplicate JSON field")
    return result


def sha(value):
    body = json.dumps(
        value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False
    ).encode()
    return hashlib.sha256(body).hexdigest()


def identity(v, pattern=SHA):
    need(type(v) is str and pattern.fullmatch(v), "Invalid identifier")
    return v


def fields(obj, names):
    need(type(obj) is dict and obj.keys() == set(names.split()), "Unexpected record fields")


def commands(row):
    need(type(row) is list and 1 <= len(row) <= 24, "Invalid sequence length")
    return tuple(identity(v, KEY) for v in row)


def parse(item):
    fields(item, "path menus won artifact")
    path = commands(item["path"])
    menus = item["menus"]
    need(type(menus) is list and len(menus) == len(path), "Missing menu")
    need(type(item["won"]) is bool, "Missing terminal result")
    return Record(path, tuple(commands(m) for m in menus), item["won"], identity(item["artifact"]))


def step(original, path):
    return next(i for i, (x, y) in enumerate(zip_longest(original, path), 1) if x != y)


def difference(original, path):
    return sum(x != y for x, y in zip_longest(original, path))


def establish(original: Route, witness: Route, priority: str, value: int, observations):
    """Independent proof rule. No game, planner, target path list or prior proof is loaded."""
    menus = {}
    endings = {}
    artifacts = set()
    for item in observations:
        path = item.path
        need(path not in endings and item.artifact not in artifacts, "Duplicate ending or artifact")
        artifacts.add(item.artifact)
        for i, row in enumerate(item.menus):
            prefix = path[:i]
            options = frozenset(row)
            need(len(row) == len(options) and path[i] in options, "Invalid menu or illegal action")
            need(
                prefix not in endings and menus.setdefault(prefix, options) == options,
                "Inconsistent route",
            )
        need(path not in menus, "Ending is also a decision")
        endings[path] = item.won
    need(len(menus) + len(endings) <= 16384, "Too many positions")
    need(endings.get(original) is False, "No losing original")
    need(endings.get(witness) is True, "No winning alternative")
    if priority == "latest":
        need(step(original, witness) == value, "Wrong first change")
        same = original[:value]

        def better(path):
            return path[:value] == same

        possible = better
    elif priority == "fewest":
        need(difference(original, witness) == value, "Wrong edit count")

        def better(path):
            return difference(original, path) < value

        def possible(prefix):
            # An unknown branch could still match every remaining original button.
            return difference(original[: len(prefix)], prefix) < value
    else:
        raise Invalid("Unknown priority")
    for path, won in endings.items():
        need(not won or not better(path), "An observed win beats the claim")
    # Every unvisited route diverges from the observed tree at one of these edges.
    for path, menu in menus.items():
        for command in menu:
            child = (*path, command)
            if child not in menus and child not in endings:
                need(not possible(child), "An unseen branch could beat the witness")


def verify(data, *, expected=None, revision=None, scope=None):
    fields(data, "schema revision scope question head priority value original witness records")
    need(data["schema"] == VERSION, "Unknown certificate")
    identity(data["revision"])
    identity(data["head"])
    fixed = data["scope"]
    fields(fixed, "build_sha256 reset_sha256 reset goal")
    identity(fixed["build_sha256"])
    identity(fixed["reset_sha256"])
    identity(fixed["reset"], KEY)
    fields(fixed["goal"], "field op value")
    identity(fixed["goal"]["field"], KEY)
    need(
        fixed["goal"]["op"] == "eq" and fixed["goal"]["value"] is True,
        "Requires a Boolean success flag",
    )
    need(revision is None or revision == data["revision"], "Wrong brief")
    need(scope is None or sha(scope) == sha(fixed), "Different game, reset or goal")
    need(type(data["question"]) is int and 1 <= data["question"] <= 32, "Invalid question")
    need(type(data["value"]) is int and 1 <= data["value"] <= 24, "Invalid bound")
    entries = data["records"]
    need(type(entries) is list and 2 <= len(entries) <= 2048, "Wrong record count")
    rows = [parse(item) for item in entries]
    if expected is not None:
        need(sha(data) == identity(expected), "Certificate digest changed")
    establish(
        commands(data["original"]), commands(data["witness"]), data["priority"], data["value"], rows
    )
    return sha(data)


def read_json(path):
    with path.open("rb") as f:
        body = f.read(32 * 1024 * 1024 + 1)
    need(len(body) <= 32 * 1024 * 1024, "Oversized packet")
    return json.loads(body.decode("utf-8"), object_pairs_hook=distinct)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("packet", type=Path)
    cli.add_argument("--expect", help="Trusted SHA-256 of the canonical proof object")
    cli.add_argument("--revision", help="Expected brief revision")
    cli.add_argument("--scope", type=Path, help="JSON file with the expected build, reset and goal")
    args = cli.parse_args()
    try:
        data = read_json(args.packet)
        ref = read_json(args.scope) if args.scope else None
        if args.scope:
            need(type(ref) is dict, "Missing expected scope")
        receipt = verify(data, expected=args.expect, revision=args.revision, scope=ref)
    except (OSError, ValueError, RecursionError) as exc:
        cli.error(str(exc))
    print("Historically sufficient under the declared conditions.", data["priority"], data["value"])
    print(len(data["records"]), "observations. Canonical SHA-256", receipt)
    print("Check the original recordings and current dispute status separately.")
