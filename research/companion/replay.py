"""Check frozen assignments, interventions, exact requests, missing slots and analysis without keys."""

from __future__ import annotations

import argparse
from collections import Counter
from contextlib import closing

from funatlas.flash import MODEL, Completion, request_digest
from funatlas.studio.billing import FINGERPRINT, charged, reserved
from research.decision_evidence.lab.library import Released
from scripts.companion.knowledge import assemble
from scripts.companion.search import Query, Scope, Search

from . import assign, conditional, protocol, run
from .conditional import unpack
from .meter import HERE, digest, read, save
from .protocol import require
from .score import costs


def validate_authoring(book):
    calls = assign.batches()
    actual = read(HERE / "authors.json")
    require(set(actual) == set(calls), "Unexpected author batches.")
    replies = {k: Completion.model_validate(actual[k]) for k in calls}
    for key, r in replies.items():
        body = calls[key]
        require(
            r.input_sha256 == request_digest(body)
            and r.model == MODEL
            and r.fingerprint == FINGERPRINT
            and charged(r) <= reserved(body),
            "Invalid author receipt.",
        )
    a, b = assign.facts(book), assign.briefs(replies)
    require(
        dict(
            facts=digest(a),
            briefs=digest(b),
            batches=digest(calls),
            A=len(a),
            B=len(b),
            valid_B=sum(bool(r["text"]) for r in b),
        )
        == read(HERE / "assignment.json"),
        "Could not reproduce assigned cases.",
    )
    return a, b, costs({("author", key): v for key, v in replies.items()})["author"]


def check_seals(packet):
    data = packet["inputs"]
    makers = list(protocol.makers(data))
    require(
        dict(input=digest(data), makers=protocol.identities(makers))
        == read(HERE / "study-input-seal.json"),
        "Writer requests differ from pre-run seal.",
    )
    replies = {
        (r["stage"], r["id"]): Completion.model_validate(r["reply"]) if r["reply"] else None
        for r in packet["receipts"]
    }
    judges = list(protocol.judges(data, replies))
    require(
        dict(requests=len(judges), hash=protocol.identities(judges))
        == read(HERE / "judge-seal.json"),
        "Judging requests differ from pre-run seal.",
    )
    interrupted = read(HERE / "interrupted.json")
    lost = []
    positions = Counter()
    pending = 0
    for stage, slot, body in makers + judges:
        r = replies[stage, slot]
        if r is None:
            h = request_digest(body)
            pin = digest([stage, slot, h])
            lost.append(pin)
            rows = [row for row in interrupted if row["tape"] == pin]
            require(
                len(rows) == 1 and rows[0]["stage"] == stage and rows[0]["request"] == h,
                "Unexplained missing reply.",
            )
            require(
                rows[0]["reserved_units"] == (reserved(body) if rows[0]["utc"] else 0),
                "Interrupted amount mismatch.",
            )
            pending += rows[0]["reserved_units"]
        elif stage.startswith("judge-"):
            positions[assign.parse(r.content).get("better", "invalid")] += 1
    require(len(lost) == len(interrupted), "Unexplained interrupted receipt.")
    return dict(
        requests=len(packet["receipts"]),
        lost=len(lost),
        reserved_units=pending,
        positions=dict(positions),
    )


def selections(engine, packet, expected, full):
    data = packet["inputs"]
    require(
        engine.k.revision == data["edition"] and len(engine.public) == data["public"],
        "Edition mismatch.",
    )
    require([c["task"] for c in data["cases"]] == expected, "Assignments changed.")
    totals = Counter()
    for i, c in enumerate(data["cases"], 1):
        r, arms = c["task"], c["arms"]
        which = c.get("test", "player")
        if which == "design":
            if not r["text"]:
                require(not arms, "Invalid brief was replaced.")
                continue
            q = Query(text=r["text"], scope=Scope(genre=r["genre"]))
        elif which == "fact":
            q = Query(text=r["cue"], scope=Scope(app=r["app"], role="developer"))
        else:
            q = conditional.query(r)
        eligible = engine.eligible(q.scope, set(), True)
        totals[which + "_trivial"] += int(len(eligible) <= 4)
        totals[which + "_one"] += int(len(eligible) == 1)
        totals[which + "_same_order"] += int(arms["plain"]["keys"] == arms["companion"]["keys"])
        totals[which + "_same_set"] += int(
            set(arms["plain"]["keys"]) == set(arms["companion"]["keys"])
        )
        totals[which + "_cases"] += 1
        expected_arms = protocol.FACTS if which != "design" else protocol.DESIGN
        require(
            set(arms) == set(expected_arms) and not arms["unaided"]["keys"],
            "Unexpected arm or baseline.",
        )
        for arm, selected in arms.items():
            keys = selected["keys"]
            require(
                set(keys) <= eligible and len(set(keys)) == len(keys) <= 4,
                "Out of scope selection.",
            )
            require(selected["rows"] == engine.model_rows(tuple(keys)), "Reference text changed.")
            if arm == "withheld":
                require(
                    all(engine.k.pack.notes[k].digest != r["document"] for k in keys),
                    "Withdrawn source reached the writer.",
                )
        if full:
            generated = protocol.views(engine, q, r.get("document"))
            require(generated == arms, "Could not reproduce a selection.")
            if i % 30 == 0:
                print("Regenerated", i, "selections", flush=True)
    return dict(totals)


def replay(*, full=False, players=True):
    study = unpack(HERE / "study.json.gz")
    require(run.verify(study) == read(HERE / "results.json"), "Study summary changed.")
    out = check_seals(study)
    with closing(Released()) as book, closing(Search(assemble(book))) as search:
        facts, briefs, out["author"] = validate_authoring(book)
        out["primary"] = selections(search, study, facts + briefs, full)
        if players:
            more = unpack(HERE / "players.json.gz")
            require(
                conditional.verify(more) == read(HERE / "player-results.json"),
                "Player summary changed.",
            )
            out["player_requests"] = len(more["receipts"])
            out["player_lost"] = sum(x["reply"] is None for x in more["receipts"])
            out["supplement"] = selections(search, more, conditional.draw(search), full)
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--full",
        action="store_true",
        help="Rebuild each retrieval index after removing its source document.",
    )
    p.add_argument("--primary-only", action="store_true")
    p.add_argument("--record", action="store_true")
    args = p.parse_args()
    result = replay(full=args.full, players=not args.primary_only)
    if args.record:
        require(args.full and not args.primary_only, "Use --full to save a new complete record.")
        save(HERE / "verification.json", result)
    elif not args.primary_only:
        require(result == read(HERE / "verification.json"), "Summary changed.")
    print(result)


if __name__ == "__main__":
    main()
