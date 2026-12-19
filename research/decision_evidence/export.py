"""Project the commitments, receipts and votes into a reviewable, body-free score packet."""

from __future__ import annotations

import argparse
import gzip
import re
from collections import Counter
from contextlib import closing
from datetime import UTC, datetime
from statistics import median

from funatlas.flash import MODEL
from funatlas.studio.billing import FINGERPRINT, SCALE, peak_units
from research.maker_workflows.architecture.common import save_bytes

from . import decisions, masked, meter, reading
from .common import HERE, PILOT, REVISION, WORK, check, digest, fingerprint, read, save
from .extraction import RESULTS, VIEWS
from .frame import FRAME, STUDY
from .transfer import outcomes
from .transfer.corpus import ROOT

OUT = HERE / "evidence"
LAB = WORK / "lab"


def audit_codes(x):
    """Only numerical results, labels and internal public identifiers in the tabulations."""
    if type(x) is dict:
        for k, v in x.items():
            audit_codes(k)
            audit_codes(v)
    elif type(x) is list:
        for v in x:
            audit_codes(v)
    elif type(x) is str:
        check(re.fullmatch(r"[A-Za-z0-9_?-]{1,80}", x), "Unexpected free text")
    else:
        check(type(x) in (int, float, bool, type(None)), "Unsupported score type")


def masked_votes(table, script):
    def project(q, arm, votes):
        if not votes or votes == ["identical"]:
            return votes
        check(len(votes) == 2, "Incomplete orientation")
        return [
            dict(
                order=list(script.sides(q, arm, i)),
                **{field: v[field] for field in ("choice", "conflict", "issues")},
            )
            if v
            else None
            for i, v in enumerate(votes)
        ]

    return {q: {m: project(q, m, votes) for m, votes in row.items()} for q, row in table.items()}


def source_rows():
    selection, windows, automatic = read(STUDY), read(FRAME), read(RESULTS)
    first, second = reading.primary(), reading.secondary()
    slots = {k: i for i, k in enumerate(selection["audit"], 1)}
    decisions_by_key = {r["key"]: r["decision"] for r in read(HERE / "context.json")["entries"]}
    out = {}
    for group in ("dev", "study"):
        for k in selection[group]:
            slot = slots.get(k)
            row = windows[k]
            result = dict(
                group=group,
                stratum=row["stratum"],
                app=row["app"],
                slot=slot,
                opportunity=first[slot][0] if slot else None,
                final=decisions_by_key.get(k),
            )
            for mode in VIEWS:
                item = automatic[k][mode]
                result[mode] = dict(
                    status=item["status"],
                    kind=item.get("kind"),
                    reading=second[k, mode][0] if (k, mode) in second else None,
                )
            out[k] = result
    return out


def experiments():
    all_tasks, pairs = decisions.setup()
    first = read(WORK / "comparisons.json")
    panel, checks = masked.verdicts(), read(decisions.FAITH)
    fieldnames = ("fit", "fidelity", "role")
    for q, task in all_tasks.items():
        first[q].update(
            {k: task[k] for k in ("group", "genre", "batch", "status", "app", "assignment")},
            review=dict(other=panel[q][0], winner=panel[q][1]) if q in panel else None,
            treatments={
                a: {f: r[f] for f in fieldnames} if r else None for a, r in checks[q].items()
            },
        )
    identity = read(ROOT / "decision-pairs.json")
    outputs = dict(
        context=read(WORK / "analysis.json"),
        components=read(ROOT / "summary.json"),
        followup=read(ROOT / "followup-summary.json"),
        decisions=read(ROOT / "decision-summary.json"),
    )
    datasets = {
        "results": outputs,
        "context-sample": source_rows(),
        "context-pairs": first,
        "context-ballots": masked_votes(read(decisions.BALLOTS), decisions),
        "components": read(ROOT / "paired.json"),
        "followup": read(ROOT / "followup-replay.json"),
        "decisions": identity,
        "decision-ballots": masked_votes(read(outcomes.VOTES), outcomes),
        "matched-controls": {
            k: {
                field: row[field]
                for field in (
                    "app",
                    "genre",
                    "kind",
                    "control_id",
                    "word_gap",
                    "overlap",
                    "shared_topics",
                )
            }
            for k, row in pairs.items()
        },
    }
    for name, data in datasets.items():
        audit_codes(data)
        save(OUT / (name + ".json"), data)
        print(name, len(data))


