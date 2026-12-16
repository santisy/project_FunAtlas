"""Replicate a blinded Google screening study or score a verified operator queue."""

import argparse
import json
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from itertools import batched
from pathlib import Path

from research.label_recovery.panel import same_or_new
from scripts.studio.field import decision_screen as model
from scripts.studio.field.decision_cloud import CloudError, Decisions
from scripts.studio.field.decision_ledger import Ledger

from .filter_draw import LOCAL, PUBLIC
from .queue import PARENT, file_hash
from .receipts import canonical, digest
from .restore import FOLDER, ROOT
from .run import read_lines, save

PRIVATE = ROOT / "private"


def verify_policy():
    files = [Path(model.__file__), FOLDER / "decision-plan.md", PUBLIC / "sample.json"]
    seal = {
        "files": {p.name: file_hash(p) for p in files},
        "model": model.MODEL,
        "question": digest(canonical(model.PROMPT)),
        "max_useful": model.USEFUL_MAX,
        "min_noise": model.NOISE_MIN,
    }
    same_or_new(PUBLIC / "policy.json", canonical(seal) + b"\n")


def load(source):
    if source == "study":
        path = LOCAL / "mapping.jsonl"
        expected = json.loads((PUBLIC / "sample.json").read_bytes())["private"][path.name]
    else:
        path = PRIVATE / f"{source}.jsonl"
        record = json.loads(path.with_suffix(".json").read_bytes())
        if record["parent"] != PARENT:
            raise ValueError("Different parent")
        expected = record["queue"]
    if file_hash(path) != expected:
        raise ValueError("Input drift")
    seen = set()
    for r in read_lines(path):
        span = r["span"] if source == "study" else r["span"]["sha256"]
        if span in seen or digest(r["passage"].encode()) != span:
            raise ValueError("Repeated or invalid passage")
        seen.add(span)
        yield r


def classify(ledger, client, stage, entry):
    for attempt in range(5):
        try:
            result = model.screen(ledger, client, stage, entry["passage"])
            return dict(key=entry["key"], **result)
        except CloudError as e:
            if e.code not in (401, 429, 500, 502, 503, 504) or attempt == 4:
                raise
            time.sleep(2**attempt)


def evaluate(source, records, project, workers):
    ledger = Ledger()
    hist = Counter()
    output = []
    started = time.monotonic()
    with (
        Decisions(project) if project else nullcontext() as client,
        ThreadPoolExecutor(max_workers=workers) as pool,
    ):

        def one(row):
            return classify(ledger, client, source, row)

        for chunk in batched(records, min(len(records), workers * 32)):
            part = list(pool.map(one, chunk))
            hist.update(r["action"] for r in part)
            output.extend(part)
            if project:
                print(
                    len(output),
                    dict(hist),
                    round(time.monotonic() - started, 1),
                    ledger.summary(),
                    flush=True,
                )
    return output


def run(source, project, workers, start=0, take=None):
    verify_policy()
    records = list(load(source))
    if (
        start < 0
        or start >= len(records)
        or (take is not None and (take <= 0 or start + take > len(records)))
    ):
        raise ValueError("Invalid slice")
    records = records[start:] if take is None else records[start : start + take]
    results = evaluate(source, records, project, workers)
    if len(results) != len(records) or len({x["request"] for x in results}) != len(results):
        raise ValueError("Incomplete or repeated requests")
    suffix = f"-{start}-{len(records)}" if start or take else ""
    path = PRIVATE / f"decision-{source}{suffix}.jsonl"
    save(path, results)
    print(
        len(results),
        file_hash(path),
        Counter(r["action"] for r in results),
        sum(r["tokens"] for r in results),
    )


def historical_queue(through):
    from . import older_queue
    from .inventory import MANIFEST

    location = older_queue.queue_path(through)
    info = json.loads(location.with_suffix(".json").read_bytes())
    if (
        info["through"] != (through if through is not None else older_queue.TOTAL)
        or info["format"] != "funatlas-older-queue-1"
        or info["frame_sha256"] != older_queue.pagination.FRAME_SHA256
        or info["inventory_sha256"] != file_hash(MANIFEST)
        or info["parent"] != PARENT
        or info["bytes"] != location.stat().st_size
        or info["queue"] != file_hash(location)
    ):
        raise ValueError("Invalid historical screen inputs")
    return location.stem


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "source", choices=("study", "fresh", "recover", "extension", "confirm", "older")
    )
    cli.add_argument("--through", type=int, help="Process a sealed historical stream prefix.")
    cli.add_argument("--live-project")
    cli.add_argument("--workers", type=int, choices=range(1, 49), default=8)
    cli.add_argument("--start", type=int, default=0)
    cli.add_argument("--take", type=int)
    a = cli.parse_args()
    if a.through is not None and a.source != "older":
        cli.error("--through is only for the historical queue")
    name = historical_queue(a.through) if a.source == "older" else a.source
    run(name, a.live_project, a.workers, a.start, a.take)
