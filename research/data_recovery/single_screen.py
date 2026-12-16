"""Verify a Decision passage screen and four Flash readings on previously unseen review cohorts."""

import argparse
import re
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from itertools import batched
from pathlib import Path
from time import monotonic

from research.label_recovery.panel import check, same_or_new
from scripts.studio.field.decision_ledger import BudgetStop, Ledger, decode

from . import (
    audit_table,
    breadth_report,
    entailment,
    expansion,
    index_report,
    inventory,
    reread,
    transport,
    work,
)
from .cards import Card
from .claim_report import AUDITS
from .inventory import resolve
from .queue import PARENT, file_hash
from .reading import Item
from .receipts import canonical, digest, private_root, session
from .run import save

PLAN = Path(__file__).with_name("screen-path-plan.md")
WAVES = ("depth", "tail", "earlier")
DIRECTORY = expansion.LOCAL / "primary-screen"
ROUTES = {"priority": {"prioritize"}, "control": {"retain", "audit"}}
STAGES = ("screen", "draft", "first_check", "second_check", "limits_check")


def method():
    """Do not use this procedure unless the independent comparison and the base checks passed."""
    confirmation = index_report.panel("confirmation")
    check(
        breadth_report.verify()["qualified"]
        and audit_table.test_rule(confirmation["scores"]["passed"]),
        "Screen-only trial not qualified",
    )
    return dict(
        policy=file_hash(PLAN),
        parent=PARENT,
        code=file_hash(Path(__file__)),
        evaluation=file_hash(Path(entailment.__file__)),
        reading=file_hash(Path(reread.__file__)),
        order=file_hash(Path(expansion.__file__)),
        original=work.method(),
        panels=file_hash(breadth_report.SUMMARY),
        confirmation=file_hash(AUDITS / "index-confirmation-results.json"),
    )


def digests(record):
    hashes = (
        record["screen"],
        record["request"],
        record["final_request"],
        record["reread"]["request"],
        record["scope"]["request"],
    )
    check(
        len(set(hashes)) == len(STAGES) and all(re.fullmatch("[a-f0-9]{64}", v) for v in hashes),
        "Missing or repeated primary screen or Flash receipt",
    )
    return hashes


def validate(ref, result, kind):
    check(
        ref["cohort"] == "candidate"
        and ref["route"] in ROUTES[kind]
        and result["key"] == ref["item"]
        and result["screen"] == ref["request"]
        and result["outcome"] != "review"
        and "independent" not in result,
        "Wrong population or assessment stage",
    )
    supported = result["outcome"] == "supported"
    check(
        supported == ("checked" in result)
        and (result["outcome"] == "transport") == ("hold" in result),
        "Invalid result state",
    )
    if supported:
        scope = result["scope"]
        check(
            result["checked"] == result["proposal"]
            and result["reread"]["decision"] == "ok"
            and result["reread"].get("mode") == result["checked"]["mode"]
            and len(result["checked"]["topics"]) == 1
            and result["checked"]["topics"][0] in result["reread"].get("topics", [])
            and len(result.get("proof", [])) == 2
            and "hold" not in scope
            and scope["verdict"] == "ok"
            and scope["checks"] == {k: "yes" for k in entailment.CRITERIA},
            "No unanimous checklist",
        )
        digests(result)


def assess(ledger, cache, ref):
    """Use the same source, clause, independent reread and scope checks as the replication."""
    record = transport.assess(ledger, None, cache, ref, first_only=True)
    if record["outcome"] != "review":
        return record
    item = Item(ref["item"], resolve(ref)["passage"])
    card = Card.model_validate(record["proposal"])
    try:
        second = reread.read(cache, item, card)
    except transport.Unresolved as error:
        return dict(record, outcome="transport", hold=error.info)
    record["reread"] = second
    if second["decision"] != "ok":
        return dict(record, outcome="reread-" + second["decision"])
    scope = entailment.check(cache, item, card)
    record["scope"] = scope
    if scope["verdict"] == "transport":
        return dict(record, outcome="transport", hold=scope["hold"])
    if scope["verdict"] != "ok":
        return dict(record, outcome="scope-" + scope["verdict"])
    return dict(record, outcome="supported", checked=card.model_dump())


