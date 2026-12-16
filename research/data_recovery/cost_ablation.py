"""Publish source-free costs for each measured provider stage and simulate matched workflow choices."""

import argparse
import csv
import io
import json
from collections import Counter

from funatlas.studio.billing import SCALE
from funatlas.studio.usage import peak
from research.label_recovery.panel import same_or_new
from scripts.studio.field.decision_ledger import UNITS

from .claim_audit import sample
from .decision_pass import load
from .filter_draw import PUBLIC
from .flash_control import CONTROL
from .matched import TRACE
from .queue import file_hash
from .receipts import Cache, canonical, digest, priced, unpack
from .restore import FOLDER
from .run import read_lines
from .screen_report import read_public

TABLE = PUBLIC / "matched-cost.tsv"
REPORT = PUBLIC / "matched-cost.json"
FX = 7  # Illustrative CNY per USD to make the break-even point explicit.
ROUTES = ("all", "keep", "priority", "high")
FIELDS = (
    "id",
    "route",
    "screen",
    "index",
    "writer",
    "final",
    "writer_peak",
    "final_peak",
    "flash_pass",
    "index_pass",
)


def price(db, row, key, stage):
    if key not in row:
        return 0, 0
    receipt = db.execute("SELECT * FROM calls WHERE key=?", (row[key],)).fetchone()
    if receipt is None or receipt["stage"] != stage:
        raise ValueError("Wrong Flash stage")
    reply = unpack(receipt)
    return priced(reply), int(peak(reply.requested_at, set()))


def measure():
    seen = set()
    with Cache().db() as db:
        for ref, raw, g, f in zip(
            read_public("confirm"),
            load("confirm"),
            read_lines(TRACE),
            read_lines(CONTROL),
            strict=True,
        ):
            if (
                raw["id"] != ref["id"]
                or f["key"] != g["key"]
                or g["key"] != raw["key"]
                or f["request"] != g["request"]
                or f.get("proposal") != g.get("proposal")
                or ("independent" in g) != ("final_request" in f)
                or (
                    "final_request" in g
                    and (
                        g.get("checked") != f.get("checked")
                        or g["final_request"] != f["final_request"]
                    )
                )
            ):
                raise ValueError("Control input mismatch")
            for request in [
                f["request"],
                f.get("final_request"),
                g["screen"],
                g.get("independent", {}).get("request"),
            ]:
                if request:
                    if request in seen:
                        raise ValueError("Repeated request within a workflow")
                    seen.add(request)
            writer, w_peak = price(db, f, "request", "clause")
            final, f_peak = price(db, f, "final_request", "clause-review")
            yield dict(
                id=ref["id"],
                route=g["route"],
                screen=ref["tokens"],
                index=g.get("independent", {}).get("tokens", 0),
                writer=writer,
                final=final,
                writer_peak=w_peak,
                final_peak=f_peak,
                flash_pass=int("checked" in f),
                index_pass=int("final_request" in g),
            )


def write_table():
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=FIELDS, delimiter="\t", lineterminator="\n")
    writer.writeheader()
    writer.writerows(measure())
    raw = buf.getvalue().encode()
    same_or_new(TABLE, raw)
    hashes = {
        f.name: file_hash(f)
        for f in (TRACE, CONTROL, FOLDER / "cost-plan.md", TABLE, PUBLIC / "confirm.tsv")
    }
    same_or_new(PUBLIC / "matched-seal.json", canonical(hashes) + b"\n")


def inputs():
    hashes = json.loads((PUBLIC / "matched-seal.json").read_bytes())
    for f in (TABLE, PUBLIC / "confirm.tsv", FOLDER / "cost-plan.md"):
        if hashes[f.name] != file_hash(f):
            raise ValueError("Changed cost data")
    with TABLE.open() as f:
        reader = csv.DictReader(f, delimiter="\t")
        if reader.fieldnames != list(FIELDS):
            raise ValueError("Wrong columns")
        for ref, row in zip(read_public("confirm"), reader, strict=True):
            for k in FIELDS[2:]:
                row[k] = int(row[k])
            low = ref["noise"] >= 0.55 and ref["useful"] <= 0.06
            if (
                row["id"] != ref["id"]
                or row["screen"] != ref["tokens"]
                or row["writer"] <= 0
                or (row["final"] > 0) != (row["index"] > 0)
                or min(row["index"], row["final"]) < 0
                or not all(row[k] in (0, 1) for k in FIELDS[6:])
                or row["route"] not in {"prioritize", "retain", "defer", "audit"}
                or (row["route"] in {"defer", "audit"}) != low
                or (row["route"] == "prioritize") != (ref["useful"] >= 0.5)
                or (
                    not row["final"]
                    and (row["flash_pass"] or row["index_pass"] or row["final_peak"])
                )
            ):
                raise ValueError("Incorrect matched costs")
            yield dict(**row, useful=ref["useful"], reference=ref["reference"], group=ref["group"])


