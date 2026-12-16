"""Blind the union of player-action proposals and test writer and verifier effects separately."""

import argparse
import re
from collections import Counter, defaultdict
from pathlib import Path

from research.label_recovery.panel import check

from . import (
    audit_table,
    episode_audit,
    episode_draw,
    episode_reader,
    index_report,
    public_audit,
    review_census,
    single_audit,
    work,
)
from . import episode_revision as rev
from .queue import file_hash
from .receipts import canonical, digest
from .restore import ROOT
from .run import save

HEADER = ("id", "document", "baseline", "content", rev.ORIGINAL, rev.CHECK, rev.BOTH)


def rank(label, key):
    return digest(f"FunAtlas/episode-revision/{label}/{key}".encode())


def pool(part, tasks, groups):
    index = {}
    examples = {}
    for arm, rows in groups.items():
        for (item, ref), record in zip(tasks, rows, strict=True):
            check(ref["item"] == record["key"] == item.key, "Role assignment drift")
            if "proposal" not in record:
                check(record["outcome"] != "supported", "Absent approval")
                continue
            content = digest(canonical(record["proposal"]))
            document = rank("document", ref["document"])[:16]
            uid = rank("content", document + content)[:16]
            entry = index.setdefault(
                uid, dict(id=uid, document=document, baseline=ref["baseline"], content=content)
            )
            check(
                arm not in entry
                and entry["content"] == content
                and entry["document"] == document
                and entry["baseline"] == ref["baseline"]
                and (record["outcome"] == "supported")
                == (record.get("checks") == dict.fromkeys(episode_reader.CHECKS, "yes")),
                "Mismatched verdict or duplicate episode",
            )
            entry[arm] = record["outcome"]
            examples[uid] = dict(id=uid, passage=item.passage, **record["proposal"])
    raw = (
        "\n".join(
            [
                "\t".join(HEADER),
                *["\t".join(index[uid].get(k, "-") for k in HEADER) for uid in sorted(index)],
            ]
        )
        + "\n"
    ).encode()
    return index, examples, raw


