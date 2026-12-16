"""Replay a review allocation study and verify an optional historical evidence edition."""

import argparse
import json
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

from funatlas.flash import MODEL, Completion
from funatlas.studio.billing import FINGERPRINT, SCALE
from funatlas.studio.fieldwork import Observation, expanded_pack
from funatlas.studio.pack import rows
from funatlas.studio.records import Screening
from funatlas.studio.updates import (
    HISTORY_START,
    Delta,
    Window,
    apply,
    approve,
    decode,
    digest,
    encode,
    initial,
    load,
)

from .allocation import priced_units
from .audit import lines, require, tsv
from .backfill import DEST, GENRES, ORDERS, PER_GAME, save, selected, verified
from .backfill_run import mask_order
from .precision_sample import file_hash
from .quantities import check as quantities
from .replay import read


def checked_receipts(events):
    invoices = {}
    for row in events:
        call = Completion.model_validate({**row, "ms": 0, "content": ""})
        require(
            row == call.model_dump(mode="json", exclude={"ms", "content"})
            and call.fingerprint == FINGERPRINT
            and call.model == MODEL
            and call.requested_at.tzinfo
            and call.input_sha256 not in invoices,
            "Invalid historical receipt",
        )
        invoices[call.input_sha256] = call
    require(invoices, "Missing receipts")
    return invoices


def ledger(pack, plan, *, directory=DEST):
    seal = read(directory / "seal.json")
    path = directory / "ledger.jsonl"
    require(
        seal["dataset"] == pack.revision
        and seal["ledger_sha256"] == file_hash(path)
        and seal["selection_sha256"] == file_hash(directory / "selection.json"),
        "Historical source changed",
    )
    charges, proposals = {}, {}
    for app, record in zip(sorted(map(int, plan["packets"])), lines(path), strict=True):
        require(app == record["app"], "Unexpected application")
        calls = checked_receipts(record["calls"])
        charges[app] = calls
        seen = set()
        for row in record["checks"]:
            key = row["key"]
            require(
                key in plan["packets"][str(app)] and key not in seen and row["request"] in calls,
                "Unknown or repeated historical decision",
            )
            seen.add(key)
            if row["verdict"] == "pass":
                require(
                    calls[row["request"]].finish == "stop" and row["edition_check"],
                    "Passed without a complete response or edition check",
                )
                if row["edition_check"] == "published":
                    proposals[key] = app, row
            else:
                require("edition_check" not in row, "A rejected proposal reached the edition")
    require(len(proposals) == seal["proposals"] > 0, "Missing editorial candidates")
    return charges, proposals


def reviewed(path, proposals):
    order = mask_order(proposals)
    judgments = list(tsv(path))
    require(
        [row["id"] for row in judgments] == list(order.values())
        and all(
            tuple(row) == ("id", "decision", "reason")
            and row["decision"] in {"pass", "hold"}
            and 16 <= len(row["reason"].strip()) <= 300
            and row["reason"].isprintable()
            for row in judgments
        ),
        "Incomplete or reordered historical judgments",
    )
    return {k for k, row in zip(order, judgments, strict=True) if row["decision"] == "pass"}


def make_check(row, decision):
    return Screening(
        stage="backfill",
        sample=row.sample,
        appraisal_disputed=decision["disputed"],
        appraisal_unsupported=decision["unsupported"],
        final_request_sha256=decision["request"],
        assistant_checks=("backfill-review",),
    )


def supplement(pack, decisions, passing, folder, *, directory=DEST, base=None):
    file = folder / "proposals.jsonl"
    seal = read(directory / "seal.json")
    require(
        file_hash(file) == seal["proposals_sha256"]
        and file_hash(folder / "panels.jsonl") == seal["masked_sha256"],
        "Proposals changed since masking",
    )
    items = list(rows(file, Observation))
    require([r.note.key for r in items] == list(decisions), "Changed proposal order")
    approved = [r for r in items if r.note.key in passing]
    windows = [
        Window(app=a, channel="review", after=HISTORY_START, through=pack.plan.cutoff)
        for a in sorted({r.app for r in approved})
    ]
    return items, Delta(
        format="funatlas-review-backfill-1",
        base=base or pack.revision,
        parent=pack.revision,
        observations=approved,
        windows=windows,
        screening={r.note.key: make_check(r, decisions[r.note.key][1]) for r in approved},
    )


