"""Check both lookup orders against all release titles and dynamic exclusions."""

from __future__ import annotations

import argparse
import resource
from collections import Counter, defaultdict
from dataclasses import replace
from itertools import combinations
from pathlib import Path

from funatlas.config import Settings
from funatlas.studio import compact_search, release, statement_index
from funatlas.studio.design_evidence import Scope
from funatlas.studio.evidence_search import Finder
from funatlas.studio.revision_types import ReviewState
from research.maker_workflows.architecture.common import (
    EDITION,
    GENRES,
    INDEX,
    REVISION,
    check,
    digest,
    fingerprint,
    read,
    save,
)
from research.maker_workflows.query_runtime import measure

HERE = Path("research/maker_workflows/eligibility")
LAB = Path(".cache/work/eligibility")
LOCK = LAB / "binding.json"
TEXT = (
    "I was uncertain what a second attempt would change.",
    "We compared a safe action to a more immediate reward.",
    "The next opportunity disappears while choosing.",
    "I could not tell whether I had paid the price.",
)
ALL = ["review", "discussion"]
ROLES = (ALL, ALL[:1], ALL[1:])


def binding():
    return dict(
        timing=measure.verify(),
        files={p.name: fingerprint(p) for p in (Path(__file__), HERE / "protocol.md")},
    )


def verify():
    inputs = binding()
    check(read(LOCK) == inputs, "Eligibility study changed")
    return digest(inputs)


class Encoded:
    def __init__(self, encoder):
        self.vectors = {t: encoder.query(t) for t in TEXT}

    def query(self, text):
        return self.vectors[text].copy()


def tasks(apps):
    for i, app in enumerate(sorted(apps)):
        for roles in ROLES:
            yield (
                "title",
                Scope(apps=[app], channels=roles, unresolved=[], excluded_pins=[]),
                TEXT[i % len(TEXT)],
            )
    groups = [(), *[(g,) for g in GENRES], *combinations(GENRES, 2)]
    for i, gs in enumerate(groups):
        label = ("all", "genre", "pair")[len(gs)]
        for roles in ROLES:
            yield (
                label,
                Scope(apps=[], genres=list(gs), channels=roles, unresolved=[], excluded_pins=[]),
                TEXT[i % len(TEXT)],
            )


def run(rep):
    key = verify()
    with release.open_snapshot(Settings(dsn="postgresql:///funatlas", schema="funatlas")) as lib:
        check(
            lib.pack.revision == REVISION and lib.edition == EDITION and lib.encoder,
            "Wrong release",
        )
        pack = lib.pack
        staged = replace(lib, encoder=Encoded(lib.encoder))
        matrix = statement_index.load(INDEX, pack)
        base = Finder(staged, matrix)
        before = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        fast = compact_search.ScopedFinder(staged, matrix)
        loaded = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        catalog = defaultdict(list)
        for k, note in pack.notes.items():
            channel = pack.sources[note.source].channel
            if channel in ALL:
                catalog[pack.apps[k]].append((channel, k))
        check(set(catalog) <= set(pack.catalog), "Unknown titles")
        check(
            {k for terms in catalog.values() for _, k in terms} == set(base.keys), "Bad title map"
        )
        workload = list(tasks(pack.catalog))
        print(
            "Cases", len(workload), "titles", len(pack.catalog), "covered", len(catalog), flush=True
        )
        results = {}
        counts = Counter()
        errors = []
        for i, (group, scope, text) in enumerate(reversed(workload) if rep else workload, 1):
            label = group + "-" + str(len(scope.channels))
            members = scope.apps or [
                a for a in catalog if not scope.genres or pack.genres[a] in scope.genres
            ]
            wanted = {k for a in members for c, k in catalog.get(a, ()) if c in scope.channels}
            removed = set()
            restricted = group != "title" or scope.channels == ALL
            for second in range(1 + int(restricted)):
                live = wanted - removed
                state = ReviewState(excluded=sorted(removed))
                identity = digest([scope.model_dump(), text, second])
                check(identity not in results, "Repeated task")
                reference = compare(base, scope, state, text, live)
                alternative = compare(fast, scope, state, text, live)
                if reference != alternative:
                    errors.append(identity)
                counts["empty"] += int(not live)
                counts["masked"] += second
                counts["masked_nontrivial"] += int(bool(removed))
                counts[label] += 1
                results[identity] = [
                    len(live),
                    len(removed),
                    digest(reference),
                    digest(alternative),
                ]
                cut = 3 if group == "title" else 40
                removed.update(k for order in reference for k in order[:cut])
            if i % 750 == 0:
                print(
                    "Completed",
                    i,
                    "base scopes",
                    len(results),
                    "states",
                    len(errors),
                    "disagreements",
                    flush=True,
                )
        peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        data = dict(
            evidence=key,
            titles=len(pack.catalog),
            with_player_records=len(catalog),
            base=len(workload),
            extra=fast.context.matrix.nbytes,
            counts=counts,
            states=len(results),
            slots=2 * sum(min(v[0], 40) for v in results.values()),
            errors=sorted(errors),
            signature=digest(results),
        )
        check(len(results) == 4 * len(pack.catalog) + 132, "Missing scope")
        save(LAB / f"detail-{rep}.json", results)
        save(LAB / "summary.json", data)
        save(LAB / f"memory-{rep}.json", dict(before=before, loaded=loaded, peak=peak))
        print(
            "Finished",
            rep,
            digest(data),
            counts,
            "peak KiB",
            before,
            loaded,
            peak,
            "differences",
            len(errors),
        )
        check(not errors, "Diverging orders")


def compare(engine, scope, state, text, allowed):
    eligible = engine.eligible(scope, state)
    check({engine.keys[i] for i in eligible} == allowed, "Eligibility changed")
    context = engine.passage(scope, state, text)
    statements = engine.nearest(eligible, [text])[0]
    for order in (context, statements):
        check(
            len(set(order)) == len(order) == min(40, len(allowed)) and set(order) <= allowed,
            "Scope violation",
        )
    return [context, statements]


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("action", choices=("seal", "check", "first", "repeat"))
    args = ap.parse_args()
    if args.action == "seal":
        save(LOCK, binding())
    print("Frozen", verify(), flush=True)
    if args.action in ("first", "repeat"):
        run(int(args.action == "repeat"))
