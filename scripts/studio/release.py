"""Derive a release from pinned manifests and receipts, including every failed or rejected unit."""

import argparse
import json
from collections import Counter
from hashlib import sha256
from pathlib import Path

from funatlas.flash import MODEL, Completion, request_digest
from funatlas.studio.catalog import BUNDLE, listings
from funatlas.studio.sources import Plan, Span

from .extend import MORE, SAMPLE
from .extract import BATCH, FINGERPRINT, assemble, classify, eligible, execute, hydrate, validate
from .meter import CEILING, SCALE, replayed, spent
from .proofs import SCHEMA, combine, unpack
from .sampling import SEED, priority, sample

RESULTS = Path("docs/v02/results")
INFERENCE = RESULTS / "inference"
RETRY = SAMPLE.with_name("recovery.json")


def read_samples():
    first, extra = [json.loads(p.read_bytes()) for p in [SAMPLE, MORE]]
    rows = listings()
    plan = Plan.model_validate_json((BUNDLE / "plan.json").read_bytes())
    baseline = [r.app for r in sample(rows, plan)]
    used = set(baseline)
    rest = [
        r.app
        for r in sorted(rows.values(), key=priority)
        if r.status == "released" and r.app not in used
    ]
    seen_ids = set()
    versions = {}
    for source, population, cap in [(first, baseline, 2), (extra, rest, 1)]:
        if source["seed"] != SEED or source["apps"] != population:
            raise ValueError("Sampling frame changed")
        count = Counter(u["app"] for u in source["units"])
        skipped = set(map(int, source["skipped"]))
        if (
            set(count) & skipped
            or set(count) | skipped != set(population)
            or max(count.values()) > cap
        ):
            raise ValueError("Cannot reconcile sampling denominators")
        for u in source["units"]:
            entry = rows[u["app"]]
            n = Span.model_validate(u["span"])
            if (
                entry.sha256 != u["source"]
                or u["id"] in seen_ids
                or n.end > entry.nbytes
                or not u["topics"]
                or not set(u["topics"]) <= entry.cues.keys()
                or versions.setdefault(entry.sha256, entry.app) != entry.app
                or "text" in u
            ):
                raise ValueError("Invalid unit origin")
            seen_ids.add(u["id"])
    return first["units"], extra["units"]


def by_label(folder):
    records = replayed(folder)
    indexed = {}
    for r in records:
        reply = Completion.model_validate(r)
        if reply.model != MODEL or reply.fingerprint != FINGERPRINT or r["label"] in indexed:
            raise ValueError("Unexpected model version or repeated receipt")
        indexed[r["label"]] = reply
    if spent(records) > CEILING:
        raise ValueError("Budget exceeded")
    return indexed


def projected(index):
    kinds = set()
    for label, reply in index.items():
        if "extract-" not in label:
            continue
        try:
            value = json.loads(reply.content)
        except ValueError:
            value = None
        kinds.add(isinstance(value, dict) and value.get("schema") == SCHEMA)
    if len(kinds) != 1:
        raise ValueError("Missing or mixed extraction receipts")
    return kinds.pop()


def stage(units, prefix, index, used, *, public):
    for offset in range(0, len(units), BATCH):
        batch = units[offset : offset + BATCH]
        i = offset // BATCH

        def take(kind, step=i, body=None):
            label = f"{prefix}{kind}-{step:03}"
            if label in used:
                raise ValueError("Duplicate replay")
            result = index[label]
            if body is not None and result.input_sha256 != request_digest(body):
                raise ValueError("Rehydrated request differs from receipt")
            used.add(label)
            return result

        if "text" in batch[0]:
            yield from classify(batch, i, take, strict=bool(prefix))
            continue
        answers = take("extract")
        if public:
            items = unpack(answers, batch)
            reviews = take("judge") if any(x["format"] == "candidate" for x in items) else None
            yield from combine(batch, items, reviews)
            continue
        chosen = validate(answers, set(range(len(batch))))
        needs_review = any(eligible(row, batch[k]["topics"]) for k, row in chosen.items())
        reviews = take("judge") if needs_review else None
        yield from assemble(batch, answers, reviews)


def first_pass(folder):
    index = by_label(folder)
    public = projected(index)
    used = set()
    initial, extra = read_samples()
    outputs = list(stage(initial, "", index, used, public=public))
    extension = list(stage(extra, "more-", index, used, public=public))
    recover = {
        "units": [
            u
            for u, o in zip(initial + extra, outputs + extension, strict=True)
            if o["state"] == "invalid"
        ]
    }
    return index, used, outputs, extension, recover


