"""Deepen the five additional groups from previously unused Steam review passages only."""

import argparse
import json
import os
from contextlib import ExitStack
from datetime import timedelta
from hashlib import sha256
from pathlib import Path

from funatlas.flash import Flash
from funatlas.studio.billing import SCALE
from funatlas.studio.updates import apply
from funatlas.studio.usage import peak

from ..isolation import ROOT
from .audit import require
from .backfill import packet_keys, previous, remaining, save, verified
from .backfill_audit import audit as first_round
from .backfill_audit import coverage
from .backfill_run import process
from .precision_sample import file_hash
from .provider import FieldModel
from .replay import read
from .selection import groups

DEST = ROOT / "eval/v04/depth-round"
PLAN = "34ac17bc9e256093706cd6b1270fbf07c4fd1751e57c3f0453414aaa20dc729b"
LIMIT = 21


class ReviewBudget(FieldModel):
    """Use the same meter lock as every other client and a cross-day study ceiling."""

    def check_reservation(self, db, now, estimate):
        super().check_reservation(db, now, estimate)
        if peak(now, set()) or peak(now + timedelta(minutes=5), set()):
            raise RuntimeError("This reading budget permits off-peak requests only")
        used = db.execute(
            "SELECT coalesce(sum(amount),0) FROM requests WHERE stage GLOB 'deepen04-*'"
        ).fetchone()[0]
        if used + estimate > 2 * LIMIT * SCALE:
            raise RuntimeError("Review allocation ceiling reached. No request was sent.")

    def measure(self, stage, body):
        return super().measure("deepen04-" + stage, body)


def allowance(documents, topics, unused):
    if documents < 3 or unused < 8 or (documents >= 10 and topics >= 3):
        return 0
    return min(unused, 80, 12 + 10 * max(1, 10 - documents))


def allocate(parent, earlier):
    targets = {}
    for row in earlier["eligible"]:
        app = row["app"]
        unused = earlier["available"][str(app)] - len(earlier["packets"].get(str(app), []))
        documents, topics = coverage(parent, app)
        count = allowance(len(documents), len(topics), unused)
        if count:
            targets[str(app)] = count
    return targets


def short_digest(key):
    return key.rsplit("-", 1)[0].split("-r")[-1]


def exclusions(base, earlier):
    _, blocked = previous()
    blocked.update(s.sha256[:14] for s in base.sources.values())
    blocked.update(g.sha256[:14] for g in base.catalog.values())
    blocked.update(short_digest(k) for batch in earlier["packets"].values() for k in batch)
    return blocked


def private_batches(base, parent, earlier, capture):
    blocked = exclusions(base, earlier)
    spans = {n.span.sha256 for n in parent.notes.values()} | {
        p.span.sha256 for p in base.proposals.values()
    }
    targets = allocate(parent, earlier)
    batches = {}
    for app in sorted(map(int, targets)):
        strata, _ = groups(app, base, capture)
        candidates = remaining(strata, int(base.plan.cutoff.timestamp()), blocked, spans)
        chosen = candidates[: targets[str(app)]]
        batches[app] = chosen
        blocked.update(f.source.sha256[:14] for f in chosen)
        spans.update(f.span.sha256 for f in chosen)
    return batches


def confirm(base, parent, earlier, directory=DEST):
    require(file_hash(ROOT / "docs/v04/depth-round-plan.md") == PLAN, "Changed depth plan")
    path = directory / "selection.json"
    plan = read(path)
    targets = allocate(parent, earlier)
    require(
        file_hash(path) == (directory / "selection.sha256").read_text().strip()
        and plan["plan"] == PLAN
        and plan["base"] == base.revision
        and plan["parent"] == parent.revision
        and plan["allocation"] == targets
        and list(plan["packets"]) == list(map(str, sorted(map(int, targets)))),
        "Unbound depth selection",
    )
    seen = exclusions(base, earlier)
    for app, keys in plan["packets"].items():
        sources = {short_digest(k) for k in keys}
        require(
            0 < len(keys) == len(sources) <= targets[app]
            and not (sources & seen)
            and all(k.startswith("g" + app + "-r") for k in keys),
            "Repeated or out-of-scope document",
        )
        seen.update(sources)
    return plan


def seal(private, parent, events, proposals, masked):
    ledger = b"".join((json.dumps(r, separators=(",", ":")) + "\n").encode() for r in events)
    records = b"".join((r.model_dump_json(exclude_none=True) + "\n").encode() for r in proposals)
    manifest = dict(
        dataset=parent.revision,
        selection_sha256=file_hash(DEST / "selection.json"),
        ledger_sha256=sha256(ledger).hexdigest(),
        proposals_sha256=sha256(records).hexdigest(),
        masked_sha256=sha256(masked).hexdigest(),
        proposals=len(proposals),
    )
    for name, content in (
        (DEST / "ledger.jsonl", ledger),
        (private / "panels.jsonl", masked),
        (private / "proposals.jsonl", records),
    ):
        if not name.exists():
            with name.open("xb") as f:
                f.write(content)
        require(name.read_bytes() == content, "The reviewed inputs changed")
    if not (DEST / "seal.json").exists():
        save(DEST / "seal.json", manifest)
    require(read(DEST / "seal.json") == manifest, "The allocation seal changed")
    print(manifest)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("mode", choices=("select", "process", "seal"))
    cli.add_argument("--capture", type=Path, required=True)
    cli.add_argument("--private", type=Path)
    cli.add_argument("--workers", type=int, choices=range(1, 17), default=4)
    cli.add_argument("--live", action="store_true")
    args = cli.parse_args()
    if args.live and args.mode != "process":
        cli.error("Only process can use metered generation")
    if not args.private and args.mode != "select":
        cli.error("Use a private receipt directory")
    os.umask(0o077)
    state, first, _ = first_round()
    base = state.pack
    parent = apply(state, first).pack
    earlier = verified(base)
    batches = private_batches(base, parent, earlier, args.capture)
    if args.mode == "select":
        DEST.mkdir()
        selection = DEST / "selection.json"
        save(
            selection,
            dict(
                plan=PLAN,
                base=base.revision,
                parent=parent.revision,
                allocation=allocate(parent, earlier),
                packets=packet_keys(batches),
            ),
        )
        with (DEST / "selection.sha256").open("x") as f:
            print(file_hash(selection), file=f)
    plan = confirm(base, parent, earlier)
    require(packet_keys(batches) == plan["packets"], "Changed private batches")
    print(
        "Reading",
        sum(map(len, batches.values())),
        "passages for",
        len(batches),
        "games",
        flush=True,
    )
    if args.mode == "select":
        return
    (args.private / "receipts").mkdir(mode=0o700, parents=True, exist_ok=True)
    with ExitStack() as stack:
        meter = ReviewBudget(stack.enter_context(Flash())) if args.live else None
        result = process(parent, batches, args.private, args.workers, meter)
    if args.mode == "seal":
        seal(args.private, parent, *result)


if __name__ == "__main__":
    main()
