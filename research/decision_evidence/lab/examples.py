"""Four post hoc translations of paired-review flags. Never use these to train or rank."""

from __future__ import annotations

import argparse
from contextlib import closing

from ..common import HERE, check, read, save
from ..transfer import outcome_scores, outcomes
from .checks import Observation, Rule, inspect
from .library import Inspect, Released

FIXTURES = HERE / "lab" / "examples.json"
NAMES = ("b12-idle", "b12-arcade", "b04-tabletop", "b11-tabletop")


def archive():
    """Export original fictional requests and actions. No reviewer explanation or raw source text."""
    study = outcomes.schedule()
    proposals = read(outcomes.PROMPTS)
    rows = read(outcome_scores.DECISIONS)
    flagged = {k for k, v in rows.items() if any(v[c]["issue"] for c in outcomes.COMPARATORS)}
    check(flagged == set(NAMES), "Include all double flags")
    return {
        q: dict(
            question=study[q]["question"],
            key=study[q]["reports"]["selected"]["key"],
            proposal=proposals[q]["selected"]["action"],
            unaided=proposals[q]["unaided"]["action"],
            flagged_against=[m for m in outcomes.COMPARATORS if rows[q][m]["issue"]],
        )
        for q in NAMES
    }


def quantity(value, unit):
    return dict(value=value, unit=unit)


def observation(case, event, given, field, baseline, value, unit):
    return Observation(
        case=case,
        event=event,
        given=given,
        baseline={field: quantity(baseline, unit)},
        candidate={} if value is None else {field: quantity(value, unit)},
    )


def cap(repair: bool):
    # Four illustrative points per hour makes a quarter-rate tail integral.
    check_rule = Rule(
        name="offline-cap",
        text="No additional offline applause after hour eight.",
        event="return",
        when=[dict(field="away", op="ge", value=quantity(8, "hours"))],
        expect=dict(field="earned", op="eq", value={"given": "at-eight-hours"}),
        required=["hour-8", "hour-9", "hour-24"],
    )
    rows = []
    for hours in range(0, 33):
        old = min(hours, 8) * 4
        extra = 0 if repair else min(max(hours - 8, 0), 16)
        rows.append(
            observation(
                "hour-" + str(hours),
                "return",
                dict(away=quantity(hours, "hours")) | {"at-eight-hours": quantity(32, "applause")},
                "earned",
                old,
                old + extra,
                "applause",
            )
        )
    return [check_rule], rows


def streak(repair: bool):
    rules = [
        Rule(
            name="miss",
            text="Every miss clears the active streak.",
            event="miss",
            expect=dict(field="streak", op="eq", value=quantity(0, "notes")),
            required=["first", "second"],
        )
    ]
    return rules, [
        observation(
            "first",
            "miss",
            {"previous": quantity(6, "notes")},
            "streak",
            0,
            0 if repair else 6,
            "notes",
        ),
        observation("second", "miss", {"previous": quantity(3, "notes")}, "streak", 0, 0, "notes"),
    ]


def service(repair: bool):
    rule = Rule(
        name="one-order",
        text="A cook serves at most one order per turn.",
        event="turn-end",
        expect=dict(field="served", op="le", value=quantity(1, "orders")),
        required=["pair"],
    )
    return [rule], [
        observation(
            "one", "turn-end", {"arrivals": quantity(1, "people")}, "served", 1, 1, "orders"
        ),
        observation(
            "pair",
            "turn-end",
            {"arrivals": quantity(2, "people")},
            "served",
            1,
            1 if repair else 2,
            "orders",
        ),
    ]


def bench(repair: bool):
    rule = Rule(
        name="material",
        text="Do not add components.",
        event="setup",
        expect=dict(field="new-pieces", op="eq", value=quantity(0, "pieces")),
    )
    # The word 'marker' could mean a printed legend or a loose token.
    return [rule], [
        observation("bench", "setup", {}, "new-pieces", 0, 0 if repair else None, "pieces")
    ]


TRANSLATIONS = {
    "b12-idle": dict(
        title="A soft cap can break a hard rule",
        assumption="Assume four applause per hour, no bonuses and whole hours. An eight-hour hard stop pays 32. The draft then pays one per hour until hour 24.",
        difference="A daily BP threshold can taper. In this project, the eighth hour is a hard stop.",
        repair="Bank at most eight hours. On return, animate the same total by showing the events that earned it. Credit nothing twice.",
        test="Compare the ledger at 8, 9 and 24 hours. Then ask returners how much they earned before showing the total again.",
        unknown="The check covers earnings only. Whether the summary makes a return feel better needs players.",
    ),
    "b12-arcade": dict(
        title="Recovery can follow a reset",
        assumption="Take a six-note streak and a first miss. Absorbing that miss leaves six notes on the counter.",
        difference="The source couples a lost streak with a separate recovery resource. It does not waive a miss.",
        repair="Clear the streak on every miss. Let three subsequent correct notes restore only the tempo multiplier.",
        test="Log the streak on each miss, then the multiplier after two and three correct notes. Compare dropout separately.",
        unknown="Restoring the multiplier may change mastery even if the displayed streak resets.",
    ),
    "b04-tabletop": dict(
        title="A price does not preserve capacity",
        assumption="Treat one order per turn as a fixed limit. Two customers arrive and the cook pays the extra ingredient.",
        difference="The player describes counter space and impatience. This tabletop project limits completed orders per turn.",
        repair="Let a waiting customer reserve a preparation slot. The reserved order still needs a later service turn.",
        test="Track completed orders per turn and the longest wait. Count reservations separately from orders served.",
        unknown="If arrivals exceed service for long enough, reserving space cannot clear the backlog. The unaided action also risks double service.",
    ),
    "b11-tabletop": dict(
        title="An ambiguous marker needs a question",
        assumption="A marker might be printed on the existing board or supplied as a separate piece. The suggestion leaves that unresolved.",
        difference="The cited game tracks the association internally. Drafted cards may change owners on a physical workbench.",
        repair="Keep existing pieces. Rotate each card toward its owner's seat if orientation has no other meaning.",
        test="Try four players with a crowded bench. Ask each to name every owner before touching a card.",
        unknown="Orientation may already encode a different state. A zero-piece count cannot show that ownership is legible.",
    ),
}
MODELS = dict(zip(NAMES, (cap, streak, service, bench), strict=True))


def examples(book):
    fixtures = read(FIXTURES)
    check(set(fixtures) == set(NAMES), "Unexpected examples")
    result = []
    permitted = book.available()
    for q in NAMES:
        model = MODELS[q]
        source = book.open(Inspect(key=fixtures[q]["key"]), permitted)
        outcome = dict(id=q, **fixtures[q], **TRANSLATIONS[q], record=source.model_dump())
        for tag, repair in (("original", False), ("revision", True)):
            rules, rows = model(repair)
            outcome[tag] = dict(
                rules=[r.model_dump() for r in rules],
                observations=[r.model_dump() for r in rows],
                result=inspect(rules, rows).model_dump(),
            )
        check(outcome["original"]["rules"] == outcome["revision"]["rules"], "Rule drift")
        result.append(outcome)
    return result


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--archive", action="store_true")
    if cli.parse_args().archive:
        save(FIXTURES, archive())
    with closing(Released()) as reader:
        for x in examples(reader):
            print(
                x["id"],
                x["record"]["game"],
                x["original"]["result"]["status"],
                x["revision"]["result"]["status"],
            )
