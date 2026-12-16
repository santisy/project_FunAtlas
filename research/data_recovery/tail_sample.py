"""Check low-scored passages separately from the quality of proposed English records."""

import argparse
import csv
import io
from collections import Counter
from pathlib import Path

from research.label_recovery.panel import same_or_new
from scripts.studio.field.decision_ledger import Ledger

from . import expansion
from .audit_table import interval
from .queue import file_hash
from .receipts import canonical, digest, private_root
from .restore import ROOT
from .run import save
from .screen_report import load_votes
from .verified_account import read_screened

BASE = ROOT / "audit" / "low-score"
STRATA = ("audit", "retain")
SIZE = 80


def draw(rows):
    records = {}
    for group in STRATA:
        available = [r for r in rows if r["route"] == group]
        if len(available) < SIZE:
            raise ValueError("Missing control stratum")
        for ref in sorted(
            available, key=lambda r: digest(("low-audit/5/" + r["document"]).encode())
        )[:SIZE]:
            ident = digest(("low-mask/5/" + ref["item"]).encode())[:16]
            records[ident] = ref
    if len(records) != len(STRATA) * SIZE:
        raise ValueError("Duplicate control")
    return dict(sorted(records.items()))


def prepare():
    groups, _ = expansion.prepare("coverage")
    selection = draw(groups["control"])
    ledger = Ledger()
    packet = []
    trace = []
    for ident, row in selection.items():
        packet.append(dict(id=ident, passage=read_screened(ledger, row).passage))
        trace.append(dict(id=ident, key=row["item"], route=row["route"], receipt=row["response"]))
    private_root(BASE)
    save(BASE / "packet.jsonl", packet)
    save(BASE / "mapping.jsonl", trace)
    header = dict(
        mapping=file_hash(BASE / "mapping.jsonl"),
        packet=file_hash(BASE / "packet.jsonl"),
        batch=file_hash(expansion.PUBLIC / "coverage.json"),
        code=file_hash(Path(__file__)),
        per_stratum=SIZE,
        strata=STRATA,
    )
    same_or_new(expansion.PUBLIC / "low-score.json", canonical(header) + b"\n")
    print(len(packet), header["packet"])
    return selection


def summarize(rows):
    stats = {}
    for group in STRATA:
        pairs = [(a, b) for _, state, a, b in rows if state == group]
        n = len(pairs)
        if n != SIZE:
            raise ValueError("Incomplete reading")
        stats[group] = dict(
            n=n,
            agreement=sum(a == b for a, b in pairs),
            readers=[dict(Counter(x)) for x in zip(*pairs, strict=True)],
        )
        for name, is_match in (
            ("both_useful", lambda pair: pair == ("useful", "useful")),
            ("either_useful", lambda pair: "useful" in pair),
            ("both_noise", lambda pair: pair == ("noise", "noise")),
        ):
            count = sum(bool(is_match(pair)) for pair in pairs)
            stats[group][name] = dict(count=count, interval95=interval(count, n))
    return stats


def report(selection):
    paths = [BASE / (k + ".tsv") for k in ("a", "b")]
    a, b = (load_votes(p, list(selection)) for p in paths)
    rows = [(key, r["route"], a[key], b[key]) for key, r in selection.items()]
    result = summarize(rows)
    buf = io.StringIO()
    writer = csv.writer(buf, delimiter="\t", lineterminator="\n")
    writer.writerow(["id", "route", "a", "b"])
    writer.writerows(rows)
    body = buf.getvalue().encode()
    result["votes"] = digest(body)
    result["private_files"] = [file_hash(p) for p in paths]
    result["sample"] = file_hash(expansion.PUBLIC / "low-score.json")
    same_or_new(expansion.PUBLIC / "low-score.tsv", body)
    same_or_new(expansion.PUBLIC / "low-score-results.json", canonical(result) + b"\n")
    print(result)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--audit", action="store_true")
    options = cli.parse_args()
    chosen = prepare()
    if options.audit:
        report(chosen)
