"""Resolve template/label conflicts before two independent source checks, never after rejection."""

import argparse
import json
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext

from funatlas.studio.reader import no_duplicates
from scripts.studio.field.decision_cloud import Decisions
from scripts.studio.field.decision_ledger import Ledger

from . import atomic
from .cards import Card, parse
from .decision_pass import PRIVATE, load
from .queue import file_hash
from .reading import Item
from .receipts import canonical, session
from .routing import verified
from .run import read_lines, save
from .short_trial import quality_gate, screen_card
from .specific import trim


def resolve(item, content):
    # A template says what kind of claim to test. It cannot establish that
    # this reading is correct. Both subsequent verifiers see the proposed type.
    try:
        row = json.loads(content, object_pairs_hook=no_duplicates)
        original = row["mode"]
        text = row["statement"]
        if (
            not isinstance(text, str)
            or not isinstance(original, str)
            or original not in (*atomic.START, "feature")
        ):
            raise ValueError
        if text.startswith(atomic.START["rule"]) and original in ("feature", "opinion"):
            row["mode"] = "rule"
    except (AttributeError, KeyError, TypeError, ValueError, RecursionError):
        return None, "unresolved", [], None
    card, reason, proof = parse(item, canonical(row).decode())
    if card and (
        card.mode != "rule"
        or not text.startswith(atomic.START["rule"])
        or len(card.topics) != 1
        or len(text.split()) > 26
        or not 2 <= len(card.mechanic.split()) <= 6
    ):
        return None, "shape", [], None
    return card, reason, proof, original


def propose(cache, item):
    row = atomic.draft(cache, item)
    if row["draft"] in ("shape", "schema"):
        response = cache.get("atomic", atomic.draft_request(item))
        card, reason, proof, prior = resolve(item, response.content)
        if card:
            row.update(draft=reason, proof=proof, proposal=card.model_dump(), original_mode=prior)
    return row


def apply(ledger, client, cache, item, *, minimum=0.70):
    row = propose(cache, item)
    if "proposal" not in row:
        return {**row, "outcome": row["draft"]}
    card = Card.model_validate(row["proposal"])
    evidence = screen_card(ledger, client, item, card)
    row["independent"] = evidence
    scores = evidence["scores"]
    decision = quality_gate(scores)
    if decision != "review":
        return {**row, "outcome": decision}
    if min(scores[k] for k in ("actor", "strength", "details", "logic")) < minimum:
        return {**row, "outcome": "detail-hold"}
    response = atomic.critique(cache, item, card)
    row.update(final_request=response["request"], outcome=response["verdict"])
    if row["outcome"] == "ok":
        include = all(scores.get(k, 0) >= 0.85 for k in ("condition", "response"))
        entry = trim(card, scores, dict(condition=include, response=include))
        entry.check(item)
        row.update(checked=entry.model_dump(), outcome="supported")
    return row


def dev(project, workers):
    data = list(load("confirm"))
    screens = read_lines(PRIVATE / "decision-confirm.jsonl")
    ledger = Ledger()
    rows = []
    with (
        Decisions(project) if project else nullcontext() as client,
        session(bool(project)) as cache,
        ThreadPoolExecutor(max_workers=workers) as pool,
    ):

        def one(pair):
            entry, decision = pair
            route = verified(ledger, entry, decision)
            item = Item(entry["key"], entry["passage"])
            row = {"key": item.key, "route": route, "screen": decision["request"]}
            return (
                {**row, **apply(ledger, client, cache, item)}
                if route == "prioritize"
                else {**row, "outcome": "not-priority"}
            )

        for result in pool.map(one, zip(data, screens, strict=True)):
            rows.append(result)
            if len(rows) % 180 == 0:
                print(len(rows), Counter(r["outcome"] for r in rows), flush=True)
    target = PRIVATE / "relation-trial.jsonl"
    save(target, rows)
    print(file_hash(target), cache.summary())


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--live-project")
    cli.add_argument("--workers", type=int, choices=range(1, 61), default=16)
    args = cli.parse_args()
    dev(args.live_project, args.workers)
