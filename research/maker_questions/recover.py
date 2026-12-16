"""Check gaps against archived Steam pages and stage a separate, inactive review update."""

import argparse
import json
import os
from collections import Counter, defaultdict
from contextlib import ExitStack
from hashlib import sha256
from pathlib import Path

from funatlas.flash import Flash
from funatlas.studio.billing import SCALE
from funatlas.studio.sources import Span
from funatlas.studio.updates import apply, approve, load
from funatlas.studio.updates import digest as revision
from scripts.studio.field.audit import require, tsv
from scripts.studio.field.backfill import packet_keys, save
from scripts.studio.field.backfill_audit import amounts, ledger, reviewed_update
from scripts.studio.field.backfill_run import process
from scripts.studio.field.capture import digest, streams_for
from scripts.studio.field.depth_audit import audit, publish
from scripts.studio.field.precision_sample import file_hash
from scripts.studio.field.provider import FieldModel
from scripts.studio.field.replay import read
from scripts.studio.field.selection import Fragment, source_for, windows

from .run import HERE, questions
from .score import SOURCE, ratings
from .trace import LIMIT, prior

DEST = HERE / "followup"
LOCKED = {
    "trace.json": "6cd875ec47a0c83b815129d9a20474cbec25520d9da868e55c21a0efd9effd97",
    "readings.tsv": "f7e9105df0119e332faf445810abbb8a6052e7bac317211b12fdf1753cd94aa5",
}


class Budget(FieldModel):
    def check_reservation(self, db, now, estimate):
        super().check_reservation(db, now, estimate)
        used = db.execute(
            "SELECT coalesce(sum(amount),0) FROM requests WHERE stage GLOB 'makertrace04-*'"
        ).fetchone()[0]
        if used + estimate > 45 * SCALE // 100:
            raise RuntimeError("Follow-up research budget exhausted")

    def measure(self, stage, body):
        return super().measure("makertrace04-" + stage, body)


def inspect(pack):
    for name, expected in LOCKED.items():
        require(file_hash(DEST / name) == expected, "Source reading changed")
    report = read(DEST / "trace.json")
    items = questions()[::4]
    require(list(report) == [r["id"] for r in items], "Unexpected diagnosis set")
    mapping = {
        (str(i), str(j)): (q, r["key"])
        for i, (q, group) in enumerate(report.items(), 1)
        for j, r in enumerate(group["examples"], 1)
    }
    marks = ratings(tsv(DEST / "readings.tsv"), mapping, SOURCE)
    previous = prior()
    documents = {k.rsplit("-", 1)[0] for k in previous}
    retained = {note.source for note in pack.notes.values()}
    queue = {}
    summary = {}
    for item in items:
        label = item["id"]
        group = report[label]
        stats = Counter()
        require(len(group["examples"]) <= LIMIT, "Too many examples")
        for record in group["examples"]:
            key = record["key"]
            source = key.rsplit("-", 1)[0]
            require(
                key == f"g{record['app']}-r{record['sha256'][:14]}-{record['span'][:10]}"
                and pack.genres[record["app"]] == item["genre"]
                and record["sampled"] == (source in documents)
                and record["exact_window"] == (key in previous)
                and record["retained"] == (source in retained),
                "Changed example, sampling history or source",
            )
            level = marks[label, key]["support"]
            stats[level] += 1
            if level == "direct":
                if record["retained"]:
                    stats["already_present"] += 1
                elif record["exact_window"]:
                    stats["previously_checked"] += 1
                else:
                    stats["different_passage" if record["sampled"] else "unread_review"] += 1
                    queue[key] = record
        summary[label] = dict(stats)
    return summary, queue


def recover(record, root, pack):
    app = record["app"]
    folder = root / str(app)
    for stream in streams_for(folder):
        if not stream.startswith("en-"):
            continue
        page = read(folder / (stream + ".json"))
        require(
            page["app"] == app
            and page["stream"] == stream
            and page["until"] == int(pack.plan.cutoff.timestamp()),
            "Mismatched Steam sample",
        )
        for row in page["records"]:
            if row["sha256"] != record["sha256"]:
                continue
            source = source_for(f"g{app}", row, page["fetched"])
            start, stop = record["start"], record["end"]
            text = row["text"].encode()[start:stop].decode()
            require(
                0 <= start < stop
                and stop - start == len(text.encode())
                and source.created == source.updated
                and source.created <= page["until"] <= source.fetched.timestamp()
                and source.language == "english"
                and source.channel == "review"
                and digest(text) == record["span"]
                and any(
                    s == text and len(row["text"][:idx].encode()) == start
                    for idx, s in windows(row["text"], patch=False, chinese=False)
                ),
                "Unverified or ineligible review passage",
            )
            span = Span(start=start, end=stop, sha256=record["span"])
            suffix = "up" if source.recommended else "down"
            stratum = f"{stream}-{suffix}" if stream.endswith("recent") else stream
            result = Fragment(
                source, span, text, stratum, 0, pack.catalog[app].title, "", pack.genres[app]
            )
            require(result.key == record["key"], "Unexpected key")
            return result
    raise ValueError("Archived review unavailable")


