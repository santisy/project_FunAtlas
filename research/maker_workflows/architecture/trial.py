"""Run the four pipelines on request-only inputs. Scoring fields never enter this module."""

from __future__ import annotations

import argparse
from collections import Counter
from contextlib import contextmanager
from dataclasses import asdict
from time import perf_counter

from funatlas.config import Settings
from funatlas.studio import investigation_prompts as prompt
from funatlas.studio import statement_index
from funatlas.studio.evidence_search import Finder, Question
from funatlas.studio.handbook import Book, load_vectors
from funatlas.studio.handbook_search import Shelf
from funatlas.studio.investigation import ROUTES, Investigation
from funatlas.studio.release import open_snapshot

from . import accounting
from .common import BASE, EDITION, INDEX, REVISION, check, digest, fingerprint, read, save

ED = BASE / "edition"
NAMES = dict(zip("ABCD", ROUTES, strict=True))


def cases(directory):
    data = read(directory / "inputs.json")
    check(
        all(set(t) == {"genre", "query"} and t["genre"] for t in data.values()),
        "Unexpected input field",
    )
    return {q: Question(**t) for q, t in data.items()}


@contextmanager
def opened(folder, *, partial=False):
    meta = read(folder / "index.json")
    with open_snapshot(Settings(dsn="postgresql:///funatlas", schema="funatlas")) as lib:
        check(
            lib.edition == EDITION
            and lib.pack.revision == REVISION
            and lib.encoder
            and not lib.reviews,
            "Edition drift",
        )
        finder = Finder(lib, statement_index.load(INDEX, lib.pack))
        check(meta["index"] == fingerprint(folder / "book.f32"), "Index mismatch")
        book = Book.model_validate(read(folder / "book.json"))
        check(book.revision == meta["revision"], "Handbook mismatch")
        shelf = Shelf(book, load_vectors(book, folder / "book.f32"), finder, complete=not partial)
        yield finder, shelf


def measured(call):
    before = perf_counter()
    out = call()
    return out, round((perf_counter() - before) * 1000, 3)


def run_batch(finder, shelf, items, names, live, prepared=None):
    if prepared is None:
        requests = {q: prompt.initial(t) for q, t in items.items()}
        responses = accounting.dispatch("plan", requests, live=live)
        plans = {q: prompt.focus(t, responses[q]) for q, t in items.items()}
        receipts = {q: r.input_sha256 for q, r in responses.items()}
    else:
        plans = {q: prepared[q] for q in items}
        check(
            all(all(p in t.query for p in plans[q].parts) for q, t in items.items()),
            "Client changed a clause",
        )
        receipts = {q: None for q in items}
    output = {}
    times = {q: {} for q in items}
    studies = {}
    inputs = {}
    for q, t in items.items():
        try:
            inv = Investigation(finder, t, shelf)
            first, ms = measured(lambda inv=inv, q=q: inv.open(plans[q]))
        except ValueError as exc:
            output[q] = dict(failed=digest(str(exc)), plan=asdict(plans[q]), receipt=receipts[q])
            continue
        if not first:
            output[q] = dict(failed="empty", plan=asdict(plans[q]), receipt=receipts[q])
            continue
        times[q]["first"] = ms
        inputs[q] = inv.read_request(plans[q], first)
        studies[q] = (inv, first)
    reads = accounting.dispatch("read", inputs, live=live)
    follow = {}
    state = {}
    for q, (inv, first) in studies.items():
        reading = prompt.inspect(reads[q], prompt.codes(items[q], first))
        output[q] = dict(
            plan=asdict(plans[q]),
            receipt=receipts[q],
            first=first,
            read=asdict(reading),
            inspection=reads[q].input_sha256,
            arms={},
        )
        for name in names:
            method = NAMES[name]
            sub, ms = measured(
                lambda inv=inv, method=method, q=q, first=first, reading=reading: inv.supplement(
                    method, plans[q], first, reading
                )
            )
            times[q][name] = ms
            if sub.keys:
                follow[q, name] = inv.choose_request(plans[q], first, reading, sub)
            state[q, name] = (inv, first, reading, sub)
    # Seedless deterministic dispatch permutation based only on the request body.
    follow = dict(sorted(follow.items(), key=lambda r: digest(r[1])))
    extra = accounting.dispatch("select", follow, live=live)
    for (q, name), (inv, first, reading, sub) in state.items():
        reply = extra.get((q, name))
        value = inv.result(plans[q], first, reading, sub, reply)
        result = asdict(value)
        result.pop("first")
        result["selection"] = reply.input_sha256 if reply else None
        output[q]["arms"][name] = result
    return output, times


def run(root, folder, output, names="ABCD", *, live=False, partial=False, batch=12, prepared=None):
    items = cases(root)
    print("Requests", len(items), "edition", folder.name, "arms", names, "live", live, flush=True)
    all_rows = {}
    timing = {}
    with opened(folder, partial=partial) as (finder, shelf):
        for i in range(0, len(items), batch):
            subset = {k: items[k] for k in sorted(items)[i : i + batch]}
            dest = output / "bands" / f"{i:04d}.json"
            values, durations = run_batch(finder, shelf, subset, names, live, prepared)
            save(dest, values)
            all_rows.update(values)
            timing.update(durations)
            print("Window", len(all_rows), flush=True)
            accounting.display()
    save(output / "sources.json", all_rows)
    if not (output / "ms.json").exists():
        save(output / "ms.json", timing)
    print(
        "Checks",
        len(all_rows),
        digest(all_rows),
        Counter(
            z
            for t in all_rows.values()
            for row in t.get("arms", {}).values()
            for z in row["failed"]
        ),
        "empty",
        sum("failed" in t for t in all_rows.values()),
        flush=True,
    )


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("phase", choices=["trial", "old", "full"])
    ap.add_argument("--live", action="store_true")
    cfg = ap.parse_args()
    root = BASE / "dev" / ("full" if cfg.phase == "old" else cfg.phase)
    partial = cfg.phase in ("trial", "old")
    folder = ED / "dev-ce69e5cbff" if partial else ED
    run(
        root,
        folder,
        root / ("ab" if cfg.phase == "old" else "compare"),
        names="AB" if cfg.phase == "old" else "ABCD",
        live=cfg.live,
        partial=partial,
    )
