"""Measure source-level action signals in screened passages without changing any route."""

import argparse
import re
from collections import Counter, defaultdict
from pathlib import Path

from research.label_recovery.panel import check
from scripts.studio.field.decision_ledger import Ledger

from . import expansion, review_census, work
from .claim_report import AUDITS
from .inventory import resolve
from .queue import file_hash
from .receipts import canonical, digest
from .restore import ROOT
from .run import save
from .verified_account import FIRST_PERSON, read_screened

PLAN = Path(__file__).with_name("player-action-plan.md")
SEAL = AUDITS / "player-action-draw.json"
POOLS = ("priority", "retained")
STRATA = ("linked-cue", "person", "other")
PER_CELL = 72
MARKER = re.compile(
    r"\b(?:after|before|when|while|once|then|because|so|since|but|instead|until|"
    r"whenever|unless|despite|due to|rather than|if|as soon as|every time)\b"
    r"|之后|以前|之前|当|的时候|时|以后|一旦|只要|然后|后来|于是|因为|所以|结果|导致|但是|不过|然而|反而|改成|直到|如果|每次|为了",
    re.I,
)


def stratum(text):
    if not FIRST_PERSON.search(text):
        return "other"
    return "linked-cue" if MARKER.search(text) else "person"


def rank(label, key):
    return digest(f"FunAtlas/voice/v1/{label}/{key}".encode())


def partition(wave):
    """Recreate both original queues before assigning any unused capacity."""
    groups, info = expansion.prepare(wave)
    occupied = {row["document"] for group in groups.values() for row in group}
    exclusions = expansion.exclusions()
    retained = [
        r
        for r in expansion.verified_range(wave)
        if r["pool"] != "recover"
        and r["cohort"] == "candidate"
        and r["route"] == "retain"
        and r["document"] not in occupied
        and r["document"] not in exclusions
    ]
    check(len(occupied) == sum(map(len, groups.values())), "Overlapping assignments")
    frames = dict(priority=groups["priority"], retained=retained)
    if wave == "coverage":
        check([len(group) for group in frames.values()] == [43260, 19159], "Unexpected populations")
    check(
        len({r["document"] for group in frames.values() for r in group})
        == sum(map(len, frames.values()))
        and info["groups"]["priority"] == expansion.stats(frames["priority"]),
        "Changed priority or repeated document",
    )
    return frames


def choose(groups, read=resolve, *, size=PER_CELL):
    chosen = {}
    totals = {}
    for name in POOLS:
        cells = defaultdict(list)
        for ref in groups[name]:
            cells[stratum(read(ref)["passage"])].append(ref)
        totals[name] = {tag: len(cells[tag]) for tag in STRATA}
        for tag in STRATA:
            rows = sorted(cells[tag], key=lambda r: rank("draw", r["document"]))
            check(len(rows) >= size > 0, "Insufficient source stratum")
            for ref in rows[:size]:
                uid = rank("mask", ref["document"])[:16]
                check(uid not in chosen, "Repeated document in reader packets")
                chosen[uid] = (name, tag, ref)
    ids = sorted(chosen, key=lambda uid: rank("shuffle", uid))
    return {k: chosen[k] for k in ids}, totals


def draw(*, write=False):
    groups = partition("coverage")
    rows, populations = choose(groups)
    selections = {}
    ledger = Ledger()
    for uid, (name, tag, ref) in rows.items():
        item = read_screened(ledger, ref)
        check(
            stratum(item.passage) == tag
            and ref["route"] == {"priority": "prioritize", "retained": "retain"}[name],
            "Source changed during selection",
        )
        selections[uid] = dict(id=uid, passage=item.passage)
    packets = {}
    manifests = {}
    items = list(selections.values())
    for i in range(2):
        name = f"player-action-{i + 1}"
        packet = items[i::2]
        path = ROOT / "audit" / name / "packet.jsonl"
        work.check_file(path)
        check(write or path.is_file(), "Missing packet")
        save(path, packet)
        packets[name] = packet
        manifests[name] = dict(count=len(packet), sha256=file_hash(path))
    proof = dict(
        plan=file_hash(PLAN),
        code=file_hash(Path(__file__)),
        frame=file_hash(expansion.PUBLIC / "coverage.json"),
        documents={
            k: digest(canonical(sorted(r["document"] for r in g))) for k, g in groups.items()
        },
        selection=digest(
            canonical([[k, p, s, expansion.identity(r)] for k, (p, s, r) in rows.items()])
        ),
        sizes=populations,
        selected={k: dict(Counter(s for p, s, _ in rows.values() if p == k)) for k in POOLS},
        packets=manifests,
    )
    review_census.freeze(SEAL, canonical(proof) + b"\n", write)
    return rows, packets, proof


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--write", action="store_true")
    print(draw(**vars(cli.parse_args()))[2])