def ledger():
    lost = read(WORK / "locks/use-transport-interruptions.json")["unresolved"]
    rows = meter.audit(retained=[("apply", k, v) for k, v in lost.items()])
    journal = meter.usage()
    starts = []
    totals = Counter()
    stage_rows = {}
    for label, facts in journal.items():
        stage = label[len(meter.PREFIX) : -len("-turn")]
        activity = [r for r in rows if r[0] == label and r[4] is not None]
        duration = sorted(r[-1] for r in activity)
        delivery = []
        for r in activity:
            check(r[4] == "stop", "Unexpected provider truncation")
            path = meter.STORE / stage / r[1] / "00.json"
            stamp = datetime.fromisoformat(read(path)["reply"]["requested_at"]).astimezone(UTC)
            check(
                stamp.date().isoformat() == "2026-12-17" and 16 <= stamp.hour < 24,
                "Check the provider price period",
            )
            starts.append(stamp)
            delivery.append((r[1], fingerprint(path)))
        observed = peak_units(facts["prompt"], facts["cached"], facts["generated"])
        pending = sum(r[8] for r in rows if r[0] == label and r[4] is None)
        check(
            observed + pending == facts["units"]
            and observed % 2 == 0
            and len(duration) + facts["pending"] == facts["count"],
            "Inconsistent usage",
        )
        summary = dict(
            tickets=facts["count"],
            receipts=len(duration),
            pending=facts["pending"],
            prompt=facts["prompt"],
            cached=facts["cached"],
            completion=facts["generated"],
            receipt_peak=observed,
            receipt_off_peak=observed // 2,
            pending_ceiling=pending,
            total_peak=facts["units"],
        )
        totals.update(summary)
        stage_rows[stage] = dict(
            **summary,
            median_ms=median(duration),
            p95_ms=duration[int(0.95 * len(duration))],
            private_receipts=digest(sorted(delivery)),
        )
    check(totals["tickets"] == len(rows) and totals["total_peak"] <= meter.CAP, "Meter drift")
    return dict(
        model=MODEL,
        deployment=FINGERPRINT,
        first_utc=min(starts).isoformat(),
        last_utc=max(starts).isoformat(),
        unit_denominator=SCALE,
        peak_limit=meter.CAP,
        totals=dict(totals),
        stages=stage_rows,
    )


def lab_results():
    from .lab.examples import examples
    from .lab.library import Inspect, Released

    with closing(Released()) as book:
        cases = examples(book)
        active = book.available()
        additions = [book.open(Inspect(key=k), active).model_dump() for k in sorted(book.more)]
        check(all(a["link"].startswith("https://") for a in additions), "Unexpected link")
        save(OUT / "examples.json", cases)
        save(OUT / "precedents.json", additions)
        selected = read(ROOT / "followup-replay.json")["discovery"]
        rows = [
            r["routes"]["review_literal"]
            for r in selected.values()
            if r["routes"]["review_literal"]["key"]
        ]
        check(all(r["key"] in active for r in rows), "Unverified selection")
        check(
            all(
                r["key"] in active
                for x in selected.values()
                for r in x["routes"].values()
                if r["key"]
            ),
            "Ineligible source shown in ratings",
        )
        print(len(rows), "selections and", len(additions), "additions with matching text digests")
    outputs = (
        "verified-hybrid",
        "verified-lexical",
        "browser",
        "paths",
        "path-stress",
        "mcp-hybrid",
        "mcp-lexical",
        "mcp-paths",
    )
    for label in outputs:
        save(OUT / (label + ".json"), read(LAB / (label + ".json")))
    for x in (5, 6):
        tape = (LAB / f"sky-{x}.json").read_bytes()
        # The bundled demo is ours. Include only the already visible controls and counters.
        save_bytes(OUT / f"sky-{x}.json.gz", gzip.compress(tape, mtime=0))
    check(read(OUT / "integrity.json") == read(WORK / "integrity.json"), "Archive summary differs")
    save(OUT / "census.json", read(PILOT / "counts.json")["census"])


def verified():
    offline = read(WORK / "replay.json")
    check(
        offline["sealed"] == {p.stem: fingerprint(p) for p in (WORK / "locks").glob("*.json")},
        "Unreplayed commitment",
    )
    selector = read(LAB / "selector.json")
    audit_codes(selector)
    save(OUT / "selector.json", selector)
    save(OUT / "commitments.json", dict(edition=REVISION, **offline))
    print(len(offline["stages"]), "replayed stages and", len(offline["sealed"]), "commitments")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("section", choices=("experiments", "ledger", "lab", "verification", "all"))
    choice = cli.parse_args().section
    if choice in ("experiments", "all"):
        experiments()
    if choice in ("ledger", "all"):
        fees = ledger()
        print(fees["totals"])
        save(OUT / "usage.json", fees)
    if choice in ("lab", "all"):
        lab_results()
    if choice in ("verification", "all"):
        verified()
