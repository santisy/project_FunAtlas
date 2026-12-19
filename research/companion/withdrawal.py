"""Describe which document removals still left the writer other reading material."""

import json
from collections import Counter

from . import conditional, run
from .conditional import unpack
from .meter import HERE, digest, read
from .protocol import require

ARMS = ("unaided", "plain", "companion", "withheld")


def partition(packet, outcomes, task):
    """Reuse the original grades. Pair inputs by task and compare full request digests."""
    require(task in {"fact", "player"}, "Invalid task")
    rows = [c for c in packet["inputs"]["cases"] if c.get("test", "player") == task]
    cases = {c["task"]["id"]: c["arms"] for c in rows}
    genres = {c["task"]["id"]: c["task"]["genre"] for c in rows}
    require(len(rows) == len(cases), "Repeated case")
    scores = {r["id"]: r["arms"] for r in outcomes}
    require(cases.keys() == scores.keys() and len(scores) == len(outcomes), "Changed set")
    stages = {task + "-" + name for name in ARMS}
    writers = [r for r in packet["receipts"] if r["stage"] in stages]
    receipts = {(r["id"], r["stage"].removeprefix(task + "-")): r["reply"] for r in writers}
    require(len(writers) == len(receipts), "Repeated receipt")
    require(set(receipts) == {(q, a) for q in cases for a in ARMS}, "Missing receipt")

    def summary(ids):
        def passes(q, arm):
            grade = scores[q][arm]
            return grade["match"] if task == "player" else grade["status"] == "correct"

        return {
            "n": len(ids),
            "ids_sha256": digest(sorted(ids)),
            "groups": dict(sorted(Counter(genres[q] for q in ids).items())),
            "hits": {arm: sum(passes(q, arm) for q in ids) for arm in ARMS},
        }

    def same(q, left, right, field="input_sha256"):
        return receipts[q, left][field] == receipts[q, right][field]

    empty, retained, equal, full = [], [], [], []
    for q, arms in cases.items():
        before, after = (len(arms[arm]["rows"]) for arm in ("companion", "withheld"))
        require(before > 0 and not arms["unaided"]["rows"], "Unexpected context")
        require((after == 0) == same(q, "unaided", "withheld"), "Unexpected masking")
        (retained if after else empty).append(q)
        if after == before:
            equal.append(q)
            if after == 4:
                full.append(q)

    def overlap(left, right):
        ids = [q for q in cases if same(q, left, right)]
        return {
            "same_request": len(ids),
            "also_same_reply_text": sum(same(q, left, right, "content") for q in ids),
        }

    return {
        "all": summary(cases),
        "empty_after_removal": summary(empty),
        "other_notes_remain": summary(retained),
        "same_note_count": summary(equal),
        "four_notes_in_both": summary(full),
        "unaided_vs_withheld": overlap("unaided", "withheld"),
        "plain_vs_companion": overlap("plain", "companion"),
    }


def report():
    fact = unpack(HERE / "study.json.gz")
    player = unpack(HERE / "players.json.gz")
    a = run.verify(fact)
    b = conditional.verify(player)
    require(a == read(HERE / "results.json"), "Primary results changed")
    require(b == read(HERE / "player-results.json"), "Player results changed")
    return {
        "fact": partition(fact, a["per_item"]["facts"], "fact"),
        "player": partition(player, b["per_item"], "player"),
    }


if __name__ == "__main__":
    print(json.dumps(report(), indent=2))
