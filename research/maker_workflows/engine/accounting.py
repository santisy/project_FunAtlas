"""Reconcile the study against the local meter without exporting account records."""

import argparse
import sqlite3
from collections import Counter, defaultdict
from contextlib import closing
from hashlib import sha256
from typing import NamedTuple

from funatlas.flash import MODEL, Completion
from funatlas.studio.billing import FINGERPRINT, SCALE, charged
from funatlas.studio.design_model import METER

from .bench import ROOT, read
from .meter import CAP, PREFIX
from .panels import fingerprint


class Line(NamedTuple):
    stage: str
    digest: str
    amount: int
    model: str
    fingerprint: str
    prompt: int
    cached: int
    generated: int
    ms: float
    finish: str


def reconcile(lines, path=METER):
    with closing(sqlite3.connect(path.absolute().as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("PRAGMA query_only=ON")
        journal = Counter(
            db.execute(
                "SELECT stage,digest,amount,model,fingerprint,prompt,cached,generated,ms,finish "
                "FROM requests WHERE stage GLOB ?",
                (PREFIX + "*",),
            )
        )
    if Counter(lines) != journal:
        raise ValueError("Study tapes and meter disagree, including unsettled reservations")
    return len(lines)


def totals(rows):
    return {
        "calls": len(rows),
        "finish": dict(sorted(Counter(r.finish for r in rows).items())),
        "prompt_tokens": sum(r.prompt for r in rows),
        "cached_tokens": sum(r.cached for r in rows),
        "output_tokens": sum(r.generated for r in rows),
        "peak_units": sum(r.amount for r in rows),
    }


def audit(folder=ROOT / "calls", *, ledger=False):
    lines = []
    studies = defaultdict(list)
    failures = []
    manifest = {}
    for file in sorted(folder.rglob("*.json")):
        if file.is_symlink():
            raise ValueError("Expected a regular tape")
        raw = read(file)
        c = Completion.model_validate(raw["reply"])
        u = c.usage
        if c.model != MODEL or c.fingerprint != FINGERPRINT:
            raise ValueError("Mixed deployment")
        line = Line(
            PREFIX + raw["label"],
            c.input_sha256,
            charged(c),
            c.model,
            c.fingerprint,
            u.prompt_tokens,
            u.prompt_cache_hit_tokens,
            u.completion_tokens,
            c.ms,
            c.finish,
        )
        relative = file.relative_to(folder)
        manifest[str(relative)] = sha256(file.read_bytes()).hexdigest()
        studies[relative.parts[0]].append(line)
        lines.append(line)
        if c.finish != "stop":
            failures.append({"file": str(relative), "finish": c.finish, "stage": line.stage})
    summary = totals(lines)
    if not lines or summary["peak_units"] > CAP:
        raise ValueError("Empty or over-budget study")
    if ledger:
        print(f"Local meter matched {reconcile(lines)} receipts, including all exceptions.")
    return dict(
        model=MODEL,
        fingerprint=FINGERPRINT,
        units_per_cny=SCALE,
        cap_units=CAP,
        receipts_sha256=fingerprint(manifest),
        charges_sha256=fingerprint(sorted(lines)),
        total=summary,
        by_study={k: totals(v) for k, v in sorted(studies.items())},
        truncations=failures,
    )


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "--ledger", action="store_true", help="Verify locally against a read-only meter."
    )
    args = ap.parse_args()
    report = audit(ledger=args.ledger)
    print(report["total"])
    print("Charges SHA-256", report["charges_sha256"])
