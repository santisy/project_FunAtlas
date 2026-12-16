"""Price identical holdouts with and without each Decision stage, then reproduce the public totals."""

import argparse
import csv
import io
from collections import Counter
from pathlib import Path

from funatlas.studio.billing import SCALE
from research.label_recovery.panel import check, same_or_new
from scripts.studio.field.decision_ledger import UNITS

from . import cost_ablation, production_control, public_audit
from .claim_report import AUDITS
from .filter_draw import PUBLIC
from .queue import file_hash
from .receipts import Cache, canonical, digest
from .screen_report import read_public

NAME = production_control.NAME
TABLE = PUBLIC / (NAME + ".tsv")
SUMMARY = PUBLIC / (NAME + ".json")
HEAD = (
    "id",
    "mask",
    "group",
    "route",
    "screen",
    "index",
    "writer",
    "first",
    "second",
    "scope",
    "index_pass",
    "candidate",
)
FX = 7


def measure(refs, results):
    """Replay provider ledgers and export only integer units and masked identifiers."""
    seen = set()
    with Cache().db() as db:
        for ref, r in zip(refs, results, strict=True):
            stages = [
                (r, "request", "literal-claim"),
                (r, "final_request", "clause-review"),
                (r.get("reread", {}), "request", "reread"),
                (r.get("scope", {}), "request", "scope-reader"),
            ]
            index = r.get("independent", {})
            for key in [r["screen"], index.get("request"), *(obj.get(k) for obj, k, _ in stages)]:
                if key is not None:
                    check(key not in seen, "Duplicate request within a workflow")
                    seen.add(key)
            prices = [cost_ablation.price(db, obj, k, stage)[0] for obj, k, stage in stages]
            mask = digest(f"FunAtlas/audit/{NAME}/blind/{ref['item']}".encode())[:16]
            yield [
                ref["id"],
                mask,
                ref["pool"],
                ref["route"],
                ref["tokens"],
                index.get("tokens", 0),
                *prices,
                int(r.get("index_pass", False)),
                int("checked" in r),
            ]


def extract():
    refs, results = production_control.run(audit=True)
    buff = io.StringIO()
    writer = csv.writer(buff, delimiter="\t", lineterminator="\n")
    writer.writerow(HEAD)
    writer.writerows(measure(refs, results))
    same_or_new(TABLE, buff.getvalue().encode())


def consistency(row, ref):
    check(
        row["id"] == ref["id"]
        and row["group"] == ref["group"]
        and row["route"] in {"prioritize", "defer", "audit", "retain"}
        and (row["route"] == "prioritize") == (ref["useful"] >= 0.50)
        and row["screen"] == ref["tokens"] > 0
        and row["writer"] > 0
        and row["candidate"] in (0, 1)
        and row["index_pass"] in (0, 1)
        and min(row[k] for k in ("first", "second", "index", "scope")) >= 0
        and bool(row["index"]) == bool(row["second"])
        and (not row["index"] or row["first"])
        and (not row["index_pass"] or row["index"])
        and (not row["scope"] or row["second"])
        and (not row["candidate"] or row["scope"]),
        "Inconsistent stages",
    )


def bound_rows():
    source, audit, claims, votes = public_audit.audit(NAME)
    check(
        source["frame"] == file_hash(PUBLIC / "confirm-seal.json")
        and source["rows"] == 1080
        and source["outcome"] == audit["outcome"]
        and source["workflow"] == file_hash(Path(production_control.__file__))
        and source["protocol"] == file_hash(production_control.PLAN),
        "Changed controls",
    )
    records = public_audit.table(TABLE, file_hash(TABLE), HEAD)
    seen = set()
    for row, ref in zip(records.values(), read_public("confirm"), strict=True):
        mask = row["mask"]
        check(
            mask not in seen and len(mask) == 16 and set(mask) <= set("0123456789abcdef"),
            "Invalid mask",
        )
        seen.add(mask)
        for k in HEAD[4:]:
            row[k] = int(row[k])
        consistency(row, ref)
        if mask in claims:
            claim = claims.pop(mask)
            check(
                row["group"] == claim["origin"]
                and ref["genre"] == claim["genre"]
                and ref["language"] == claim["language"]
                and (claim["group"] == "passed") == bool(row["candidate"]),
                "Changed rating",
            )
            row["core"] = int(all(v[3] for v in votes[mask]))
            row["all"] = int(all(v[4] for v in votes[mask]))
        else:
            check(not row["candidate"], "Ungraded candidate")
        yield row
    check(not claims, "Unmatched votes")


def arm(rows, screen, index):
    counts = Counter()
    google = Counter()
    flash = Counter()
    for r in rows:
        if screen:
            google["screen"] += r["screen"]
            if r["route"] != "prioritize":
                continue
        counts["written"] += 1
        flash["writer"] += r["writer"]
        flash["first"] += r["first"]
        counts["proposed"] += bool(r["first"])
        if index:
            google["index"] += r["index"]
            if not r["index_pass"]:
                continue
        flash["second"] += r["second"]
        flash["scope"] += r["scope"]
        counts["reread"] += bool(r["second"])
        counts["scoped"] += bool(r["scope"])
        if r["candidate"]:
            counts.update(candidates=1, core=r["core"], endorsed=r["all"])
    usd = google.total() / UNITS
    cny = flash.total() / SCALE
    price = {k: round(cny * m + FX * usd, 8) for k, m in (("off_peak", 1), ("peak", 2))}
    return dict(
        counts=dict(counts),
        google_usd=dict(total=usd, **{k: v / UNITS for k, v in google.items()}),
        flash_cny_off_peak=dict(total=cny, **{k: v / SCALE for k, v in flash.items()}),
        combined_cny_scenario=price,
        cny_per_endorsement={
            k: round(v / counts["endorsed"], 8) if counts["endorsed"] else None
            for k, v in price.items()
        },
    )


def summarize(rows):
    return {
        name: arm(rows, screen, index)
        for name, screen, index in (
            ("flash", False, False),
            ("screen", True, False),
            ("index", False, True),
            ("both", True, True),
        )
    }


def report(*, write=False):
    rows = list(bound_rows())
    check(
        len(rows) == 1080 and sum(r["route"] == "prioritize" for r in rows) == 605, "Changed frame"
    )
    result = dict(
        costs=file_hash(TABLE),
        audit=file_hash(AUDITS / (NAME + "-results.json")),
        assumed_cny_per_usd=FX,
        all=summarize(rows),
        by_pool={
            g: summarize([r for r in rows if r["group"] == g]) for g in ("selected", "outside")
        },
    )
    raw = canonical(result) + b"\n"
    if write:
        same_or_new(SUMMARY, raw)
    check(SUMMARY.read_bytes() == raw, "Cost comparison drift")
    return result


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--write", action="store_true")
    opts = cli.parse_args()
    if opts.write:
        extract()
    for name, stat in report(write=opts.write)["all"].items():
        print(name, stat["counts"], stat["combined_cny_scenario"], stat["cny_per_endorsement"])
