"""Resolve sealed historical review windows and prepare one private masked editorial pass."""

import argparse
import json
import os
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from datetime import timedelta
from hashlib import sha256
from pathlib import Path

from funatlas.flash import Flash
from funatlas.studio.billing import SCALE
from funatlas.studio.fieldwork import expanded_pack
from funatlas.studio.usage import peak

from .. import refresh
from ..v4_activation import receipt
from .audit import require
from .backfill import DEST, history, packet_keys, save, verified
from .precision_sample import file_hash
from .provider import FieldModel
from .qualified import qualify
from .release import Registry
from .replay import read


class BackfillModel(FieldModel):
    """Limit the whole experiment, even when resumed across processes and UTC days."""

    def check_reservation(self, db, now, estimate):
        super().check_reservation(db, now, estimate)
        if peak(now, set()) or peak(now + timedelta(minutes=5), set()):
            raise RuntimeError("The review budget permits off-peak calls only")
        used = db.execute(
            "SELECT coalesce(sum(amount),0) FROM requests WHERE utc >= ? AND stage GLOB 'backfill04-*'",
            ("2026-12-15T21:54",),
        ).fetchone()[0]
        if used + estimate > 30 * SCALE:
            raise RuntimeError("Historical review budget reached. No new request was sent.")

    def measure(self, stage, body):
        return super().measure("backfill04-" + stage, body)


def check_game(app, batch, private, meter, admission, precision):
    appraisals = {}
    candidates, calls = refresh.annotate(
        batch, app, private, meter, admission, appraisals=appraisals
    )
    results = []
    for candidate in sorted(candidates, key=lambda c: c.row.note.key):
        key = candidate.row.note.key
        result = qualify(candidate, precision, private, meter)
        verdict = result["checks"][-1]
        calls.extend(c for step in result["checks"] for c in step["calls"])
        disputed, unsupported = appraisals[key]
        results.append(
            (
                candidate,
                dict(
                    key=key,
                    disputed=disputed,
                    unsupported=unsupported,
                    verdict=verdict["verdict"],
                    request=verdict["calls"][-1]["input_sha256"],
                ),
            )
        )
    return results, [receipt(r) for r in calls]


def mask_order(keys):
    def key_order(key):
        return sha256(("funatlas-backfill-1/mask/" + key).encode()).digest(), key

    return {key: f"m{i:04d}" for i, key in enumerate(sorted(keys, key=key_order), 1)}


def process(pack, batches, private, workers, meter):
    admission = refresh.verify()[0]
    precision = refresh.precision_policy()[0]
    require(admission["eligible"] and precision["eligible"], "Registration has no eligible policy")
    registry = Registry(pack, set(), until=int(pack.plan.cutoff.timestamp()))
    ledgers, sources = [], {}

    def work(app):
        return check_game(
            app, batches[app], private, meter, admission["methods"], precision["methods"]
        )

    with ThreadPoolExecutor(max_workers=workers) as pool:
        apps = sorted(batches)
        for app, (results, charges) in zip(apps, pool.map(work, apps), strict=True):
            decisions = []
            for candidate, outcome in results:
                if outcome["verdict"] == "pass":
                    disposition = registry.register(candidate)
                    outcome["edition_check"] = disposition
                    if disposition == "published":
                        sources[outcome["key"]] = candidate.fragment.text
                decisions.append(outcome)
            ledgers.append(dict(app=app, checks=decisions, calls=charges))
            print(len(ledgers), "of", len(batches), "packages checked", flush=True)
    by_key = {row.note.key: row for row in registry.accepted}
    panels = []
    for key, label in mask_order(sources).items():
        row = by_key[key]
        note = row.note.model_dump(
            mode="json",
            exclude_none=True,
            include={"statement", "topics", "kind", "limit", "experience"},
        )
        panels.append(
            dict(id=label, title=pack.catalog[row.app].title, passage=sources[key], proposal=note)
        )
    masked = "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in panels).encode()
    return ledgers, registry.accepted, masked


def bind(private, pack, ledgers, proposals, masked, prepare):
    roster = DEST / "ledger.jsonl"
    sheet = private / "panels.jsonl"
    candidates = private / "proposals.jsonl"
    seal = DEST / "seal.json"
    events = "".join(json.dumps(r, separators=(",", ":")) + "\n" for r in ledgers).encode()
    raw = "".join(row.model_dump_json(exclude_none=True) + "\n" for row in proposals).encode()
    record = dict(
        dataset=pack.revision,
        selection_sha256=file_hash(DEST / "selection.json"),
        ledger_sha256=sha256(events).hexdigest(),
        masked_sha256=sha256(masked).hexdigest(),
        proposals_sha256=sha256(raw).hexdigest(),
        proposals=len(proposals),
    )
    if prepare:
        require(
            not any(p.exists() for p in (roster, sheet, candidates, seal)),
            "Historical review already prepared",
        )
        for path, blob in ((roster, events), (sheet, masked), (candidates, raw)):
            with path.open("xb") as f:
                f.write(blob)
        save(seal, record)
    require(
        read(seal) == record
        and sheet.read_bytes() == masked
        and candidates.read_bytes() == raw
        and roster.read_bytes() == events,
        "Private replay changed",
    )
    print(record)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--private", type=Path, required=True)
    cli.add_argument("--capture", type=Path, required=True)
    cli.add_argument("--workers", type=int, choices=range(1, 17), default=4)
    cli.add_argument(
        "--live", action="store_true", help="Authorize metered calls for missing receipts"
    )
    cli.add_argument(
        "--seal", action="store_true", help="Prepare a review with saved receipts only"
    )
    args = cli.parse_args()
    if args.live and args.seal:
        cli.error("Replay offline to seal a completed run")
    os.umask(0o077)
    pack = expanded_pack()
    plan = verified(pack)
    batches = history(pack, args.capture, expected=plan)
    require(packet_keys(batches) == plan["packets"], "Mismatched private selection")
    (args.private / "receipts").mkdir(parents=True, mode=0o700, exist_ok=True)
    with ExitStack() as stack:
        meter = BackfillModel(stack.enter_context(Flash())) if args.live else None
        result = process(pack, batches, args.private, args.workers, meter)
    if not args.live:
        bind(args.private, pack, *result, args.seal)


if __name__ == "__main__":
    main()
