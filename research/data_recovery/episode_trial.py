"""Run or replay disjoint, targeted readings of player-reported gameplay actions."""

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from research.label_recovery.panel import check

from . import episode_draw, episode_reader, format_trial, review_census, transport, work
from .claim_report import AUDITS
from .decision_pass import PRIVATE
from .queue import file_hash
from .receipts import canonical, digest, session
from .restore import ROOT
from .run import save


def paths(part):
    check(part in episode_draw.SIZES, "Unsupported action cohort")
    return tuple(
        AUDITS / f"episode-{part}-{ext}"
        for ext in (
            "inputs.json",
            "summary.json",
            "proposals.tsv",
            "packets.json",
            "votes.tsv",
            "audit.json",
        )
    )


def method(part):
    rule = dict(
        part=part,
        selection=file_hash(episode_draw.DRAW),
        reader=file_hash(Path(episode_reader.__file__)),
        workflow=file_hash(Path(__file__)),
        plan=file_hash(episode_draw.PLAN),
        writer=digest(episode_reader.WRITER.encode()),
        review=digest(episode_reader.READER.encode()),
    )
    if part == "confirmation":
        from .episode_audit import public

        dev = public("development")
        check(dev["passed"], "Development gate did not pass")
        rule["development"] = digest(canonical(dev))
    return rule


def extract(part, *, live=False, workers=8):
    seal, summary, *_ = paths(part)
    tasks = episode_draw.inputs(part)
    review_census.freeze(seal, canonical(method(part)) + b"\n", live)
    with session(live) as db, ThreadPoolExecutor(max_workers=workers) as pool:
        cache = transport.ReservedFlash(db)
        proposals = list(pool.map(lambda t: episode_reader.examine(cache, t[0]), tasks))
    path = PRIVATE / f"episode-{part}.jsonl"
    work.check_file(path)
    check(live or path.is_file(), "Missing episode records")
    save(path, proposals)
    stats = dict(
        seal=file_hash(seal),
        output=file_hash(path),
        count=len(proposals),
        outcomes=dict(Counter(p["outcome"] for p in proposals)),
        cost=format_trial.cost(db, proposals),
    )
    review_census.freeze(summary, canonical(stats) + b"\n", live)
    return tasks, proposals, stats


def split(part, status):
    def rank(label, uid):
        return digest(f"FunAtlas/episode/{part}/{label}/{uid}".encode()), uid

    check(
        part in episode_draw.SIZES and set(status.values()) <= {"approved", "rejected"},
        "Unknown action verdict",
    )
    approvals = [k for k, v in status.items() if v == "approved"]
    rejected = sorted(
        (k for k, v in status.items() if v == "rejected"), key=lambda k: rank("control", k)
    )
    ids = sorted(approvals + rejected[: len(approvals) // 4], key=lambda k: rank("order", k))
    count = (len(ids) + 239) // 240
    return {f"episode-{part}-{i + 1}": ids[i::count] for i in range(count)}


HEAD = ("id", "verdict", "baseline", "language", "proof")


def prepare(part, tasks, records, *, write=False):
    rows = []
    cases = {}
    verdicts = {}
    for (item, ref), r in zip(tasks, records, strict=True):
        check(item.key == ref["item"] == r["key"], "Mismatched action")
        if "checks" not in r:
            check(r["outcome"] != "supported", "Incomplete approval")
            continue
        uid = episode_draw.rank("case-" + part, item.key)[:16]
        check(
            uid not in cases
            and set(r["checks"]) == set(episode_reader.CHECKS)
            and set(r["checks"].values()) <= {"yes", "no", "unclear"}
            and (r["outcome"] == "supported") == all(v == "yes" for v in r["checks"].values()),
            "Corrupt episode verdict",
        )
        obj = episode_reader.evidence(item.passage, r)
        obj.pop("passage")
        obj.pop("statement")
        replay = episode_reader.parse(item.passage, canonical(obj).decode())
        check(
            replay.get("proposal") == r["proposal"] and replay.get("anchors") == r["anchors"],
            "Invalid trigger or action",
        )
        verdicts[uid] = "approved" if r["outcome"] == "supported" else "rejected"
        cases[uid] = dict(id=uid, passage=item.passage, **r["proposal"])
        rows.append(
            "\t".join(
                (uid, verdicts[uid], ref["baseline"], ref["language"], digest(canonical([ref, r])))
            )
        )
    packets = {}
    exports = {}
    for name, ids in split(part, verdicts).items():
        path = ROOT / "audit" / name / "packet.jsonl"
        work.check_file(path)
        check(write or path.is_file(), "Missing packet")
        packets[name] = [cases[k] for k in ids]
        save(path, packets[name])
        exports[name] = dict(count=len(ids), sha256=file_hash(path))
    raw = ("\n".join(["\t".join(HEAD), *sorted(rows)]) + "\n").encode("ascii")
    return raw, packets, exports


def run(part, *, live=False, workers=8):
    _, summary, table, draw, *_ = paths(part)
    tasks, proposals, stats = extract(part, live=live, workers=workers)
    body, packets, exports = prepare(part, tasks, proposals, write=live)
    proof = dict(run=file_hash(summary), proposals=digest(body), packets=exports)
    review_census.freeze(table, body, live)
    review_census.freeze(draw, canonical(proof) + b"\n", live)
    print(part, stats["outcomes"], stats["cost"]["estimate"]["confirmed_cny"], exports)
    return packets


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("part", choices=episode_draw.SIZES)
    cli.add_argument("--workers", type=int, choices=range(1, 41), default=8)
    cli.add_argument("--live", action="store_true")
    run(**vars(cli.parse_args()))
