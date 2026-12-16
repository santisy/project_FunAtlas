"""Measure what each sample contributes using just the two public ledgers and the retained rows."""

import argparse
import csv
import json
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path


def lines(path):
    with path.open(encoding="utf-8") as stream:
        for line in stream:
            yield json.loads(line)


def rate(n, d):
    return round(1000 * n / d, 2) if d else None


def sample_label(row):
    if row["stage"] == "casual":
        return "depth" if row["depth"] else "light"
    return row["stage"]


@dataclass
class Sample:
    planned: set[int] = field(default_factory=set)
    candidates: Counter = field(default_factory=Counter)
    players: Counter = field(default_factory=Counter)
    developers: Counter = field(default_factory=Counter)
    topics: set = field(default_factory=set)
    accounts: Counter = field(default_factory=Counter)

    def add(self, row):
        app, note, source = row["app"], row["note"], row["source"]
        if source["channel"] == "announcement":
            self.developers[app] += 1
            return
        self.players[app] += 1
        self.topics.update((app, topic) for topic in note["topics"])
        if source["channel"] == "review":
            self.accounts[source.get("recommended"), note["experience"]["stance"]] += 1

    def summary(self):
        seen = self.players.keys() | self.developers.keys()
        n = self.candidates.total()
        retained = self.players.total() + self.developers.total()
        up, down = (True, "negative"), (False, "positive")
        return {
            "games_in_plan": len(self.planned),
            "games_with_candidates": len(self.candidates),
            "games_with_notes": len(seen),
            "games_with_player_notes": len(self.players),
            "games_with_both": len(self.players.keys() & self.developers.keys()),
            "candidates": n,
            "player_notes": self.players.total(),
            "developer_notes": self.developers.total(),
            "retained_per_1000_candidates": rate(retained, n),
            "game_topic_pairs_in_player_notes": len(self.topics),
            "reviews": self.accounts.total(),
            "binary_stance_and_vote": sum(
                n
                for (rec, stance), n in self.accounts.items()
                if rec is not None and stance in {"positive", "negative"}
            ),
            "recommended_negative": self.accounts[up],
            "not_recommended_positive": self.accounts[down],
        }


def added(before: Sample, extra: Sample):
    """Compare sets within the same release. These are descriptive differences."""
    players = before.players + extra.players
    developers = before.developers + extra.developers
    first = extra.players.keys() - before.players.keys()
    new_topics = extra.topics - before.topics
    previous = before.players.keys() & before.developers.keys()
    return {
        "additional_games_with_player_notes": len(first),
        "additional_games_with_both": len((players.keys() & developers.keys()) - previous),
        "additional_game_topic_pairs": len(new_topics),
        "additional_game_topic_pairs_on_previously_covered_games": sum(
            app in before.players for app, _ in new_topics
        ),
        "games_reaching_ten_player_notes": sum(
            before.players[app] < 10 <= total for app, total in players.items()
        ),
        "games_at_ten_before": sum(n >= 10 for n in before.players.values()),
        "games_at_ten_after": sum(n >= 10 for n in players.values()),
    }


def contribution(base: Sample, extra: Sample) -> dict:
    """What would be absent if only base survived? Count games once per topic."""
    return {
        "base_reviews": base.players.total(),
        "additional_reviews": extra.players.total(),
        "base_games": len(base.players),
        "additional_games": len(extra.players.keys() - base.players.keys()),
        "base_game_topics": len(base.topics),
        "additional_game_topics": len(extra.topics - base.topics),
        "overlapping_game_topics": len(extra.topics & base.topics),
    }


def review_bucket(sample: str) -> str | None:
    if sample in {"patch", "discussion"}:
        return None
    language, vote = sample.replace("-recent-", "-").split("-")
    if language not in {"en", "zh"} or vote not in {"up", "down"}:
        raise ValueError("Unknown review stratum")
    return f"{language}-{vote}"


