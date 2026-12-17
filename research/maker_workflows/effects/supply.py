"""Locate already double-rated observations without searching for or admitting new text.

This retrospective audit comes after the comparisons. Keep these diagnoses separate
from the ranked inputs and never feed reader decisions into candidate generation.
"""

import argparse
from collections import Counter
from pathlib import Path

from funatlas.studio.account_rank import reviewed
from funatlas.studio.account_terms import Language
from funatlas.studio.design_evidence import Scope
from funatlas.studio.discovery import cite
from funatlas.studio.revision_types import ReviewState
from research.evidence_loop.holdout import REPORT, sample
from research.evidence_loop.meter import read

from .edition_score import window_votes
from .panel import canonical
from .replay import index
from .transfer_check import editions


def position(order, key):
    return order.index(key) + 1 if key in order else None


def diagnose(folder: Path, packs=None):
    packs = editions() if packs is None else packs
    old, release = packs["same"], packs["v05"]
    known = window_votes()
    previous = read(REPORT / "windows.json")
    saved = read(folder / "editions.json")["v05"]
    if saved["revision"] != release.revision:
        raise ValueError("Wrong release")
    topics = read(folder / "search.json")["terms"]
    questions = {r["id"]: r for r in sample("maker", public=True)}
    tables = {}
    result = {}
    for q, prompt in questions.items():
        genre = prompt["genre"]
        lists = saved["cases"][q]
        prior = lists["standard"]
        shown = lists["checked"]
        terms = Language.model_validate(topics[q])
        scope = Scope(
            apps=[],
            channels=["review", "discussion"],
            unresolved=[],
            excluded_pins=[],
            genres=[genre],
        )
        if genre not in tables:
            tables[genre] = index(release, genre)
        candidates = tables[genre]
        standalone = candidates.reference(terms)
        ranked = reviewed(release, scope, ReviewState(), terms, prior, limit=len(candidates.texts))
        if ranked[: len(shown)] != shown or len(shown) > 24:
            raise ValueError("The stored list is not a prefix of this ranking")
        records = []
        for (case, key), (_, first, second) in sorted(known.items()):
            if case != q or first != "direct" or second != "direct":
                continue
            src = cite(old, key)
            released = key in release.notes
            if released and (key not in candidates.texts or src != cite(release, key)):
                raise ValueError("A known release statement changed or is out of scope")
            records.append(
                dict(
                    key=key,
                    game=src.game,
                    statement=src.statement,
                    limit=src.limit,
                    historical={arm: position(w["offered"], key) for arm, w in previous[q].items()},
                    released=released,
                    standalone=position(standalone, key),
                    initial=position(prior, key),
                    fused=position(ranked, key),
                    shown=position(shown, key),
                )
            )
        if any(r["shown"] for r in records):
            status = "visible"
        elif any(r["released"] for r in records):
            status = "outside"
        elif records:
            status = "supplement"
        else:
            status = "unresolved"
        result[q] = dict(status=status, records=records)
    return dict(cases=result, totals=dict(Counter(v["status"] for v in result.values())))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inputs", type=Path)
    parser.add_argument("output", type=Path)
    cfg = parser.parse_args()
    report = diagnose(cfg.inputs)
    cfg.output.write_bytes(canonical(report) + b"\n")
    print(report["totals"])
    for q, row in report["cases"].items():
        for rec in row["records"]:
            if rec["released"] and not rec["shown"]:
                print(q, rec["game"], rec["initial"], rec["standalone"], rec["fused"])
