"""Require paired readings of every additional change after the failed sample threshold."""

import argparse
from pathlib import Path

from research.label_recovery.panel import check, same_or_new
from scripts.studio.field.decision_ledger import decode

from . import audit_table, news_assessment, news_changes, news_draw, public_audit
from .claim_report import AUDITS
from .queue import file_hash
from .receipts import canonical, digest
from .restore import ROOT
from .run import save

PLAN = Path(__file__).with_name("news-census-plan.md")
SAMPLE = AUDITS / "news-census-draw.json"
RATINGS = AUDITS / "news-census-ratings.tsv"
SUMMARY = AUDITS / "news-census-results.json"
PART = "confirmation"
FIELDS = ("id", *public_audit.HEAD[-6:])


def groups(rows):
    def rank(scope, items):
        return sorted(
            items,
            key=lambda uid: (digest(f"FunAtlas/dates/individual/{scope}/{uid}".encode()), uid),
        )

    unseen = {uid: r for uid, r in rows.items() if r["proposal"] == "1" and r["a_support"] == "-"}
    passed = [k for k, r in unseen.items() if r["outcome"] == "supported"]
    held = [k for k, r in unseen.items() if r["outcome"] != "supported"]
    sample = rank("all", passed + rank("controls", held)[: len(passed) // 5])
    size = (len(sample) + 239) // 240
    return {f"news-census-{i + 1}": sample[i::size] for i in range(size)}


def prepare(fragments, results, primary, *, write=False):
    summary, rows, _ = primary
    cases = {}
    selected = groups(rows)
    for x, r in zip(fragments, results, strict=True):
        uid = news_draw.identifier(PART, x.key)
        check(r["key"] == x.key and rows[uid]["outcome"] == r["outcome"], "Claim drift")
        if "proposal" in r:
            cases[uid] = dict(id=uid, **news_changes.message(x), proposal=r["proposal"])
    packets = {n: [cases[uid] for uid in ids] for n, ids in selected.items()}
    info = {}
    for name, packet in packets.items():
        path = ROOT / "audit" / name / "packet.jsonl"
        check(write or path.is_file(), "Missing reading packet")
        save(path, packet)
        info[name] = dict(packet=file_hash(path), count=len(packet))
    raw = (
        canonical(
            dict(
                plan=file_hash(PLAN),
                method=file_hash(Path(__file__)),
                original=summary["table"],
                packets=info,
            )
        )
        + b"\n"
    )
    if write:
        same_or_new(SAMPLE, raw)
    check(raw == SAMPLE.read_bytes(), "Census packets changed")
    print(info)
    return packets


def table(votes):
    body = ["\t".join(FIELDS)]
    for uid, readings in sorted(votes.items()):
        body.append("\t".join([uid, *[str(v) for person in readings for v in person[:3]]]))
    return ("\n".join(body) + "\n").encode("ascii")


def extend(rows, graded, initial):
    panels = groups(rows)
    check(
        graded.keys() == {uid for members in panels.values() for uid in members},
        "Wrong reading population",
    )
    accepted = dict(initial)
    votes = {}
    keys = {"candidate": [], "control": []}
    for k in graded:
        check(k not in initial and rows[k]["a_support"] == "-", "Attempted replacement")
        votes[k] = public_audit.score_pair(graded[k])
        passed = rows[k]["outcome"] == "supported"
        keys["candidate" if passed else "control"].append(k)
        if passed and all(r[4] for r in votes[k]):
            accepted[k] = "paired"
    check(set(accepted.values()) <= {"paired"}, "Individual reading required")
    return accepted, {k: audit_table.by_group(ids, votes) for k, ids in keys.items() if ids}


def evaluate(original, raw, hashes):
    summary, rows, previous = original
    check(not news_assessment.audit("pilot")[0]["qualified"], "Unexpected pilot")
    header = decode(SAMPLE.read_bytes())
    panels = groups(rows)
    check(
        header["plan"] == file_hash(PLAN)
        and header["method"] == file_hash(Path(__file__))
        and header["original"] == summary["table"]
        and {k: v["count"] for k, v in header["packets"].items()}
        == {n: len(v) for n, v in panels.items()}
        and set(hashes) == {f"{k}-{reader}" for k in panels for reader in ("a", "b")},
        "Wrong supplement or readers",
    )
    accepted, stats = extend(rows, public_audit.parse_table(raw, FIELDS), previous)
    proof = (
        canonical(
            dict(
                ratings=digest(raw),
                draw=file_hash(SAMPLE),
                readers=hashes,
                original=file_hash(news_assessment.paths(PART)[2]),
                by_group=stats,
                before=len(previous),
                after=len(accepted),
            )
        )
        + b"\n"
    )
    return (summary, rows, accepted), proof


def audit(part):
    original = news_assessment.audit(part)
    if part != "confirmation":
        return original
    raw = SUMMARY.read_bytes()
    result, proof = evaluate(original, RATINGS.read_bytes(), decode(raw)["readers"])
    check(raw == proof, "Extra reading summary changed")
    return result


def collect(part, *, write=False, packets_only=False):
    rows, fragments, results, report = news_assessment.review(part, write=write)
    if part == "confirmation":
        packets = prepare(fragments, results, report, write=write)
        if packets_only:
            return
        grades, hashes = news_draw.readings(packets)
        raw = table(grades)
        report, proof = evaluate(report, raw, hashes)
        if write:
            same_or_new(RATINGS, raw)
            same_or_new(SUMMARY, proof)
        check(report == audit(part), "Additional historical readings disagree")
    return rows, fragments, results, report


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--write", action="store_true")
    cli.add_argument("--packets", action="store_true")
    args = cli.parse_args()
    collect(PART, write=args.write, packets_only=args.packets)
