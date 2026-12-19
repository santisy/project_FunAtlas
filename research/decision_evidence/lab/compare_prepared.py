"""Exercise every source, exclusions, scoped search, connections and two stdio clients."""

from __future__ import annotations

import asyncio
from collections import Counter
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from ..common import GENRES, HERE, check, digest, fingerprint, read
from . import acceptance, linked_acceptance, prepared
from .library import Inspect, Released, Search
from .linked import Connections, Explore
from .session import Session


def queries(book):
    """Draw public query fragments within each role. Never use answer judgments."""
    for role in ("player", "developer", "rule"):
        sources = sorted(
            (k for k in book.allowed if book.docs[k]["role"] == role),
            key=lambda k: digest(["lookup-parity-1", k]),
        )
        for i, key in enumerate(sources[:80]):
            doc = book.docs[key]
            terms = " ".join(doc["text"].split()[:7])
            options = [
                {},
                {"app": doc["app"]},
                {"genre": doc["genre"]},
                {"role": role},
            ]
            yield (
                Search(question=terms, limit=1 + i % 16, **options[i % 4]),
                key if i % 5 == 0 else None,
            )
    for key in sorted(book.more):
        yield Search(question=book.docs[key]["text"], with_context=True), None
    yield Search(question="qzxndvkrplzxyv"), None


def sources(a, b):
    check(
        a.apps == b.apps
        and a.keys == b.keys
        and a.docs == b.docs
        and a.grades == b.grades
        and a.more == b.more
        and a.allowed == b.allowed,
        "Different lexical corpus",
    )
    checks = []
    excluded = 0
    for key in a.keys:
        source = Inspect(key=key)
        if key in a.allowed:
            record = a.open(source, a.allowed)
            short = a.card(key)
            check(record == b.open(source, b.allowed) and short == b.card(key), "Citation drift")
            checks.append(digest([record.model_dump(), short.model_dump()]))
        else:
            for book in (a, b):
                try:
                    book.open(source, book.docs)
                except ValueError as exc:
                    check(str(exc) == "Missing or unavailable source", "Unexpected rejection")
                else:
                    raise ValueError("Exclusion failed")
            excluded += 1
    return dict(opened=len(checks), excluded=excluded, cards=digest(checks))


def rankings(a, b):
    rows = []
    counts = Counter()
    for query, withdrawal in queries(a):
        deny = {withdrawal} if withdrawal else set()
        baseline = a.search(query, a.available(deny))
        check(baseline == b.search(query, b.available(deny)), "Different lexical response")
        check(not any(row.source.key in deny for row in baseline.candidates), "Withdrawal surfaced")
        counts["queries"] += 1
        counts["withdrawals"] += bool(deny)
        counts["empty"] += not baseline.candidates
        counts["context"] += query.with_context
        counts["returned"] += len(baseline.candidates)
        rows.append(digest([query.model_dump(), withdrawal, baseline.model_dump()]))
    check(counts["queries"] == 265 and counts["empty"] > 0, "Incomplete sample")
    return dict(**counts, rankings=digest(rows))


def links(a, b):
    left, right = Connections(a), Connections(b)
    first, second = Session(a), Session(b)
    check(left.index == right.index, "Different link sets")
    covered = set()
    readings = []
    for genre in GENRES:
        offset = 0
        while offset is not None:
            request = Explore(genre=genre, offset=offset, limit=4)
            baseline = left.find(first, request)
            check(baseline == right.find(second, request), "Link page drift")
            for group in baseline.groups:
                covered.update(account.connection for account in group.accounts)
            readings.append(digest(baseline.model_dump()))
            offset = baseline.next_offset
    check(covered == left.index.keys(), "Some connections were never retrieved")
    return dict(connections=len(covered), pages=len(readings), groups=digest(readings))


async def sessions():
    results = {}
    for name, exercise in (
        ("lexical", acceptance.exercise),
        ("linked", linked_acceptance.exercise),
    ):
        with TemporaryDirectory() as home:
            rows = await exercise(Path(home), prepared=True)
        check(rows == read(HERE / "evidence" / f"mcp-{name}.json"), "Different stdio response")
        results[name] = dict(
            calls=len(rows),
            refusals=sum(bool(r["result"].get("error")) for r in rows),
            responses=digest(rows),
        )
    return results


def compare():
    before = fingerprint(prepared.FILE)
    with closing(Released()) as a, closing(Released(prepared=True)) as b:
        counts = sources(a, b) | rankings(a, b) | links(a, b)
    result = dict(**counts, mcp=asyncio.run(sessions()), projection=before)
    check(before == fingerprint(prepared.FILE) == prepared.PIN, "Local file changed")
    return result


if __name__ == "__main__":
    import argparse
    import json

    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--print-only", action="store_true")
    options = cli.parse_args()
    report = compare()
    print(json.dumps(report, indent=2, sort_keys=True))
    if not options.print_only:
        check(report == read(HERE / "evidence/lookup-parity.json"), "Parity record changed")
