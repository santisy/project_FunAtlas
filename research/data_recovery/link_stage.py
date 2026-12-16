"""Derive exact interaction pairs from the next published notes under the confirmed method."""

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from research.label_recovery.panel import check

from . import (
    edition,
    format_trial,
    index_report,
    interaction_audit,
    interaction_report,
    interactions,
    inventory,
    review_census,
    snapshot,
    supplement,
    transport,
    work,
)
from .claim_report import AUDITS
from .decision_pass import PRIVATE
from .queue import file_hash
from .reading import Item
from .receipts import canonical, digest, session
from .restore import ROOT
from .run import save

PLAN = Path(__file__).with_name("interaction-index-plan.md")
STAGES = (*review_census.WAVES, *("census-" + w for w in review_census.WAVES))


def paths(stage):
    check(stage in STAGES, "Unregistered interaction stage")
    return tuple(
        AUDITS / f"links-{stage}-{name}"
        for name in (
            "inputs.json",
            "run.json",
            "proposals.tsv",
            "packets.json",
            "votes.tsv",
            "audit.json",
        )
    )


def qualification():
    check(
        interaction_report.render().encode() == interaction_report.REPORT.read_bytes(),
        "Unverified relation method",
    )
    result = interaction_audit.public("confirmation")
    check(result["qualified"] is True, "Method did not qualify")
    return dict(
        plan=file_hash(PLAN),
        method=file_hash(Path(__file__)),
        study=file_hash(interaction_report.REPORT),
        result=digest(canonical(result)),
        extraction=file_hash(Path(interactions.__file__)),
    )


def identity(stage, release):
    info, order = edition.read(release)
    check(stage in STAGES and order[-1] == stage, "Edition must end with the named stage")
    grades = snapshot.review_grades([stage])
    manifest = supplement.DEST / stage / "manifest.json"
    check(
        len(grades) == index_report.read_json(manifest)["counts"]["passed"]
        and set(grades).isdisjoint(snapshot.review_grades(order[:-1])),
        "Unexpected edition membership",
    )
    return grades, dict(
        stage=stage,
        release=release,
        revision=info["revision"],
        manifest=file_hash(manifest),
        edition=file_hash(edition.location(release)),
        keys=digest(canonical(list(grades))),
        **qualification(),
    )


def frame(stage, release):
    grades, proof = identity(stage, release)
    pack = edition.load(release).pack
    tasks = []
    older = stage.removeprefix("census-") == "earlier"
    with inventory.inventory(older=older) as db:
        for key in grades:
            ref = db.execute("SELECT * FROM inputs WHERE item=?", (key,)).fetchone()
            check(
                ref is not None and ref["cohort"] == "candidate" and ref["route"] == "prioritize",
                "Unadmitted source",
            )
            data = inventory.resolve(ref)
            note = pack.notes[key]
            source = pack.sources[note.source]
            check(
                ref["app"] == pack.apps[key]
                and source.channel == "review"
                and data["source"] == source.model_dump(mode="json")
                and data["span"] == note.span.model_dump()
                and digest(data["passage"].encode()) == note.span.sha256
                and source.sha256 == note.digest == ref["document"]
                and note.experience
                and not note.experience.response
                and not note.experience.condition,
                "Broken source linkage",
            )
            Item(key, data["passage"]).public_safe()
            tasks.append(dict(key=key, note=note.statement, passage=data["passage"]))
    proof["tasks"] = digest(canonical(tasks))
    return tasks, proof


def extract(stage, release, *, live=False, workers=8):
    seal, receipt, *_ = paths(stage)
    tasks, proof = frame(stage, release)
    review_census.freeze(seal, canonical(proof) + b"\n", live)
    with session(live) as db, ThreadPoolExecutor(max_workers=workers) as pool:
        cache = transport.ReservedFlash(db)
        results = list(pool.map(lambda task: interactions.examine(cache, task), tasks))
    private = PRIVATE / f"links-{stage}.jsonl"
    work.check_file(private)
    check(live or private.is_file(), "Missing private link results")
    save(private, results)
    stats = dict(
        seal=file_hash(seal),
        output=file_hash(private),
        rows=len(results),
        outcomes=dict(Counter(r["outcome"] for r in results)),
        cost=format_trial.cost(db, results),
    )
    review_census.freeze(receipt, canonical(stats) + b"\n", live)
    return tasks, results, stats


