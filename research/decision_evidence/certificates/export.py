"""Build an as-of proof from an ordered record of a single-revision replay series."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from ..memory.verify import TOOL
from ..probes.observed import binding
from ..questions.study import BASE
from .reduce import create
from .verify import Record, commands, establish, identity, need, read_json, sha, verify

HERE = Path(__file__).parent
DEMOS = HERE / "examples"


def collect(ledger):
    """The caller logs one revision from the initial observation through the latest read."""
    need(type(ledger) is list and 1 <= len(ledger) <= 4096, "One bounded ledger required")
    previous = revision = scope = original = inner = question = priority = None
    records = {}
    history = {}
    for call in ledger:
        need(call["tool"] == TOOL, "Use series calls only")
        req = call["arguments"]["request"]
        out = call["result"]
        need(out["state"] == "active" and req["action"] in {"read", "observe"}, "Series withdrawn")
        scope = scope or req["scope"]
        revision = revision or identity(req["revision"])
        need(
            out["revision"] == req["revision"] == revision
            and sha(out["scope"]) == sha(req["scope"]) == sha(scope),
            "Different scope",
        )
        report = out["report"]
        need(
            scope["goal"]["op"] == "eq" and scope["goal"]["value"] is True,
            "Requires a Boolean success flag",
        )
        if req["action"] == "read":
            number = req.get("question") or question
            need(
                number in history
                and out["question"] == number
                and out["head"] == previous
                and sha(history[number][0]) == sha(report),
                "Unbound read",
            )
            continue
        need(req.get("previous") == previous, "Nonconsecutive ledger")
        sample = req["run"]
        need(
            sample["control"] == "player"
            and sample["deterministic"] is True
            and sample["ended"] is True
            and sample["complete_menus"] is True
            and sample["reset"] == scope["reset"],
            "Unverified observation",
        )
        path = commands(sample["path"])
        menus = tuple(commands(v) for v in sample["menus"])
        flag = sample["terminal"][scope["goal"]["field"]]
        need(type(flag) is bool and len(path) == len(menus), "Invalid outcome")
        record = Record(path, menus, flag, identity(sample["artifact"]))
        if path in records:
            old = records[path]
            need(
                old.won == record.won and tuple(map(set, old.menus)) == tuple(map(set, menus)),
                "Conflicting observation",
            )
        records[path] = record
        if start := req.get("start"):
            need(
                question is None or history[question][0]["status"] != "next", "Unfinished question"
            )
            question = (question or 0) + 1
            original = path
            priority = start["priority"]
            inner = None
            setup = dict(
                origin="replay_reference",
                goal=scope["goal"],
                reset=scope["reset"],
                extra_runs=start["extra_runs"],
            )
        need(
            question
            and out["question"] == question == out["supplied"]
            and report["case"] == f"series-{question}"
            and report["revision"] == revision
            and commands(report["original"]) == original
            and report["priority"] == priority
            and sha(report["setup"]) == sha(setup),
            "Wrong replay question",
        )
        binding(
            dict(
                revision=revision,
                case=report["case"],
                priority=priority,
                previous=inner,
                run=sample,
                setup=setup if start else None,
            ),
            report,
        )
        inner = report["receipt"]
        normalized = {"start": None, "previous": None, "question": None, "concern": None, **req}
        previous = sha(["replay-series-v1", normalized, inner, question, out["reused_at_start"]])
        need(previous == out["head"], "Bad series receipt")
        history[question] = report, previous, records.copy()
    return revision, scope, history


def make(ledger, number):
    revision, scope, history = collect(ledger)
    need(number in history, "No such question")
    out, head, records = history[number]
    priority = out["priority"]
    witness = out[priority]
    need(
        out["status"] == "confirmed" and witness and witness["proven"] is True,
        "No proof for this priority",
    )
    original = commands(out["original"])
    winner = commands(witness["path"])
    value = witness["first_change" if priority == "latest" else "changes"]
    establish(original, winner, priority, value, records.values())
    return create(scope, revision, number, head, original, winner, priority, records)


def examples():
    """Show historical claims with the prior head and without granting current validity."""
    data = read_json(BASE / "series-browser.json")
    for row in data["runs"]:
        if row["arm"] != "retained":
            continue
        calls = row["calls"]
        need(
            calls[-1]["result"]["state"] == "withdrawn"
            and calls[-2]["arguments"]["request"]["action"] == "withdraw",
            "Unexpected demo",
        )
        # Deliberately use the historical read before the recorded challenge.
        prefix = calls[1:-2]
        need(prefix[-1]["arguments"]["request"]["action"] == "read", "No snapshot read")
        for i in (1, 2, 3):
            yield row["header"]["mechanic"] + "-" + str(i), make(prefix, i)


def validate():
    output = {}
    for label, claim in examples():
        data = read_json(DEMOS / (label + ".json"))
        need(sha(claim) == verify(data), "Changed exported proof")
        output[label] = data
    return output


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--examples", action="store_true")
    cli.add_argument("--ledger", type=Path)
    cli.add_argument("--question", type=int)
    cli.add_argument("--out", type=Path)
    args = cli.parse_args()
    if args.examples:
        if args.ledger or args.question or args.out:
            cli.error("Use --examples alone")
        for key, proof in validate().items():
            print("Historical example", key, len(proof["records"]), sha(proof))
        print("These demonstration sessions were subsequently withdrawn.")
        return
    if not (args.ledger and args.out and args.question):
        cli.error("Provide --ledger, --question and --out")
    try:
        ledger = read_json(args.ledger)
        data = make(ledger, args.question)
        last = ledger[-1]["arguments"]["request"]
        need(
            last["action"] == "read" and ledger[-1]["result"]["question"] == args.question,
            "End with a fresh read of this question",
        )
        with open(
            args.out, "x", encoding="utf8", opener=lambda p, flags: os.open(p, flags, 0o600)
        ) as dest:
            dest.write(json.dumps(data, sort_keys=True, indent=2) + "\n")
    except (ValueError, OSError, KeyError, TypeError, IndexError, RecursionError) as exc:
        cli.error(
            "No certificate generated. Check the ordered log, final read and output path. "
            + type(exc).__name__
        )
    print("Saved an as-of certificate", sha(data))
    print("Inspect the evidence and current dispute status locally before use.")


if __name__ == "__main__":
    main()