def seal(folder, pack, events, proposals, masked):
    ledger_data = b"".join((json.dumps(r, separators=(",", ":")) + "\n").encode() for r in events)
    bodies = b"".join((r.model_dump_json(exclude_none=True) + "\n").encode() for r in proposals)
    manifest = dict(
        dataset=pack.revision,
        selection_sha256=file_hash(DEST / "selection.json"),
        ledger_sha256=sha256(ledger_data).hexdigest(),
        proposals_sha256=sha256(bodies).hexdigest(),
        masked_sha256=sha256(masked).hexdigest(),
        proposals=len(proposals),
    )
    for path, content in (
        (DEST / "ledger.jsonl", ledger_data),
        (folder / "panels.jsonl", masked),
        (folder / "proposals.jsonl", bodies),
    ):
        if not path.exists():
            with path.open("xb") as f:
                f.write(content)
        require(path.read_bytes() == content, "Different proposals or billing record")
    target = DEST / "seal.json"
    if not target.exists():
        save(target, manifest)
    require(read(target) == manifest, "Changed review seal")
    print("For independent review", len(proposals))


def save_chain(folder, expected, base, first, second, third):
    """Write the reviewed chain into a new local archive without selecting a live edition."""
    require(revision(third) == expected, "Different follow-up checksum")
    folder.mkdir(mode=0o700, exist_ok=False)
    parent_path = publish(base, first, second, folder, third.parent)
    state = load(base.pack, parent_path)
    archived = approve(state, third, folder, expected=expected)
    reopened = load(base.pack, archived)
    require(
        reopened.pack.revision == expected
        and not reopened.high_water
        and reopened.pack.plan.cutoff == base.original_cutoff,
        "Wrong collection or cutoff",
    )
    return archived


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--capture", type=Path)
    cli.add_argument("--private", type=Path)
    cli.add_argument(
        "--archive", type=Path, help="Write all three reviewed updates into a new directory"
    )
    cli.add_argument("--expected", help="Operator-inspected SHA-256 of the final child")
    cli.add_argument("--prepare", action="store_true", help="Rebuild the ten immutable passages")
    cli.add_argument(
        "--live", action="store_true", help="Pay to read uncached inputs during preparation"
    )
    cli.add_argument(
        "--stage", action="store_true", help="Stage the independently checked observations once"
    )
    args = cli.parse_args()
    if bool(args.archive) != bool(args.expected) or (args.archive and (args.prepare or args.stage)):
        cli.error("Use --archive and --expected together, after review")
    if (
        (args.live and not args.prepare)
        or (args.prepare and (args.stage or not args.capture or not args.private))
        or (args.stage and not args.private)
    ):
        cli.error("Use --prepare --capture DIR --private DIR [--live] or --stage --private DIR")
    base, first, second, _ = audit()
    state = apply(apply(base, first), second)
    groups, queue = inspect(state.pack)
    by_app = defaultdict(list)
    for key, r in queue.items():
        by_app[str(r["app"])].append(key)
    plan = dict(dataset=state.pack.revision, packets=dict(by_app), groups=groups, files=LOCKED)
    target = DEST / "selection.json"
    if args.prepare:
        batches = defaultdict(list)
        for r in queue.values():
            batches[r["app"]].append(recover(r, args.capture, state.pack))
        require(packet_keys(batches) == plan["packets"], "Different private records")
        if not target.exists():
            save(target, plan)
        require(read(target) == plan, "Different plan")
        (args.private / "receipts").mkdir(mode=0o700, parents=True, exist_ok=True)
        if args.live:
            require("FUNATLAS_DAILY_CNY" not in os.environ, "Keep the standard daily budget")
        with ExitStack() as stack:
            meter = Budget(stack.enter_context(Flash())) if args.live else None
            seal(args.private, state.pack, *process(state.pack, batches, args.private, 2, meter))
        return
    require(read(target) == plan, "Changed selected windows")
    charges, decisions = ledger(state.pack, plan, directory=DEST)
    delta, child, _, checks = reviewed_update(
        state, decisions, DEST, args.private if args.stage else None
    )
    result = dict(
        **checks,
        **amounts(charges, charges),
        candidates=len(queue),
        proposals=len(decisions),
        admitted=len(delta.observations),
        growth=len(child.pack.notes) - len(state.pack.notes),
    )
    if args.stage:
        save(DEST / "summary.json", result)
    require(
        result == read(DEST / "summary.json") and result["growth"] == result["admitted"],
        "Changed follow-up",
    )
    print(result)
    if args.archive:
        print(save_chain(args.archive, args.expected, base, first, second, delta))


if __name__ == "__main__":
    main()
