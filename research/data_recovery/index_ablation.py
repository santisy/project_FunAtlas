"""Estimate the quality of the *additional* records from dropping the second Decision cutoff."""

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from research.label_recovery.panel import check, same_or_new

from . import audit_table, breadth, entailment, precision, reread, transport, work
from .cards import Card
from .claim_audit import sample
from .claim_report import AUDITS
from .decision_pass import PRIVATE
from .inventory import resolve
from .queue import file_hash
from .reading import Item
from .receipts import canonical, session
from .run import save

PARTS = {"development": (0, 11), "confirmation": (27, 8)}
PLAN = Path(__file__).with_name("index-ablation-plan.md")
OBJECTIONS = ("low-topic", "low-mode", "low-scope", "low-value")


def label(part):
    check(part in PARTS, "Invalid comparison frame")
    return "index-" + part


def followup(cache, ref, original):
    """Reuse the same rereader and scope assessment for both nested arms."""
    work.validate(ref, original, False)
    challenge = original["outcome"] in OBJECTIONS
    if not challenge and "checked" not in original:
        return None
    item = Item(ref["item"], resolve(ref)["passage"])
    card = Card.model_validate(original["proposal"])
    scores = original["independent"]["scores"]
    reason = precision.classification(scores, card)
    check(
        scores and reason == (original["outcome"] if challenge else "review"),
        "Wrong classifier objection",
    )
    row = dict(key=item.key, original=original["outcome"])
    try:
        check2 = reread.read(cache, item, card)
    except transport.Unresolved as e:
        check(challenge, "Previously accepted reading unresolved")
        return dict(row, hold=e.info, outcome="transport")
    row["reread"] = check2
    check(challenge or original["reread"] == check2, "Changed control reply")
    if check2["decision"] != "ok":
        return dict(row, outcome="reread-" + check2["decision"])
    decision = entailment.check(cache, item, card)
    return dict(
        row,
        scope=decision,
        outcome="supported" if decision["verdict"] == "ok" else "scope-" + decision["verdict"],
    )


def matched(refs, results, extra):
    """Only low-score cases enter the masked audit. Keep the original results immutable."""
    cases, outputs = [], []
    summary = Counter()
    for ref, record, trial in zip(refs, results, extra, strict=True):
        challenge = record["outcome"] in OBJECTIONS
        check((trial is not None) == (challenge or "checked" in record), "Incomplete replay")
        summary["screened"] += 1
        if trial is None:
            continue
        check(
            record["key"] == ref["item"] == trial["key"] and trial["original"] == record["outcome"],
            "Incorrect pairing",
        )
        if trial["outcome"] == "supported":
            check(
                trial["reread"]["decision"] == "ok"
                and "hold" not in trial
                and trial["scope"]["verdict"] == "ok"
                and "hold" not in trial["scope"]
                and trial["scope"]["checks"] == {k: "yes" for k in entailment.CRITERIA},
                "Incomplete model checks",
            )
            summary["alternative"] += 1
            summary["extra" if challenge else "control"] += 1
        if challenge:
            summary["continued"] += 1
            outcome = trial["outcome"]
            update = dict(record, outcome=outcome)
            if outcome == "supported":
                update["checked"] = record["proposal"]
            cases.append(ref)
            outputs.append(update)
    check(summary["control"] + summary["extra"] == summary["alternative"], "Non-nested comparison")
    return cases, outputs, dict(summary)


def freeze(part, refs, results, binding, extra, *, live):
    name = label(part)
    cases, outputs, summary = matched(refs, results, extra)
    path = PRIVATE / (name + ".jsonl")
    if not live:
        check(path.is_file(), "Expected frozen experimental judgments")
    save(path, [r for r in extra if r is not None])
    seal = AUDITS / (name + "-sources.json")
    info = dict(
        protocol=file_hash(PLAN),
        workflow=file_hash(Path(__file__)),
        scope=file_hash(Path(entailment.__file__)),
        input=binding,
        range=PARTS[part],
        trace=file_hash(path),
        summary=summary,
        rows=len(cases),
        outcome=dict(Counter(r["outcome"] for r in outputs)),
    )
    same_or_new(seal, canonical(info) + b"\n")
    groups = {"passed": [], "held": []}
    for ref, r in zip(cases, outputs, strict=True):
        group = "passed" if "checked" in r else "held"
        groups[group].append(
            dict(key=r["key"], passage=resolve(ref)["passage"], card=r["proposal"])
        )
    check(len(groups["passed"]) == summary["extra"], "Wrong incremental frame")
    sample(
        name,
        {k: (groups[k], min(n, len(groups[k]))) for k, n in (("passed", 200), ("held", 40))},
        [seal],
    )
    print(name, summary, flush=True)
    return cases, outputs


def stratify(name, refs, results):
    masks, votes, _ = audit_table.validated_votes(name)
    original = {r["key"]: (ref["pool"], r["outcome"]) for ref, r in zip(refs, results, strict=True)}
    groups = {}
    lines = ["id\tgroup\tpool\tobjection"]
    for r in masks:
        k = r["key"]
        pool, reason = original[k]
        check(reason in OBJECTIONS, "Unexpected reason")
        lines.append("\t".join([r["id"], r["group"], pool, reason]))
        for key in (pool, reason):
            groups.setdefault(r["group"] + "-" + key, []).append(k)
    path = AUDITS / (name + "-strata.tsv")
    same_or_new(path, ("\n".join([lines[0], *sorted(lines[1:])]) + "\n").encode())
    table = dict(
        strata=file_hash(path),
        grades=file_hash(AUDITS / (name + "-results.json")),
        groups={k: audit_table.by_group(keys, votes) for k, keys in groups.items()},
    )
    same_or_new(AUDITS / (name + "-strata.json"), canonical(table) + b"\n")


def run(part, *, live=False, workers=8, audit=False):
    check(not (live and audit), "Reader grades must be replayed offline")
    name = label(part)
    refs, results, binding = breadth.fetch("coverage", (("priority", *PARTS[part]),))
    with session(live) as db, ThreadPoolExecutor(max_workers=workers) as pool:
        cache = transport.ReservedFlash(db)

        def one(pair):
            return followup(cache, *pair)

        extra = []
        for row in pool.map(one, zip(refs, results, strict=True)):
            extra.append(row)
            if len(extra) % 512 == 0:
                successful = sum(1 for r in extra if r and r["outcome"] == "supported")
                print(name, len(extra), successful, flush=True)
    cases, outputs = freeze(part, refs, results, binding, extra, live=live)
    if audit:
        grades = audit_table.export(name, cases, outputs)
        stratify(name, refs, results)
        print(
            grades["qualified"],
            {k: v["both_yes"] for k, v in grades["agreement"]["passed"].items()},
        )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("part", choices=PARTS)
    cli.add_argument("--workers", type=int, choices=range(1, 41), default=8)
    cli.add_argument("--live", action="store_true")
    cli.add_argument("--audit", action="store_true")
    run(**vars(cli.parse_args()))