class ReviewBreakdown:
    """Separate review sampling labels from the votes known to a published record."""

    def __init__(self):
        self.eligible = Counter()
        self.sampled = Counter()
        self.by_bucket = defaultdict(Sample)
        self.by_language = defaultdict(Sample)
        self.by_vote = defaultdict(Sample)

    def plan(self, row: dict) -> None:
        # The supplement selects from the original frame. Count it once.
        if row["stage"] != "supplement":
            for sample, size in row["eligible"].items():
                if bucket := review_bucket(sample):
                    self.eligible[bucket] += size

    def candidate(self, sample: str) -> None:
        if bucket := review_bucket(sample):
            self.sampled[bucket] += 1

    def retained(self, row: dict) -> None:
        source = row["source"]
        if source["channel"] != "review":
            return
        bucket = review_bucket(row["sample"])
        language = source["language"]
        vote = source.get("recommended")
        expected = {"english": "en", "schinese": "zh"}[language]
        if (
            not bucket
            or not bucket.startswith(expected)
            or (vote is not None and vote != bucket.endswith("-up"))
        ):
            raise ValueError("Review and sampling stratum disagree")
        self.by_bucket[bucket].add(row)
        self.by_language[language].add(row)
        stance = row["note"]["experience"]["stance"]
        if vote is not None and stance in {"positive", "negative"}:
            self.by_vote[stance, vote].add(row)

    def summary(self) -> dict:
        cells = {}
        for label in sorted(self.eligible.keys() | self.sampled.keys()):
            sample = self.by_bucket[label]
            pool, drawn = self.eligible[label], self.sampled[label]
            n = sample.players.total()
            if not 0 <= n <= drawn <= pool:
                raise ValueError("Review counts exceed the sampling frame")
            cells[label] = {
                "eligible_windows": pool,
                "candidates": drawn,
                "retained": n,
                "retained_per_1000_candidates": rate(n, drawn),
                "games": len(sample.players),
                "without_source_vote": sum(
                    k for (vote, _), k in sample.accounts.items() if vote is None
                ),
            }
        en, zh = self.by_language["english"], self.by_language["schinese"]
        return {
            "by_sampling_bucket": cells,
            "schinese_over_english": contribution(en, zh),
            "english_over_schinese": contribution(zh, en),
            "criticism_in_recommended_over_not_recommended": contribution(
                self.by_vote["negative", False], self.by_vote["negative", True]
            ),
            "praise_in_not_recommended_over_recommended": contribution(
                self.by_vote["positive", True], self.by_vote["positive", False]
            ),
        }


def measure(ledger: Path, field_dir: Path):
    """The field rows omit Wikipedia and legacy editions by construction."""
    plans, expected = {}, Counter()
    stages = defaultdict(Sample)
    steam = Sample()
    reviews = ReviewBreakdown()
    for row in lines(ledger / "sampling.jsonl"):
        reviews.plan(row)
        stage, app = row["stage"], row["app"]
        label = sample_label(row)
        if (stage, app) in plans:
            raise ValueError("Duplicate sampling plan")
        plans[stage, app] = label
        stages[label].planned.add(app)
        expected[stage, app] = row["candidates"]
    remaining = {}
    for row in lines(field_dir / "observations.jsonl"):
        key = row["note"]["key"]
        if key in remaining:
            raise ValueError("Duplicate observation")
        remaining[key] = row
    seen = Counter()
    with (ledger / "decisions.tsv").open(encoding="utf-8", newline="") as stream:
        for decision in csv.DictReader(stream, delimiter="\t"):
            reviews.candidate(decision["sample"])
            key, stage, app = decision["key"], decision["stage"], int(decision["app"])
            seen[stage, app] += 1
            group = stages[plans[stage, app]]
            group.candidates[app] += 1
            if decision["outcome"] != "published":
                continue
            row = remaining.pop(key, None)
            if not row or row["app"] != app or row["sample"] != decision["sample"]:
                raise ValueError("Mismatched observation")
            group.add(row)
            reviews.retained(row)
            if stage != "forum":
                steam.add(row)
    if remaining or seen != expected:
        raise ValueError("Unreconciled sample totals")
    if stages["steam"].planned != stages["supplement"].planned:
        raise ValueError("Incomparable deckbuilder populations")
    return {
        "samples": {k: s.summary() for k, s in sorted(stages.items())},
        "supplement_over_original": added(stages["steam"], stages["supplement"]),
        "discussions_over_all_steam": added(steam, stages["forum"]),
        "reviews": reviews.summary(),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ledger", type=Path, default=Path("audit"))
    parser.add_argument("--field", type=Path, default=Path("field"))
    args = parser.parse_args()
    print(json.dumps(measure(args.ledger, args.field), indent=2, sort_keys=True))