def summary(rows):
    return dict(
        n=len(rows),
        apps=len({r["app"] for r in rows}),
        states=dict(sorted(Counter(r["state"] for r in rows).items())),
        accepted_apps=len({r["app"] for r in rows if r["state"] == "ok"}),
    )


def replay(folder):
    index, used, initial, extra, recover = first_pass(folder)
    public = projected(index)
    if public and recover != json.loads(RETRY.read_bytes()):
        raise ValueError("Recovery must contain only first-pass invalid units")
    recovery = list(
        stage(
            recover["units"],
            "recover-",
            index,
            used,
            public=public,
        )
    )
    if used != {
        k
        for k in index
        if any(k.startswith(prefix) for prefix in ("extract-", "judge-", "more-", "recover-"))
    }:
        raise ValueError("Unused or missing extraction receipt")
    last = {o["id"]: o for o in recovery}
    final = [last.get(o["id"], o) for o in initial + extra]
    return final, dict(
        initial=summary(initial),
        extra=summary(extra),
        recovery=summary(recovery),
        combined=summary(final),
        requests=len(used),
        peak_cny=spent([r for r in replayed(folder) if r["label"] in used]) / SCALE,
    )


def sample_audit(records):
    """Order is frozen before reading any of the semantic audit results."""

    def rank(row):
        return sha256(f"funatlas:meaning:1/{row['id']}".encode()).digest()

    ordered = sorted(records, key=rank)
    return (
        [r for r in ordered if r["state"] == "ok"][:40]
        + [r for r in ordered if r["state"] == "inferred"][:10]
        + [r for r in ordered if r["state"] in {"promotion", "mismatch", "unclear"}][:10]
    )


def inspect_selected(folder, *, masked=False):
    """Return transient text to a trusted local reader only, never write it to the release."""
    if projected(by_label(folder)):
        raise ValueError(
            "Original prose is required for semantic reinspection. Use a new private ledger."
        )
    index, _, _, _, recover = first_pass(folder)
    by_id = {}
    for prefix, units in zip(
        ["", "more-", "recover-"], [*read_samples(), recover["units"]], strict=True
    ):
        for n, u in enumerate(units):
            rows = validate(
                index[f"{prefix}extract-{n // BATCH:03}"],
                set(range(min(len(units) - n // BATCH * BATCH, BATCH))),
            )
            by_id[u["id"]] = (u, rows.get(n % BATCH))
    from .gate import heldout

    selected = (heldout if masked else sample_audit)(replay(folder)[0])
    hydrated = hydrate({"units": [by_id[o["id"]][0] for o in selected]})
    for item, unit in zip(selected, hydrated["units"], strict=True):
        yield [
            item["id"],
            "masked" if masked else item["state"],
            *by_id[item["id"]][1],
            unit["text"],
        ]


def dump(records):
    return "".join(json.dumps(r, ensure_ascii=False, separators=(",", ":")) + "\n" for r in records)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--ledger", type=Path, default=INFERENCE)
    p.add_argument("--live", action="store_true")
    p.add_argument("--billable", action="store_true")
    p.add_argument("--recover", action="store_true")
    p.add_argument("--audit", action="store_true")
    p.add_argument("--out", type=Path)
    a = p.parse_args()
    if a.recover:
        if not (a.live and a.billable) or a.ledger.resolve() == INFERENCE.resolve():
            p.error("Use --live --billable and a separate working ledger")
        *_, first, extra, recovery = first_pass(a.ledger)
        print(summary(first), summary(extra), len(recovery["units"]), flush=True)
        locked = a.ledger.parent / "recovery.json"
        if locked.exists():
            if json.loads(locked.read_bytes()) != recovery:
                p.error("Recovery set differs from the locked manifest")
        else:
            locked.write_text(json.dumps(recovery, ensure_ascii=False, indent=1) + "\n")
        if recovery["units"]:
            execute(hydrate(recovery), a.ledger, 160, prefix="recover-")
    elif a.audit:
        if not a.live:
            p.error("--live is required to resolve original excerpts")
        for item in inspect_selected(a.ledger):
            print(json.dumps(item, ensure_ascii=False))
    else:
        result, report = replay(a.ledger)
        if a.out:
            with a.out.open("x", encoding="utf-8") as f:
                f.write(dump(result))
        elif dump(result) != (BUNDLE / "proposals.jsonl").read_text():
            raise ValueError("Snapshot cannot be reproduced")
        print(json.dumps(report, ensure_ascii=False, indent=2))