def coverage(pack, app):
    sources, topics = set(), set()
    for key in pack.anchors.get(app, ()):
        note = pack.notes[key]
        src = pack.sources[note.source]
        if src.channel == "review":
            sources.add(src.sha256)
            topics.update(note.topics)
    return sources, topics


def amounts(apps, charges):
    combined = {}
    for app in apps:
        for key, call in charges[app].items():
            require(combined.setdefault(key, call) == call, "Conflicting charges")
    costs = sum(priced_units(c)[1] for c in combined.values())
    return dict(
        requests=len(combined),
        non_stop=sum(c.finish != "stop" for c in combined.values()),
        estimated_cny=costs / SCALE,
    )


def compare(before, after, plan, charges, proposals, proposed_topics):
    machine = Counter(a for a, _ in proposals.values())
    cases = []
    for app in selected(plan["rules"]):
        documents, topics = coverage(before, app)
        updated, broad = coverage(after, app)
        require(
            updated >= documents
            and broad >= topics
            and len(updated - documents) <= machine[app]
            and (len(documents) < 10 or len(topics) < 3),
            "Invalid baseline or historical addition",
        )
        tentative = topics | {
            t for key, (a, _) in proposals.items() if a == app for t in proposed_topics[key]
        }
        cases.append(
            dict(
                app=app,
                genre=before.genres[app],
                before=len(documents),
                topics=len(topics),
                proposed=machine[app],
                machine_qualifies=len(documents) + machine[app] >= 10 and len(tentative) >= 3,
                reviews=len(updated - documents),
                new_topics=len(broad - topics),
                qualifies=len(updated) >= 10 and len(broad) >= 3,
            )
        )

    def summary(apps):
        cohort = [r for r in cases if r["app"] in apps]
        return dict(
            games=len(cohort),
            passages=len(cohort) * PER_GAME,
            **{
                k: sum(r[k] for r in cohort)
                for k in ("proposed", "machine_qualifies", "reviews", "new_topics", "qualifies")
            },
            **amounts(apps, charges),
        )

    def track(group):
        arms = {
            arm: {
                app
                for g, ids in plan["rules"][arm].items()
                if g == group or group == "all"
                for app in ids
            }
            for arm in ORDERS
        }
        return dict(
            **{k: summary(v) for k, v in arms.items()},
            overlap=len(set.intersection(*arms.values())),
            union=summary(set.union(*arms.values())),
        )

    return dict(by_group={g: track(g) for g in GENRES}, all=track("all"), cases=cases)


def reviewed_update(state, decisions, directory, private=None):
    """Resolve only entries accepted by both the recorded checks and the sealed review."""
    pack = state.pack
    passing = reviewed(directory / "review.tsv", decisions)
    output = directory / "update.json"
    labels_file = directory / "topics.json"
    if private:
        proposals, proposed = supplement(
            pack, decisions, passing, private, directory=directory, base=state.base
        )
        apply(state, proposed)
        with output.open("xb") as f:
            f.write(encode(proposed))
        save(labels_file, {r.note.key: r.note.topics for r in proposals})
    topics = read(labels_file)
    require(
        list(topics) == list(decisions)
        and all(
            isinstance(t, list) and len(t) == len(set(t)) > 0 and set(t) <= pack.topics.keys()
            for t in topics.values()
        ),
        "Missing or invalid provisional topic labels",
    )
    delta = decode(output.read_bytes())
    version = apply(state, delta)
    require(
        delta.historical
        and delta.screening
        and not version.high_water
        and version.pack.plan.cutoff == pack.plan.cutoff
        and [r.note.key for r in delta.observations] == [k for k in decisions if k in passing],
        "Changed supplement or clocks",
    )
    for row in delta.observations:
        app, decision = decisions[row.note.key]
        require(
            app == row.app
            and topics[row.note.key] == row.note.topics
            and make_check(row, decision) == delta.screening[row.note.key],
            "Screening or game mismatch",
        )
    checks = dict(
        dataset=pack.revision,
        update=digest(delta),
        seal_sha256=file_hash(directory / "seal.json"),
        judgments_sha256=file_hash(directory / "review.tsv"),
        topics_sha256=file_hash(labels_file),
        quantities=quantities(r.note for r in delta.observations),
        optional_coverage=version.pack.stats(),
    )
    return delta, version, topics, checks