def frame(wave, pool, start, end):
    """Precompute only finalized priority decisions. The control selection needs the full wave."""
    check(wave in WAVES and pool in expansion.SEGMENTS[wave], "Wrong wave")
    older = wave == "earlier"
    path = inventory.OLDER_MANIFEST if older else inventory.MANIFEST
    original = decode(path.read_bytes())
    low, high = expansion.SEGMENTS[wave][pool]
    source = original["queues"][pool]
    check(
        low <= start <= end <= (high or source["eligible"])
        and source["queue"] == file_hash(inventory.data_path(pool))
        and source["parent"] == PARENT
        and original["routing"] == file_hash(inventory.PUBLIC / "thresholds.json"),
        "Outside approved precomputation frame",
    )
    inventory.register()
    with inventory.inventory(older=older) as db:
        data = list(
            db.execute(
                "SELECT * FROM inputs WHERE pool=? AND ordinal BETWEEN ? AND ? ORDER BY ordinal",
                (pool, start, end),
            )
        )
    check(
        all(
            r["ordinal"] == i and r["route"] and r["response"]
            for i, r in zip(range(start, end + 1), data, strict=True)
        ),
        "Unfinished input or gap",
    )
    groups, _ = expansion.classify(data, expansion.exclusions())
    selected = expansion.ordered(groups["priority"])
    return selected, dict(
        pool=pool,
        start=start,
        end=end,
        inventory=file_hash(path),
        priority=expansion.stats(selected),
    )


def folder(wave, kind):
    check(wave in WAVES and kind in ROUTES, "Unknown population")
    return DIRECTORY / (wave + "-" + kind)


def output(wave, kind, block):
    return folder(wave, kind) / f"result-{block:05d}.jsonl"


def contract(wave, kind, manifest):
    check(
        wave in WAVES
        and kind in ROUTES
        and manifest["method"] == file_hash(Path(expansion.__file__)),
        "Unexpected population",
    )
    return dict(**method(), wave=wave, kind=kind, batch=manifest["groups"][kind]["sha256"])


def run(wave, kind, *, pool=None, start=None, end=None, workers=12, live=False):
    check(
        wave in WAVES and kind in ROUTES and 1 <= workers <= 48, "Unsupported wave or worker count"
    )
    warm = pool is not None
    if warm:
        check(live and kind == "priority" and start and end, "Invalid private cache request")
        refs, frame_info = frame(wave, pool, start, end)
        metadata = dict(**method(), wave=wave, frame=frame_info)
        directory = DIRECTORY / "partial" / f"{wave}-{pool}-{start}-{end}"
    else:
        check(start is None and end is None, "Unexpected subset")
        groups, manifest = expansion.prepare(wave)
        refs = groups[kind]
        metadata = contract(wave, kind, manifest)
        directory = folder(wave, kind)
    path = directory / "method.json"
    work.check_file(path)
    seal = canonical(metadata) + b"\n"
    if live:
        private_root(directory)
        same_or_new(path, seal)
    check(path.read_bytes() == seal, "Processing changed")
    began = monotonic()
    ledger = Ledger()
    verified = transport.ReservedDecision(ledger)
    outcomes = Counter()
    with session(live) as engine, ThreadPoolExecutor(max_workers=workers) as executor:
        cache = transport.ReservedFlash(engine)

        def one(ref):
            result = assess(verified, cache, ref)
            validate(ref, result, kind)
            return result

        for number, block in enumerate(batched(refs, expansion.WIDTH)):
            if live:
                with ledger.db() as account:
                    if account.execute("SELECT stopped FROM account WHERE id=1").fetchone()[0]:
                        raise BudgetStop("Decision spending limit reached")
            records = list(executor.map(one, block))
            outcomes.update(r["outcome"] for r in records)
            target = directory / f"result-{number:05d}.jsonl"
            work.check_file(target)
            check(live or target.is_file(), "Missing primary screen results")
            save(target, records)
            print(
                wave,
                kind,
                number,
                len(block),
                outcomes.total(),
                outcomes["supported"],
                outcomes["transport"],
                round(monotonic() - began, 1),
                flush=True,
            )
    print(wave, kind, "partial" if warm else "complete", len(refs), dict(outcomes), digest(seal))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("wave", choices=WAVES)
    parser.add_argument("kind", choices=ROUTES)
    parser.add_argument("--pool", choices=("older", "extension", "fresh"))
    parser.add_argument("--start", type=int)
    parser.add_argument("--end", type=int)
    parser.add_argument("--workers", type=int, default=12)
    parser.add_argument("--live", action="store_true")
    run(**vars(parser.parse_args()))
