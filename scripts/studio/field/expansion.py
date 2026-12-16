"""Replay alternative orders of a fixed supplemental sample using only the standard library."""

import argparse
import csv
import json
from dataclasses import dataclass
from fractions import Fraction
from hashlib import sha256
from pathlib import Path
from statistics import mean

POLICIES = ("popularity", "listing", "yield", "gap")
LIMITS = (1000, 5000, 10000, 25000)
PLAN = "3ac1db7d34542036b4b94e8d7960c8ed75d1a87f999c076133e30e3d9867b3ad"


@dataclass(frozen=True)
class Package:
    """Only fields available before reading any of the supplemental passages."""

    app: int
    volume: int
    clear: int
    windows: int
    documents: int
    topics: int
    passages: int

    def order(self, seed=0):
        return sha256(f"FunAtlas/v04/expansion/{seed}/{self.app}".encode()).digest()

    def priority(self, policy):
        if policy == "popularity":
            return (-self.volume,)
        if policy == "listing":
            return -self.clear, -self.volume
        rate = Fraction(self.documents, self.windows) if self.windows else 0
        if policy == "yield":
            return (-rate,)
        if policy == "gap":
            missing = max(10 - self.documents, 3 - self.topics, 0)
            return missing == 0, missing, -rate
        raise ValueError("Unknown selection rule")

    @property
    def qualified(self):
        return self.documents >= 10 and self.topics >= 3


@dataclass(frozen=True)
class Outcome:
    notes: int
    added_documents: int
    added_topics: int
    units: int


def load(path):
    results = {}
    seen = set()
    with path.open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream, delimiter="\t"):
            entry = Package(**{k: int(row[k]) for k in Package.__annotations__})
            outcome = Outcome(**{k: int(row[k]) for k in Outcome.__annotations__})
            if entry.app in seen:
                raise ValueError("Repeated game")
            seen.add(entry.app)
            if not (
                entry.app > 0
                and entry.clear in {0, 1}
                and entry.volume >= -1
                and 0 <= entry.documents <= entry.windows
                and entry.topics >= 0
                and 0 <= outcome.added_documents <= outcome.notes <= entry.passages
                and outcome.added_topics >= 0
                and outcome.units >= 0
                and (entry.passages or not outcome.units)
            ):
                raise ValueError("Inconsistent first pass or supplement")
            if entry.passages:
                results[entry.app] = entry, outcome
    if not results:
        raise ValueError("No packages to replay")
    return results


def choose(ordered, limit):
    """Skip oversize packages. Do not stop until all games have had a chance to fit."""
    for package in ordered:
        if package.passages <= limit:
            yield package
            limit -= package.passages


def score(selected, results):
    passages = units = notes = added_topics = first = new = clear = 0
    for package in selected:
        row = results[package.app][1]
        passages += package.passages
        notes += row.notes
        units += row.units
        added_topics += row.added_topics
        first += int(package.documents == 0 and row.notes > 0)
        if (
            not package.qualified
            and package.documents + row.added_documents >= 10
            and package.topics + row.added_topics >= 3
        ):
            new += 1
            clear += package.clear
    return {
        "passages": passages,
        "packages": len(selected),
        "retained_review_notes": notes,
        "new_game_topics": added_topics,
        "first_review": first,
        "newly_qualified": new,
        "newly_qualified_clear": clear,
        "estimated_cny": units / 100_000_000,
    }


def compare(path):
    results = load(path)
    games = [entry for entry, _ in results.values()]
    orders = {name: sorted(games, key=lambda g: (g.priority(name), g.order())) for name in POLICIES}
    shuffled = [sorted(games, key=lambda g: g.order(seed)) for seed in range(1, 101)]
    by_cap = {}
    for cap in LIMITS:
        actual = {name: score(list(choose(order, cap)), results) for name, order in orders.items()}
        controls = [score(list(choose(order, cap)), results) for order in shuffled]
        range_of_counts = [row["newly_qualified"] for row in controls]
        by_cap[str(cap)] = {
            **actual,
            "shuffled_mean": {k: round(mean(row[k] for row in controls), 8) for k in controls[0]},
            "shuffled_newly_qualified_range": [min(range_of_counts), max(range_of_counts)],
        }
    return {"plan_sha256": PLAN, "full": score(games, results), "by_cap": by_cap}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--table", type=Path, default=Path(__file__).with_name("expansion.tsv"))
    print(json.dumps(compare(parser.parse_args().table), indent=2, sort_keys=True))
