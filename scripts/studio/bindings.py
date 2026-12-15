"""Bind a release to source bytes during ingestion. Never output or retain source bodies."""

import argparse
import json
import sys
from collections import defaultdict
from hashlib import sha256

from funatlas.studio.catalog import BUNDLE
from funatlas.studio.pack import load, rows
from funatlas.studio.reader import no_duplicates
from funatlas.studio.records import Proposal, Reading


def summary(entries):
    records = sorted([k, size, digest] for k, (size, digest) in entries.items())
    data = json.dumps(records, separators=(",", ":"), ensure_ascii=False).encode()
    return {
        "count": len(records),
        "bytes": sum(n for _, n, _ in records),
        "sha256": sha256(data).hexdigest(),
    }


def editorial(root=BUNDLE):
    keys = {r.id for r in rows(root / "readings.jsonl", Reading)}
    return {
        p.id: p.span
        for p in rows(root / "proposals.jsonl", Proposal)
        if p.id in keys and p.state == "ok"
    }


def expected(pack, fragments):
    return {
        "schema": "capture-check/1",
        "dataset": pack.revision,
        "sources": summary({k: (r.nbytes, r.sha256) for k, r in pack.sources.items()}),
        "notes": summary(
            {k: (r.span.end - r.span.start, r.span.sha256) for k, r in pack.notes.items()}
        ),
        "store_fragments": summary({k: (s.end - s.start, s.sha256) for k, s in fragments.items()}),
    }


def verify_receipt(pack, receipt):
    locked = expected(pack, editorial())
    if any(receipt.get(k) != v for k, v in locked.items()):
        raise ValueError("The capture receipt does not describe this release")
    return locked


def fingerprint(data):
    return len(data), sha256(data).hexdigest()


def bind(pack, fragments, stream):
    """Consume one source or selected store fragment at a time. Fail on missing or extra items."""
    index = defaultdict(list)
    for note in pack.notes.values():
        index[note.source].append(note)
    sources, spans, selected = {}, {}, {}
    for record in stream:
        if (
            not isinstance(record, dict)
            or set(record) != {"kind", "key", "text"}
            or not all(isinstance(v, str) for v in record.values())
        ):
            raise ValueError("Expected kind, key and text")
        key = record["key"]
        data = record["text"].encode()
        if record["kind"] == "source":
            src = pack.sources.get(key)
            if not src or key in sources or not src.resolves(data):
                raise ValueError("Unknown, repeated or changed source")
            sources[key] = fingerprint(data)
            for n in index[key]:
                if not n.span.check(data):
                    raise ValueError("Source span mismatch")
                spans[n.key] = fingerprint(data[n.span.start : n.span.end])
        elif record["kind"] == "store_fragment":
            span = fragments.get(key)
            digest = fingerprint(data)
            if key in selected or not span or digest != (span.end - span.start, span.sha256):
                raise ValueError("Unknown, repeated or changed store fragment")
            selected[key] = digest
        else:
            raise ValueError("Unknown record kind")
    result = dict(
        schema="capture-check/1",
        dataset=pack.revision,
        sources=summary(sources),
        notes=summary(spans),
        store_fragments=summary(selected),
    )
    if result != expected(pack, fragments):
        raise ValueError("Missing source or fragment")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--stdin",
        required=True,
        action="store_true",
        help="Read private UTF-8 JSONL from a trusted local ingestion process",
    )
    parser.parse_args()
    try:
        report = bind(
            load(),
            editorial(),
            (json.loads(line, object_pairs_hook=no_duplicates) for line in sys.stdin.buffer),
        )
    except (ValueError, TypeError, RecursionError):
        parser.error(
            "Source validation failed. Check completeness, keys, versions and UTF-8 intervals locally."
        )
    print(json.dumps(report, indent=2))
