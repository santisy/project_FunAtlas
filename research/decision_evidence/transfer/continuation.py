"""Preserve an unanswered submission without retrying, changing inputs or releasing funds."""

from __future__ import annotations

import argparse
import sqlite3
from contextlib import closing

from funatlas.flash import request_digest
from funatlas.studio.billing import reserved

from .. import decisions, meter
from ..common import check, digest, fingerprint, parse, read, save, seal
from . import outcomes as study


def missing(stage, jobs, *, path=meter.METER, ledger=meter.STORE):
    """Require exact agreement of the request, the retained ticket and the provider journal."""
    check(stage in ("apply", "apply-review", "apply-use"), "Not a decision follow-up")
    label = stage + "-turn"
    expected = {request_digest(v): reserved(v) for v in jobs.values()}
    files = {}
    for entry in sorted((ledger / stage).glob("*/*.pending")):
        key = entry.parent.name
        check(
            entry.name == "00.pending"
            and key in expected
            and not entry.is_symlink()
            and not entry.parent.is_symlink()
            and not entry.with_suffix(".json").exists(),
            "Unexpected or completed reservation",
        )
        require = dict(label=label, input_sha256=key, reserved=expected[key])
        check(read(entry) == require, "Pending request changed")
        files[key] = expected[key]
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        pending = db.execute(
            "SELECT digest,amount FROM requests WHERE stage=? AND finish IS NULL",
            (meter.PREFIX + label,),
        ).fetchall()
    check(sorted(pending) == sorted(files.items()), "Missing reservation or duplicate charge")
    return files


def resume(live=False):
    cases = study.schedule()
    base = study.baseline(cases)
    jobs = {
        (q, a): study.request(r, a)
        for q, r in cases.items()
        for a in study.ROUTES
        if r["reports"][a]
    }
    seal(
        "use01-proposals",
        protocol=fingerprint(study.HERE / "outcomes.md"),
        source=fingerprint(study.HERE / "outcomes.py"),
        controls=fingerprint(decisions.HERE / "decisions.py"),
        projects=digest(cases),
        unaided=digest(base),
        requests=digest({q + "_" + a: request_digest(v) for (q, a), v in jobs.items()}),
    )
    lost = missing("apply", jobs)
    check(lost, "Nothing to reconcile")
    seal(
        "use-transport",
        program=fingerprint(study.HERE / "continuation.py"),
        record=fingerprint(study.HERE / "transport.md"),
    )
    good = {i: r for i, r in jobs.items() if request_digest(r) not in lost}
    replies = meter.dispatch("apply", good, live=live, workers=6)
    answers = {q: dict.fromkeys(["unaided", *study.ROUTES], base.get(q)) for q in cases}
    for q, arm in jobs:
        reply = replies.get((q, arm))
        answers[q][arm] = decisions.decode(parse(reply)) if reply else None
    save(study.PROMPTS, answers)
    seal("use-transport-interruptions", unresolved=lost)
    print(seal("use02-results", answers=digest(answers)))
    print("Lost", len(lost), "committed", sum(lost.values()) / meter.SCALE, "CNY")
    meter.display()


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--live", action="store_true")
    resume(cli.parse_args().live)