def mask(stage, key):
    return digest(f"FunAtlas/links/{stage}/mask/{key}".encode())[:16]


def split(stage, status):
    def rank(label, key):
        return digest(f"FunAtlas/links/{stage}/{label}/{key}".encode()), key

    check(stage in STAGES and set(status.values()) <= {"pass", "veto"}, "Unexpected outcome")
    approved = [k for k in status if status[k] == "pass"]
    vetoes = sorted((k for k in status if status[k] == "veto"), key=lambda k: rank("veto", k))
    ids = sorted(approved + vetoes[: len(approved) // 4], key=lambda k: rank("deal", k))
    n = (len(ids) + 239) // 240
    return {f"links-{stage}-{i + 1}": ids[i::n] for i in range(n)}


HEAD = ("id", "verdict", "kind", "binding")


def prepare(stage, tasks, results, *, write=False):
    rows = []
    records = {}
    cases = {}
    verdicts = {}
    for task, record in zip(tasks, results, strict=True):
        k = task["key"]
        check(k == record["key"], "Unexpected record order")
        if "checks" not in record:
            check(record["outcome"] != "supported", "Incomplete approval")
            continue
        uid = mask(stage, k)
        pair = interactions.expand(task["note"], record["link"])
        check(
            uid not in records
            and interactions.parse(task["note"], canonical(pair).decode()).get("link")
            == record["link"]
            and set(record["checks"]) == set(interactions.CHECKS)
            and set(record["checks"].values()) <= {"yes", "no", "unclear"}
            and (record["outcome"] == "supported")
            == all(v == "yes" for v in record["checks"].values()),
            "Changed interaction pair or checks",
        )
        binding = digest(
            canonical(
                [
                    k,
                    task["note"],
                    digest(task["passage"].encode()),
                    record["link"],
                    record["request"],
                    record["review"],
                ]
            )
        )
        records[uid] = record
        cases[uid] = dict(id=uid, passage=task["passage"], note=task["note"], **pair)
        verdicts[uid] = "pass" if record["outcome"] == "supported" else "veto"
        rows.append("\t".join((uid, verdicts[uid], pair["type"], binding)))
    packet = {}
    manifests = {}
    for name, ids in split(stage, verdicts).items():
        path = ROOT / "audit" / name / "packet.jsonl"
        work.check_file(path)
        check(write or path.is_file(), "Missing blind packet")
        packet[name] = [cases[uid] for uid in ids]
        save(path, packet[name])
        manifests[name] = dict(count=len(ids), sha256=file_hash(path))
    table = ("\n".join(["\t".join(HEAD), *sorted(rows)]) + "\n").encode("ascii")
    return table, records, packet, manifests


def run(stage, release, *, live=False, workers=8):
    _, receipt, table, draw, *_ = paths(stage)
    tasks, results, stats = extract(stage, release, live=live, workers=workers)
    data, records, packets, exports = prepare(stage, tasks, results, write=live)
    review_census.freeze(table, data, live)
    proof = dict(proposals=digest(data), run=file_hash(receipt), packets=exports)
    review_census.freeze(draw, canonical(proof) + b"\n", live)
    print(
        stage, stats["rows"], stats["outcomes"], stats["cost"]["estimate"]["confirmed_cny"], exports
    )
    return records, packets


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("stage", choices=STAGES)
    cli.add_argument("release")
    cli.add_argument("--workers", type=int, choices=range(1, 41), default=8)
    cli.add_argument("--live", action="store_true")
    run(**vars(cli.parse_args()))
