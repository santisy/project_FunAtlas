"""Reconstruct the first breadth pass and mix accepted and held proposals for independent reading."""

import argparse
import json
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from research.label_recovery.panel import same_or_new
from scripts.studio.field.decision_ledger import Ledger

from . import audit_table, entailment, expansion, transport, work
from .cards import Card
from .claim_audit import sample
from .claim_report import AUDITS
from .decision_pass import PRIVATE
from .inventory import resolve
from .queue import file_hash
from .reading import Item
from .receipts import Cache, canonical, session
from .run import read_lines, save

PANEL = {
    "a": (("priority", 0, 2), ("control", 0, 3)),
    "b": (("priority", 2, 3),),
    "c": (("priority", 5, 3),),
    "d": (("priority", 8, 3),),
}


def fetch(wave, sections, *, replay=True):
    groups, plan = expansion.prepare(wave)
    ledger = transport.ReservedDecision(Ledger()) if replay else None
    cache = transport.ReservedFlash(Cache()) if replay else None
    refs = []
    results = []
    files = {}
    method = work.method()
    for kind, start, take in sections:
        folder = expansion.folder(wave, kind)
        seal = folder / "method.json"
        work.check_file(seal)
        if json.loads(seal.read_bytes()) != {**method, "batch": plan["groups"][kind]["sha256"]}:
            raise ValueError("Unsealed extraction")
        for number, batch in work.blocks(groups[kind], start, take):
            path = work.output(folder, number, False)
            work.check_file(path)
            name = kind + "/" + path.name
            if name in files:
                raise ValueError("Duplicate block")
            files[name] = file_hash(path)
            partition = list(read_lines(path))
            for ref, record in zip(batch, partition, strict=True):
                work.validate(ref, record, False)
            if replay:

                def one(ref):
                    return transport.assess(ledger, None, cache, ref)

                with ThreadPoolExecutor(max_workers=4) as pool:
                    if list(pool.map(one, batch)) != partition:
                        raise ValueError("Provider replay mismatch")
            refs.extend(batch)
            results.extend(partition)
    if not refs or len({r["document"] for r in refs}) != len(refs):
        raise ValueError("Empty or overlapping extraction")
    return (
        refs,
        results,
        dict(
            wave=wave,
            batch=file_hash(expansion.PUBLIC / (wave + ".json")),
            files=files,
            method=method,
            rows=len(refs),
            outcome=dict(Counter(r["outcome"] for r in results)),
        ),
    )


def packet(part, refs, results, binding):
    if part not in PANEL:
        raise ValueError("Invalid breadth panel")
    name = "breadth-" + part
    seal = AUDITS / (name + "-sources.json")
    inputs = dict(
        binding,
        sections=PANEL[part],
        workflow=file_hash(Path(__file__)),
        evaluation=file_hash(Path(entailment.__file__)),
        protocol=file_hash(Path(__file__).with_name("breadth-plan.md")),
    )
    same_or_new(seal, canonical(inputs) + b"\n")
    candidates = defaultdict(list)
    for ref, result in zip(refs, results, strict=True):
        work.validate(ref, result, False)
        if "proposal" in result:
            label = "passed" if "checked" in result else "held"
            candidates[label].append(
                dict(key=result["key"], card=result["proposal"], passage=resolve(ref)["passage"])
            )
    sample(
        name,
        {
            "passed": (candidates["passed"], len(candidates["passed"])),
            "held": (candidates["held"], min(24, len(candidates["held"]))),
        },
        [seal],
    )
    return name


def scopes(refs, results, *, live=False, workers=6):
    matched = [
        (ref, result) for ref, result in zip(refs, results, strict=True) if "checked" in result
    ]
    with session(live) as cache, ThreadPoolExecutor(max_workers=workers) as pool:
        safe = transport.ReservedFlash(cache)

        def check(pair):
            ref, result = pair
            item = Item(ref["item"], resolve(ref)["passage"])
            return dict(
                key=item.key, **entailment.check(safe, item, Card.model_validate(result["checked"]))
            )

        return list(pool.map(check, matched))


def scope_file(name):
    return PRIVATE / (name + "-scope.jsonl")


def inspect_scope(name, refs, results, *, live=False, workers=6):
    path = scope_file(name)
    if not live and not path.is_file():
        raise ValueError("Missing external reading")
    records = scopes(refs, results, live=live, workers=workers)
    save(path, records)
    print(name, "scope", len(records), dict(Counter(r["verdict"] for r in records)))
    return {r["key"]: r for r in records}


def run(action, part, live=False, workers=6):
    if live and action != "scope":
        raise ValueError("Only the scope check accepts --live")
    refs, results, binding = fetch("coverage", PANEL[part], replay=action != "scope")
    name = packet(part, refs, results, binding)
    if action in ("scope", "audit"):
        checks = inspect_scope(name, refs, results, live=live, workers=workers)
        if action == "audit":
            grade = audit_table.export(name, refs, results)
            _, votes, _ = audit_table.validated_votes(name)
            endorsed = [k for k, row in checks.items() if row["verdict"] == "ok"]
            if endorsed:
                summary = audit_table.by_group(endorsed, votes)
                subset = dict(
                    input=file_hash(AUDITS / (name + "-results.json")),
                    scope=file_hash(scope_file(name)),
                    agreement=summary,
                    qualified=audit_table.test_rule(summary),
                )
                same_or_new(AUDITS / (name + "-scope.json"), canonical(subset) + b"\n")
                print(grade["groups"]["all"], len(endorsed), summary["all_three"]["both_yes"])


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("action", choices=("packet", "audit", "scope"))
    cli.add_argument("part", choices=PANEL)
    cli.add_argument("--workers", type=int, choices=range(1, 41), default=6)
    cli.add_argument("--live", action="store_true")
    run(**vars(cli.parse_args()))