def audit(private=None, *, pack=None):
    if pack is None:
        pack = expanded_pack()
    plan = verified(pack)
    charges, decisions = ledger(pack, plan)
    state = initial(pack)
    delta, version, topics, checks = reviewed_update(state, decisions, DEST, private)
    stats = compare(pack, version.pack, plan, charges, decisions, topics)
    require(
        stats["all"]["union"]["reviews"] == len(delta.observations)
        and stats["all"]["union"]["estimated_cny"] <= 15,
        "Unexpected historical volume or cost",
    )
    summary = {**checks, **stats}
    path = DEST / "summary.json"
    if private:
        save(path, summary)
    require(read(path) == summary, "Historical study results changed")
    return state, delta, summary


def verify_search(record, dataset, count):
    """Check the reported self-lookups for one historical edition."""
    require(
        set(record) == {"dataset", "lookups", "new_vectors", "parent_restored", "worst_rank"}
        and record["dataset"] == dataset
        and record["lookups"] == record["new_vectors"] == count
        and record["parent_restored"] is True
        and set(record["worst_rank"]) == {"lexical", "vector"}
        and all(type(v) is int and 1 <= v <= 40 for v in record["worst_rank"].values()),
        "Unverified search update",
    )


def activate(state, delta, summary):
    """Approve privately, verify each added document in SQL, then roll back the transaction."""
    from ..v4_activation import exercise

    with TemporaryDirectory() as folder:
        path = approve(state, delta, Path(folder), expected=summary["update"])
        selected = load(state.pack, path)
        require(not selected.high_water, "Historical edition changed a collection clock")
        queries = {r.note.key: r.note.statement for r in delta.observations}
        require(
            queries
            and not queries.keys() & state.pack.apps.keys()
            and selected.pack.revision == summary["update"],
            "Expected only new keys in the approved edition",
        )
        run = exercise(state.pack, selected.pack, queries)
    require(run["ranks"].keys() == queries.keys(), "Missing historical lookup")
    return dict(
        dataset=selected.pack.revision,
        lookups=len(queries),
        new_vectors=run["new_vectors"],
        parent_restored=run["parent_restored"],
        worst_rank={
            mode: max(r[mode] for r in run["ranks"].values()) for mode in ("lexical", "vector")
        },
    )


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    group = cli.add_mutually_exclusive_group()
    group.add_argument(
        "--score", type=Path, help="Evaluate sealed private proposals and editorial decisions"
    )
    group.add_argument(
        "--database", action="store_true", help="Verify both indexes in a rolled-back transaction"
    )
    group.add_argument(
        "--approve", type=Path, help="Save verified additions to a private operator archive"
    )
    cli.add_argument("--expected", help="Reviewed SHA-256 of the update to approve")
    args = cli.parse_args()
    if bool(args.expected) != bool(args.approve):
        cli.error("--approve and --expected go together")
    state, delta, summary = audit(args.score)
    if args.approve:
        print(approve(state, delta, args.approve, expected=args.expected))
    elif args.database:
        result = activate(state, delta, summary)
        verify_search(result, digest(delta), len(delta.observations))
        print(json.dumps(result, indent=2))
    else:
        if not args.score:
            verify_search(read(DEST / "activation.json"), digest(delta), len(delta.observations))
        print(summary["update"])
        print(json.dumps(summary["all"], indent=2))


if __name__ == "__main__":
    main()