def panels(part, rows, arms):
    groups = defaultdict(list)
    eligible = list(rows)
    if part == "confirmation":
        (arm,) = arms
        passed = [k for k, r in rows.items() if r[arm] == "supported"]
        held = sorted(
            (k for k, r in rows.items() if r[arm].startswith("check-")),
            key=lambda k: rank("veto", k),
        )
        eligible = passed + held[: len(passed) // 4]
    ordered = sorted(eligible, key=lambda k: rank("order", k))
    for uid in ordered:
        groups[rows[uid]["document"]].append(uid)
    n = max((len(ordered) + 239) // 240, max(map(len, groups.values()), default=0))
    output = {f"roles-{part}-{i + 1}": [] for i in range(n)}
    buckets = list(output.values())
    for ids in groups.values():
        for uid in ids:
            # Consecutive slots guarantee separate packets for alternatives from one document.
            pos = sum(map(len, buckets)) % n
            buckets[pos].append(uid)
    for bucket in buckets:
        bucket.sort(key=lambda uid: rank("slot", uid))
        check(
            len(bucket) <= 240 and len({rows[k]["document"] for k in bucket}) == len(bucket),
            "Repeated source in packet",
        )
    return output


def make(part, *, write=False):
    _, stats, proposals, manifest, *_ = rev.paths(part)
    tasks, groups = rev.run(part)
    entries, examples, raw = pool(part, tasks, groups)
    review_census.freeze(proposals, raw, write)
    slots = panels(part, entries, tuple(groups))
    packets = {}
    exports = {}
    for name, ids in slots.items():
        path = ROOT / "audit" / name / "packet.jsonl"
        work.check_file(path)
        check(write or path.is_file(), "Missing episode audit packet")
        packets[name] = [examples[k] for k in ids]
        save(path, packets[name])
        exports[name] = dict(count=len(ids), sha256=file_hash(path))
    proof = dict(
        code=file_hash(Path(__file__)), summary=file_hash(stats), table=digest(raw), packets=exports
    )
    review_census.freeze(manifest, canonical(proof) + b"\n", write)
    print(part, exports)
    return packets


def summarize(part, rows, votes, arms):
    scores = {}
    for arm in arms:
        approved = [k for k, row in rows.items() if row.get(arm) == "supported"]
        controls = [k for k in votes if rows[k].get(arm, "-") not in ("-", "supported")]
        check(all(k in votes for k in approved), "Unrated approval")
        new = sum(all(a[4] for a in votes[k]) and rows[k]["baseline"] != "played" for k in approved)
        full = sum(all(a[4] for a in votes[k]) for k in approved)
        core = sum(all(a[3] for a in votes[k]) for k in approved)
        n = len(approved)
        passed = (
            episode_audit.decision(part, n, full, core, new)
            and 100 * core >= 90 * n
            and 100 * full >= 85 * n
        )
        details = {}
        for verdict, ids in (("approved", approved), ("controls", controls)):
            if ids:
                details[verdict] = audit_table.by_group(ids, votes)
        scores[arm] = dict(groups=details, approved=n, full=full, core=core, new=new, passed=passed)
    qualify = [name for name in (rev.CHECK, rev.BOTH) if name in scores and scores[name]["passed"]]
    winner = max(qualify, key=lambda a: scores[a]["full"], default=None)
    return scores, winner


def result(part, raw, readers):
    seal, summary, proposals, manifest, *_ = rev.paths(part)
    record = index_report.read_json(manifest)
    stats = index_report.read_json(summary)
    data = public_audit.table(proposals, record["table"], HEADER)
    arms = rev.arms(part)
    check(
        record["code"] == file_hash(Path(__file__))
        and record["summary"] == file_hash(summary)
        and stats["inputs"] == file_hash(seal)
        and index_report.read_json(seal) == rev.proof(part)
        and stats["count"] == episode_draw.SIZES[part]
        and set(stats["outcomes"]) == set(arms)
        and all(
            re.fullmatch("[a-f0-9]{16}", v) for k, row in data.items() for v in (k, row["document"])
        )
        and all(
            re.fullmatch("[a-f0-9]{64}", row["content"])
            and row["baseline"] in ("rule", "opinion", "played", "none", "wish")
            for row in data.values()
        ),
        "Role proof mismatch",
    )
    for arm in arms:
        outcomes = stats["outcomes"][arm]
        rows = [r for r in data.values() if r[arm] != "-"]
        counts = Counter(r[arm] for r in rows)
        check(
            len({r["document"] for r in rows}) == len(rows)
            and sum(outcomes.values()) == stats["count"]
            and counts["supported"] == outcomes.get("supported", 0)
            and not (counts - Counter(outcomes)),
            "Inconsistent role outcomes",
        )
    slots = panels(part, data, arms)
    check(
        slots.keys() == record["packets"].keys()
        and all(
            record["packets"][n]["count"] == len(ids)
            and re.fullmatch("[a-f0-9]{64}", record["packets"][n]["sha256"])
            for n, ids in slots.items()
        )
        and set(readers) == {n + "-" + role for n in slots for role in "ab"}
        and all(re.fullmatch("[a-f0-9]{64}", h) for h in readers.values()),
        "Invalid role reader manifest",
    )
    table = public_audit.parse_table(raw, single_audit.VOTE)
    votes = {k: public_audit.score_pair(v) for k, v in table.items()}
    check(
        votes.keys() == {k for ids in slots.values() for k in ids}
        and raw == review_census.table(votes),
        "Vote mismatch",
    )
    scores, winner = summarize(part, data, votes, arms)
    return dict(
        part=part,
        selected=winner,
        scores=scores,
        readers=readers,
        votes=digest(raw),
        draw=file_hash(manifest),
    )


def public(part):
    *_, votes, summary = rev.paths(part)
    data = index_report.read_json(summary)
    check(
        not votes.is_symlink() and data == result(part, votes.read_bytes(), data["readers"]),
        "Modified role audit",
    )
    return data


def run(part, *, write=False, draw=False):
    packets = make(part, write=write and draw)
    if draw:
        return
    *_, votes, summary = rev.paths(part)
    raw, _, readers = review_census.grade(packets)
    scores = result(part, raw, readers)
    review_census.freeze(votes, raw, write)
    review_census.freeze(summary, canonical(scores) + b"\n", write)
    check(scores == public(part), "Mismatched action trial")
    print(
        part,
        scores["selected"],
        [(k, s["approved"], s["core"], s["full"]) for k, s in scores["scores"].items()],
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("part", choices=episode_draw.SIZES)
    cli.add_argument("--draw", action="store_true")
    cli.add_argument("--write", action="store_true")
    run(**vars(cli.parse_args()))
