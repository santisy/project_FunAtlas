"""Reproduce archived decompositions and compare the same fixed player-channel requests."""

from pathlib import Path

from funatlas.studio.account_rank import eligible
from funatlas.studio.account_terms import Language, decompose
from funatlas.studio.design_evidence import Scope
from funatlas.studio.snapshot import load
from funatlas.studio.updates import apply, decode
from research.evidence_loop.editions import parent
from research.evidence_loop.holdout import REPORT, sample
from research.evidence_loop.meter import Tape, read
from research.maker_workflows.development_cases import cases

from .account_rank import Query, Statements

OLD = "7d25f74ce942f4e6da9870030c17085c130d5f59d16e780a857ba5f20f2babfd"
NEW = "c7bce2f3e8ba63bc248030ba3be2e6eb83c536d7f21bf43941cec70f3ced5254"


def corpus():
    state = parent()
    baseline, release = state.pack, load().pack
    if (
        (baseline.revision, release.revision) != (OLD, NEW)
        or baseline.genres != release.genres
        or baseline.catalog != release.catalog
        or any(release.notes.get(k) != n for k, n in baseline.notes.items())
    ):
        raise ValueError("Only the two published, additive editions can be compared")
    return state, release


def replay_terms(case, development):
    folder, prefix = ("dev", "dev") if development else ("prospective", "survey")
    root = Path(".cache/v05") / folder / "accounts" / case["id"]
    tape = Tape(root / "terms", prefix, live=None)
    facets = decompose(tape, [], case["question"])
    tape.complete()
    if facets.model_dump() != read(root / "terms.json"):
        raise ValueError("Changed decomposition")
    return facets.english


def requests(development):
    if development:
        return [
            dict(id=c.id, question=c.question, genre=c.genre)
            for c in cases()
            if c.group == "maker_questions"
        ]
    return sample("maker", public=True)


def index(pack, genre):
    scope = Scope(
        apps=[], channels=["review", "discussion"], unresolved=[], excluded_pins=[], genres=[genre]
    )
    return Statements(dict(eligible(pack, scope, set())))


def search(pack, rows, terms):
    result = {}
    for genre in sorted({r["genre"] for r in rows}):
        stmt = index(pack, genre)
        for row in rows:
            if row["genre"] != genre:
                continue
            q = row["id"]
            facets = terms[q]
            query = Query.parse(row["question"], facets)
            result[q] = {
                "reference": stmt.reference(facets)[:3],
                "candidate": [m.key for m in stmt.rank(query)[:3]],
            }
    return result


def window_order(state, rows, terms):
    more = apply(state, decode((REPORT / "update.json").read_bytes())).pack
    original = read(REPORT / "windows.json")
    if list(original) != [r["id"] for r in rows]:
        raise ValueError("Window set mismatch")
    result = {row["id"]: {} for row in rows}
    for label, pack in (("parent", state.pack), ("supplement", more)):
        for genre in sorted({r["genre"] for r in rows}):
            stmt = index(pack, genre)
            for row in rows:
                if row["genre"] != genre:
                    continue
                q = row["id"]
                query = Query.parse(row["question"], terms[q])
                for arm, data in original[q].items():
                    if (label == "supplement") == (arm == "expanded"):
                        offered = data["offered"]
                        result[q][arm] = [m.key for m in stmt.rank(query, offered)]
    return result


def run(development, saved=None):
    rows = requests(development)
    if saved is None:
        terms = {r["id"]: replay_terms(r, development) for r in rows}
    else:
        terms = {r["id"]: Language.model_validate(saved[r["id"]]) for r in rows}
    state, release = corpus()
    result = {
        "terms": {k: t.model_dump() for k, t in terms.items()},
        "v04": search(state.pack, rows, terms),
        "v05": search(release, rows, terms),
    }
    if not development:
        result["windows"] = window_order(state, rows, terms)
    return release, result
