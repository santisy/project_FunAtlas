"""Validate exact stage, digest, model and token usage against the private meter. No request text leaves it."""

import argparse
import sqlite3
from collections import Counter, defaultdict
from contextlib import closing

from funatlas.flash import MODEL, Completion
from funatlas.studio.billing import FINGERPRINT, SCALE, charged, peak_units
from funatlas.studio.design_model import METER

from .cohort import ROOT, immutable, read, require
from .meter import CAP, PREFIX


def tapes(base=ROOT):
    for p in sorted((base / "tapes").glob("*/*/00.json")):
        require(not p.is_symlink(), "No linked receipts")
        stage = p.parent.parent.name
        receipt = Completion.model_validate(read(p)["reply"])
        require(receipt.input_sha256 == p.parent.name, "Receipt path mismatch")
        require(
            receipt.model == MODEL and receipt.fingerprint == FINGERPRINT, "Deployment mismatch"
        )
        u = receipt.usage
        yield dict(
            stage=stage,
            digest=receipt.input_sha256,
            prompt=u.prompt_tokens,
            cached=u.prompt_cache_hit_tokens,
            generated=u.completion_tokens,
            finish=receipt.finish,
            ms=receipt.ms,
            amount=charged(receipt),
        )


def reconcile(rows, meter=METER):
    with closing(sqlite3.connect(meter.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        debits = db.execute(
            "SELECT stage,digest,model,fingerprint,prompt,cached,generated,finish,ms,amount FROM requests WHERE stage GLOB ?",
            (PREFIX + "*",),
        ).fetchall()
    expected = Counter(
        (
            PREFIX + r["stage"] + "-turn",
            r["digest"],
            MODEL,
            FINGERPRINT,
            r["prompt"],
            r["cached"],
            r["generated"],
            r["finish"],
            r["ms"],
            r["amount"],
        )
        for r in rows
    )
    require(
        len(rows) > 0 and all(v == 1 for v in expected.values()) and expected == Counter(debits),
        "Unmatched or pending receipt",
    )
    return summarize(rows)


def summarize(rows):
    total = Counter()
    stages = defaultdict(Counter)
    for r in rows:
        cost = peak_units(r["prompt"], r["cached"], r["generated"])
        require(cost == r["amount"], "Wrong tariff")
        item = dict(calls=1, **{k: r[k] for k in ("prompt", "cached", "generated", "amount")})
        total.update(item)
        stages[r["stage"]].update(item)
    require(total["amount"] <= CAP, "Study cap exceeded")
    return dict(
        model=MODEL,
        fingerprint=FINGERPRINT,
        scale=SCALE,
        ceiling=CAP,
        total=dict(total),
        stages=dict(stages),
    )


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--save", action="store_true")
    cfg = ap.parse_args()
    rows = list(tapes())
    result = reconcile(rows)
    if cfg.save:
        immutable(ROOT / "release/receipts.json", rows)
        immutable(ROOT / "release/usage.json", result)
    print(result["total"], result["total"]["amount"] / SCALE)
