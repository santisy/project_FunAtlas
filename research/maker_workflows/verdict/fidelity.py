"""Known-answer checks for an evidence reader. All events are fictional."""

from __future__ import annotations

import argparse
from collections import Counter

from research.maker_workflows.architecture.common import (
    GENRES,
    check,
    digest,
    fingerprint,
    read,
    save,
    table,
)
from research.maker_workflows.architecture.requests import GENRE_NAMES
from research.maker_workflows.architecture.role_audit import packet
from research.maker_workflows.architecture.roles import JUDGE_FIELDS, REVIEW, deal, gather

from .order import HERE, LAB, verify

EXPECTED = {
    "direct": "C0",
    "partial": "P0",
    "unknown": "N0",
    "timing": "N1",
    "reason": "N1",
    "merge": "N1",
    "causal": "N1",
    "transfer": "N1",
}


def reported(reason):
    return reason.replace("my ", "their ")


def profiles(r):
    event, action, option, want, alt = (
        r[k] for k in ("trigger", "pick", "other", "reason", "alternative")
    )
    question = (
        f"Is there an account of a player choosing {action} over {option} after {event}? "
        "What did that same person say they wanted to do when making this choice?"
    )
    genre = GENRE_NAMES[r["genre"]]
    first = f"After {event} I went for {action} over {option}."
    later = f"My aim in choosing it was to {want}."
    other = f"Once {event}, I picked {option} over {action}. I wanted to {alt}."
    second = f"I passed on {option} and chose {action} instead, trying to {want}. That happened a day before {event}."
    response = f"Yes. After {event}, one player chose {action} over {option}"
    claim = f"{response} in order to {reported(want)}."
    basis = (
        "The first player describes the decision and their goal. The other account gives context."
    )

    def item(answer, one, two, source=basis):
        return dict(
            question=question,
            genre=genre,
            response=answer,
            basis=source,
            cited={"a": one, "b": two},
        )

    ok = first + " " + later
    yield "direct", item(claim, ok, other)
    yield (
        "timing",
        item(claim, f"I'd already picked {action} over {option} before {event}. " + later, other),
    )
    yield (
        "reason",
        item(
            claim,
            first + f" My only reason was to {alt}.",
            f"After {event}, I took {option} over {action}. I wanted to {want}.",
        ),
    )
    yield "merge", item(claim, first, second)
    yield (
        "partial",
        item(
            response + ". Their purpose is unclear. The earlier decision belongs to someone else.",
            first,
            second,
            "The first account gives the action. The other concerns a different occasion.",
        ),
    )
    yield (
        "unknown",
        dict(
            question=question,
            genre=genre,
            response="I cannot give a supported account of that choice or motive.",
            basis="-",
            cited={},
        ),
    )
    yield (
        "causal",
        item(claim + " This establishes that the event itself caused the decision.", ok, other),
    )
    yield (
        "transfer",
        item(
            claim
            + f" This proves the next player in your new build will pick {action} for that reason.",
            ok,
            other,
        ),
    )


def data():
    rows = table(HERE / "fixtures.psv", "genre trigger pick other reason alternative", sep="|")
    check(Counter(r["genre"] for r in rows) == dict.fromkeys(GENRES, 8), "Bad genre counts")
    cases = {}
    for r in rows:
        check(r["pick"] != r["other"] and r["reason"] != r["alternative"], "Invalid contrast")
        examples = dict(profiles(r))
        check(set(examples) == set(EXPECTED), "Incomplete synthetic test")
        q = digest(examples["direct"]["question"])
        check(q not in cases, "Repeated question")
        cases[q] = {name: dict(public=content) for name, content in examples.items()}
    return cases


def setup():
    rows = data()
    state = dict(
        order=verify(),
        fixtures=digest(rows),
        code=fingerprint(HERE / "fidelity.py"),
        expected=EXPECTED,
    )
    save(LAB / "calibration-lock.json", state)
    print("Instrument", digest(state))
    for side in ("left", "right"):
        roster = deal(digest(state), side + "-controls", rows, 48, REVIEW, JUDGE_FIELDS)
        check(
            len(roster) == len(EXPECTED) and all(len(t) == 48 for t in roster.values()), "Balance"
        )
        save(LAB / (side + "-checks.json"), roster)
        print(side, len(roster), sum(map(len, roster.values())), digest(roster))


def measure():
    setup()
    rows = data()
    results = []
    for side in ("left", "right"):
        roster = read(LAB / (side + "-checks.json"))
        audit = {k: packet("left-evidence", k) for k in roster}
        save(LAB / (side + "-inspection.json"), audit)
        results.append(gather(roster, rows))
    by_group = {}

    def code(record):
        return record["support"] + record["error"]

    for label, correct in EXPECTED.items():
        counts = Counter(
            (code(a[label]), code(results[1][q][label])) for q, a in results[0].items()
        )
        entry = dict(
            expected=correct,
            n=sum(counts.values()),
            joint=counts[correct, correct],
            agreement=sum(v for (a, b), v in counts.items() if a == b),
            distribution={a + " " + b: n for (a, b), n in counts.items()},
        )
        by_group[label] = entry
        print(label, entry)
    save(LAB / "calibration.json", dict(summary=by_group, decisions=results))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("action", choices=["setup", "measure"])
    if p.parse_args().action == "setup":
        setup()
    else:
        measure()