def selected(row, route):
    return {
        "all": True,
        "keep": row["route"] != "defer",
        "priority": row["route"] == "prioritize",
        "high": row["useful"] >= 0.7,
    }[route]


def costs(rows, route, index, endorsements=None):
    g = Counter()
    d = Counter(off_peak=0, actual=0)
    n = Counter()
    for r in rows:
        if route != "all":
            g["screen"] += r["screen"]
        if not selected(r, route):
            continue
        n["written"] += 1
        d["off_peak"] += r["writer"]
        d["actual"] += r["writer"] * (1 + r["writer_peak"])
        if index:
            g["index"] += r["index"]
            if not r["index_pass"]:
                continue
        if r["final"]:
            n["verified"] += 1
            d["off_peak"] += r["final"]
            d["actual"] += r["final"] * (1 + r["final_peak"])
            if r["flash_pass"]:
                n["candidates"] += 1
                n["useful_sources"] += int(r["reference"] == "useful")
                if endorsements is not None:
                    n["endorsed"] += int(endorsements[r["id"]])
    d["peak"] = d["off_peak"] * 2
    price = {key: round(units / SCALE + FX * g.total() / UNITS, 8) for key, units in d.items()}
    return {
        "counts": dict(n),
        "google_usd": {
            "screen": g["screen"] / UNITS,
            "index": g["index"] / UNITS,
            "total": g.total() / UNITS,
        },
        "flash_cny": {k: v / SCALE for k, v in d.items()},
        "combined_cny_scenario": price,
        "cny_per_candidate_off_peak": round(price["off_peak"] / n["candidates"], 8)
        if n["candidates"]
        else None,
        "cny_per_endorsed_off_peak": round(price["off_peak"] / n["endorsed"], 8)
        if n["endorsed"]
        else None,
    }


def summary(rows, endorsements=None):
    result = {
        route + ("-index" if field else ""): costs(rows, route, field, endorsements)
        for route in ROUTES
        for field in (False, True)
    }
    baseline = result["all"]["combined_cny_scenario"]
    for r in result.values():
        r["reduction_percent"] = {
            k: round(100 * (1 - r["combined_cny_scenario"][k] / v), 3) for k, v in baseline.items()
        }
    return result


def packets():
    sections = []
    for source, row, stats in zip(load("confirm"), read_lines(CONTROL), inputs(), strict=True):
        if (
            source["id"] != stats["id"]
            or row["key"] != source["key"]
            or stats["flash_pass"] != ("checked" in row)
        ):
            raise ValueError("Unmatched candidate")
        if stats["flash_pass"]:
            sections.append(
                {"key": source["key"], "card": row["checked"], "passage": source["passage"]}
            )
    sections.sort(key=lambda r: digest(("tariff-mask/5/" + r["key"]).encode()))
    n = (len(sections) + 149) // 150
    for i in range(n):
        rows = sections[i::n]
        sample(f"cost-{i + 1}", {"all": (rows, len(rows))}, [TRACE, CONTROL])


def report():
    rows = list(inputs())
    result = {
        "scenario_cny_per_usd": FX,
        "flash_units_per_cny": SCALE,
        "google_units_per_usd": UNITS,
        "receipts": file_hash(PUBLIC / "matched-seal.json"),
        "all": summary(rows),
        "selected": summary([r for r in rows if r["group"] == "selected"]),
        "outside": summary([r for r in rows if r["group"] == "outside"]),
    }
    same_or_new(REPORT, canonical(result) + b"\n")
    for name, arm in result["all"].items():
        print(name, arm["counts"], arm["combined_cny_scenario"], arm["reduction_percent"])


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--private", action="store_true")
    a = cli.parse_args()
    if a.private:
        write_table()
        packets()
    report()
