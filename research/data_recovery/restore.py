"""Rebuild every previously unresolved Steam label from existing immutable receipts."""

from collections import Counter
from hashlib import sha256
from pathlib import Path

from research.label_recovery import panel

ROOT = Path(".cache/v05-data")
FOLDER = Path(__file__).parent
RAW = ROOT / "raw" / "unresolved.jsonl"


def restore():
    RAW.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    pack = panel.catalog()
    _, _, pool, audit = panel.load(pack)
    items = [r for r in pool.values() if r.outcome == panel.CASE]
    if len(items) != 17195:
        raise ValueError("Expected all unresolved Steam keys")
    print("Replaying", len(items), "items from", len({r.job for r in items}), "saved jobs")
    candidates = panel.verified(items, pack, audit)
    records = []
    for item in items:
        source = candidates[item.key]
        ledger, meta = audit[item.key]
        records.append(
            {
                "key": item.key,
                "genre": item.genre,
                "reason": item.reason,
                "origin": item.stage,
                "sample_plan": item.plan,
                "exclude": list(item.excluded),
                "prior_batch": ledger["batch"],
                "prior_verifier": ledger["verifier"],
                "index": meta["index"],
                "row": source.row.model_dump(mode="json"),
                "passage": source.fragment.text,
                "title": source.fragment.game,
            }
        )
    raw = panel.encode(records)
    panel.same_or_new(RAW, raw)
    print(len(records), sha256(raw).hexdigest())
    print(Counter(r["reason"] for r in records))


if __name__ == "__main__":
    restore()
