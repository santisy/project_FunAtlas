"""Ask separate questions about actor, coverage, strength and indexing before claiming support."""

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext

from scripts.studio.field.decision_cloud import MODEL, Decisions
from scripts.studio.field.decision_ledger import Ledger, decode, tokens
from scripts.studio.field.decision_screen import message

from .cards import Card
from .decision_pass import PRIVATE
from .fidelity import GLOSSES, MODES, PLAY, question, scores
from .queue import file_hash
from .reading import Item
from .receipts import canonical, digest
from .run import read_lines, save

TESTS = {
    "interaction": PLAY,
    "actor": (
        "Every subject and object in the statement is supported by the original passage. "
        "If the statement asserts the writer actually took an action, the passage explicitly reports personal action. "
        "A generic possibility does not establish personal history."
    ),
    "strength": (
        "The statement preserves the limits of the original, including possibility versus actual occurrence, "
        "advice, comparison, exceptions, frequency, duration, exact or approximate quantities and negation."
    ),
    "details": (
        "Every named object, feature, location, number, unit, action and role used by the statement "
        "has a direct counterpart in the passage. There are no guessed specifics."
    ),
    "logic": (
        "Each event, relationship and condition asserted in the statement is explicit in the passage. "
        "No change to event order, subset, cause, outcome, explanation, motive or requirement."
    ),
    "mechanic": "The short mechanic name describes precisely what the statement and passage have in common. No guessed nouns.",
}


def body(item, card):
    if len(card.topics) != 1:
        raise ValueError("Expected a single topic")
    message(item.passage)
    card.check(item)
    checks = {
        **TESTS,
        "mode": "The passage explicitly supports this label on the statement. " + MODES[card.mode],
        "topic": "The statement directly establishes this gameplay topic. "
        + GLOSSES[card.topics[0]]
        + ". Merely related use of words does not count.",
    }
    if card.condition:
        checks["condition"] = (
            "The condition indexes an explicit gameplay situation or trigger supported by both texts."
        )
    if card.response:
        checks["response"] = (
            "The response indexes an explicit player action, judgment or outcome supported by both texts."
        )
    q = {k: question(v) for k, v in checks.items()}
    pair = {
        "passage": item.passage,
        **card.model_dump(exclude_none=True, exclude={"topics", "mode"}),
    }
    return canonical(dict(model=MODEL, input=canonical(pair).decode(), questions=q))


def assess(ledger, client, item, card):
    data = body(item, card)
    reply = ledger.call("claim-details", data, client)
    return {
        "request": digest(data),
        "receipt": digest(reply),
        "tokens": tokens(reply),
        "scores": scores(reply, decode(data)["questions"]),
    }


def dev(project):
    path = PRIVATE / "specific-confirm.jsonl"
    text = {r["key"]: r["passage"] for r in read_lines(PRIVATE / "confirm.jsonl")}
    ledger = Ledger()
    proposals = [r for r in read_lines(path) if "checked" in r]
    with (
        Decisions(project) if project else nullcontext() as client,
        ThreadPoolExecutor(max_workers=6) as pool,
    ):

        def run(r):
            key = r["key"]
            item = Item(key, text[key])
            card = Card.model_validate(r["checked"])
            return {"key": key, **assess(ledger, client, item, card)}

        result = list(pool.map(run, proposals))
    output = PRIVATE / "detail-check.jsonl"
    save(output, result)
    print(
        file_hash(output),
        Counter(r["scores"] is not None for r in result),
        sum(r["tokens"] for r in result),
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--live-project")
    dev(cli.parse_args().live_project)
