"""Paired retrieval ablations. Only a fresh holdout plan requires an opt-in Flash call."""

import argparse
import csv
import inspect
import json
from collections import Counter
from contextlib import ExitStack
from hashlib import sha256
from pathlib import Path

from funatlas.config import Settings
from funatlas.flash import Flash, payload, request_digest
from funatlas.studio import design_dialogue as current
from funatlas.studio import engine as legacy
from funatlas.studio.design_evidence import GENRES, Scope, channel_of, document, retrieve, stance
from funatlas.studio.design_model import DesignModel
from funatlas.studio.design_search import Search, contextual_sources, sources
from funatlas.studio.genres import genre_of
from funatlas.studio.retrieval import rank
from funatlas.studio.service import open_library

from .diner_audit import receipts as verify_receipts
from .host import verify

DEVELOPMENT = (
    Path("eval/v02/evidence.tsv"),
    Path("eval/v02/dialogue.tsv"),
    Path("eval/diner/depth/transfer.tsv"),
)
REWRITES = Path("eval/v02/design/rewrites")
LOCK = Path("eval/v04/dialogue/retrieval-lock.json")
UNSCOPED = Scope(apps=[], channels=[], unresolved=[], excluded_pins=[])
BROAD = (
    "What does the player lose by undoing a mistake?",
    "Can players see what the next reward costs before committing?",
    "How can a waiting player still make a meaningful decision?",
    "Which hints help a player recognize a legal move?",
    "What happens when a player returns after a long absence?",
    "When should the timer pause during a difficult action?",
)


def digest(data):
    return sha256(data).hexdigest()


def registration():
    """Bind the held-out comparison to a planner and ranking policy before seeing the keys."""
    files = [
        Path("scripts/studio/v4_dialogue_retrieval.py"),
        *(
            Path("src/funatlas/studio") / f"{module}.py"
            for module in (
                "design_context",
                "design_evidence",
                "design_search",
                "examples",
                "lookup",
                "retrieval",
                "names",
                "revision_types",
            )
        ),
    ]
    components = (
        legacy.generate,
        legacy.encode,
        legacy.Request,
        legacy.Prior,
        legacy.Plan,
        genre_of,
        current.ResearchPlan,
        current.previous_keys,
        current.planner_input,
        current.plan_turn,
        current.research,
    )
    return {
        "protocol": "funatlas-retrieval-2.1",
        "supersedes": "c4ca62f98b31b3ba727d001b7f514183e084bc2642bb60b0104dcaef1bfcc5ce",
        "genres": list(GENRES),
        "primary": "Number of questions whose designated note appears among the first five candidates, scoped against legacy.",
        "secondary": "Top one and ten hits, reciprocal rank through ten, paired changes, title and source diversity, group coverage, scope violations and hits by target genre.",
        "development": {str(f): digest(f.read_bytes()) for f in DEVELOPMENT},
        "files": {str(f): digest(f.read_bytes()) for f in files},
        "components": {c.__name__: digest(inspect.getsource(c).encode()) for c in components},
        "planner": digest(current.PLAN.encode()),
        "repair": digest((legacy.RETRY + current.PLAN_REPAIR).encode()),
    }


def cached_phrases(path, row, revision):
    if path.stem == "transfer":
        return []
    cache = REWRITES / (path.stem + "-" + row["id"] + ".json")
    record = json.loads(cache.read_bytes())
    verify(record["source"] == revision, "Incorrect development set")
    verify(record["planner"] == digest(legacy.PLAN.encode()), "Changed legacy planner")
    verify_receipts(record["receipts"])
    return record["searches"]


def load_cases(path, holdout):
    with path.open(encoding="utf-8") as file:
        cases = list(csv.DictReader(file, delimiter="\t"))
    if holdout:
        verify(bool(cases), "No held-out questions")
        verify(set(cases[0]) == {"id", "key", "history", "question"}, "Wrong holdout schema")
        for name in ("id", "key"):
            verify(len({r[name] for r in cases}) == len(cases), f"Repeated holdout {name}")
    return cases


def prepare(request, plans, model):
    """The plan cache sees a public brief and question. Never pass the gold key."""
    data, _ = current.planner_input(request, [])
    text = legacy.encode(data)
    body = payload(current.PLAN, text, output="json_object", limit=650)
    identifier = request_digest(body)
    if identifier not in plans:
        if not model:
            raise ValueError("No cached planner receipt. Use --live to make a metered call.")
        receipts = []
        result, _ = current.plan_turn(model, receipts, request, [])
        plans[identifier] = {
            "plan": result.model_dump(),
            "receipts": [r.model_dump() for r in receipts],
        }
    stored = plans[identifier]
    verify_receipts(stored["receipts"])
    for index, receipt in enumerate(stored["receipts"]):
        prompt = current.PLAN + (legacy.RETRY + current.PLAN_REPAIR if index else "")
        expected = payload(prompt, text, output="json_object", limit=650)
        verify(
            index < 2
            and receipt["stage"] == "understand"
            and receipt["input_sha256"] == request_digest(expected),
            "Planner receipt mismatch",
        )
    plan = current.ResearchPlan.model_validate(stored["plan"], context=data)
    return identifier, plan


def compare(lib, request, phrases, plan):
    query, prior = request.question, request.brief
    baseline = (
        contextual_sources(lib, query, prior, phrases)[1]
        if phrases
        else sources(lib, Search(query=query, limit=10))
    )
    direct = retrieve(lib, query, prior, [], [], UNSCOPED)
    expanded = retrieve(lib, query, prior, phrases, [], UNSCOPED) if phrases else direct
    base = direct.rankings[0]
    question_only = base.vector
    if prior:
        with lib.read() as conn:
            question_only = rank(conn, lib, query, mode="vector", study=False).vector
    methods = {
        "question_vector": question_only[:10],
        "context_lexical": base.lexical[:10],
        "context_vector": base.vector[:10],
        "legacy": [e.key for e in baseline],
        "without_expansions": [e.key for e in direct.candidates(lib)],
        "without_diversity": [e.key for e in expanded.candidates(lib, diverse=False)],
        "combined": [e.key for e in expanded.candidates(lib)],
    }
    scope = None
    if plan:
        scoped = current.research(lib, request, plan, [], 1)
        scope = scoped.scope
        unbalanced = scoped
        if scope.balanced:
            unbalanced = retrieve(
                lib, query, prior, phrases, [], scope.model_copy(update={"balanced": False})
            )
        methods["without_genre_balance"] = [e.key for e in unbalanced.candidates(lib)]
        methods["scoped"] = [e.key for e in scoped.candidates(lib)]
    return methods, scope


def broad_coverage(lib):
    """Count representation for explicit cross-genre requests, without a model or answer key."""
    comparison = []
    for question in BROAD:
        row = {"question": question}
        for balanced, method in [(False, "unbalanced"), (True, "balanced")]:
            scope = UNSCOPED.model_copy(update={"balanced": balanced})
            pool = retrieve(lib, question, "", [], [], scope)
            records = pool.candidates(lib)
            row[method] = {
                "keys": [e.key for e in records],
                "groups10": dict(Counter(lib.pack.genres[e.app] for e in records)),
                "distinct5": len({lib.pack.genres[e.app] for e in records[:5]}),
            }
        comparison.append(row)
    return comparison


def boundaries(pack, rows):
    """Inspect the final scoped candidates only. Other arms intentionally omit constraints."""
    counts = Counter(checked=0, violations=0)
    for row in rows:
        scope = Scope.model_validate(row["scope"])
        returned = row["rankings"]["scoped"]
        allowed = set(scope.genres)
        present = {pack.genres[pack.apps[k]] for k in returned}
        counts["requested_groups"] += len(allowed)
        counts["covered_groups10"] += len(allowed & present)
        target_genre = pack.genres[pack.apps[row["target"]]]
        counts["target_genre_excluded"] += bool(allowed and target_genre not in allowed)
        for k in returned:
            counts["checked"] += 1
            app = pack.apps[k]
            counts["violations"] += bool(
                (allowed and pack.genres[app] not in allowed)
                or (scope.apps and app not in scope.apps)
                or (scope.channels and channel_of(pack, k) not in scope.channels)
                or (scope.unresolved and not scope.apps)
                or scope.conflict
            )
    return dict(counts)


def summarize(pack, rows):
    by_track = {}
    for track in sorted({"all", *(r["track"] for r in rows)}):
        cases = [r for r in rows if track in ("all", r["track"])]
        summary = {}
        for method in cases[0]["rankings"]:
            counts = Counter()
            reciprocal = 0.0
            for case in cases:
                ranked = case["rankings"][method]
                verify(len(set(ranked)) == len(ranked) <= 10, "Duplicate or oversized ranking")
                first = ranked[:5]
                counts["games"] += len({pack.apps[k] for k in first})
                counts["channels"] += len({channel_of(pack, k) for k in first})
                counts["player"] += any(
                    channel_of(pack, k) in {"review", "discussion"} for k in first
                )
                counts["stances"] += {"negative", "positive"} <= {stance(pack, k) for k in first}
                counts["repeated"] += len({document(pack, k) for k in first}) != len(first)
                counts["repeated10"] += len({document(pack, k) for k in ranked}) != len(ranked)
                target = case["target"]
                position = ranked.index(target) + 1 if target in ranked else 11
                if pack.genres:
                    genre = pack.genres[pack.apps[target]]
                    counts["genres"] += len({pack.genres[pack.apps[k]] for k in first})
                    counts[genre, "total"] += 1
                    counts[genre, "hit5"] += position <= 5
                reciprocal += 1 / position if position <= 10 else 0
                for limit in (1, 5, 10):
                    counts[limit] += position <= limit
                old = target in case["rankings"]["legacy"][:5]
                counts["gains"] += not old and position <= 5
                counts["losses"] += old and position > 5
            n = len(cases)
            summary[method] = {
                "n": n,
                "hit1": counts[1],
                "hit5": counts[5],
                "hit10": counts[10],
                "mrr10": round(reciprocal / n, 4),
                "gained_vs_legacy5": counts["gains"],
                "lost_vs_legacy5": counts["losses"],
                "mean_games5": round(counts["games"] / n, 3),
                "mean_channels5": round(counts["channels"] / n, 3),
                "with_player_account5": counts["player"],
                "with_both_stances5": counts["stances"],
                "with_shared_document5": counts["repeated"],
                "with_shared_document10": counts["repeated10"],
            }
            if pack.genres:
                summary[method].update(
                    mean_genres5=round(counts["genres"] / n, 3),
                    by_genre={
                        g: {"n": counts[g, "total"], "hit5": counts[g, "hit5"]} for g in GENRES
                    },
                )
        by_track[track] = summary
    return by_track


def measure(lib, *, holdout=None, cache=None, model=None):
    verify(lib.encoder is not None, "The comparison requires an installed vector edition")
    verify(lib.reviews is None, "Run without private project feedback")
    plans = json.loads(cache.read_bytes()) if cache and cache.is_file() else {}
    rows = []
    revisions = {}
    for path in (holdout,) if holdout else DEVELOPMENT:
        revision = digest(path.read_bytes())
        track = "holdout" if holdout else path.stem
        revisions[track] = revision
        for i, case in enumerate(load_cases(path, holdout)):
            verify(
                case["key"] in lib.pack.notes or case["key"] in lib.pack.proposals,
                "Missing evaluation source",
            )
            request = legacy.Request(
                question=case.get("query") or case["question"], brief=case.get("history", "")
            )
            plan, planner = None, None
            if holdout:
                planner, plan = prepare(request, plans, model)
                if model:
                    cache.parent.mkdir(parents=True, exist_ok=True)
                    temp = cache.with_suffix(".json.tmp")
                    temp.write_text(json.dumps(plans, indent=2) + "\n")
                    temp.replace(cache)
                phrases = plan.searches
            else:
                phrases = cached_phrases(path, case, revision)
            rankings, scope = compare(lib, request, phrases, plan)
            rows.append(
                {
                    "track": track,
                    "id": case.get("id", f"t{i + 1:02d}"),
                    "target": case["key"],
                    "planner": planner,
                    **({"scope": scope.model_dump()} if scope else {}),
                    "rankings": rankings,
                }
            )
    if holdout:
        verify(len(rows) == len(plans), "Repeated request or unused planner receipt")
    return {
        "edition": lib.edition,
        "sources": revisions,
        "summary": summarize(lib.pack, rows),
        **({"scope": boundaries(lib.pack, rows), "broad": broad_coverage(lib)} if holdout else {}),
        "rows": rows,
    }


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "--registration",
        action="store_true",
        help="Export the retrieval protocol and code fingerprints",
    )
    cli.add_argument("--v03", action="store_true", help="Use the archived development edition")
    cli.add_argument("--out", required=True, type=Path)
    cli.add_argument("--holdout", type=Path, help="Independent public synthetic questions")
    cli.add_argument("--expected", help="SHA-256 of the sealed holdout file")
    cli.add_argument("--cache", type=Path, help="Public plan receipt file for this holdout")
    cli.add_argument("--live", action="store_true", help="Meter missing holdout plans")
    args = cli.parse_args()
    if args.registration:
        if any((args.v03, args.live, args.holdout, args.cache, args.expected)):
            cli.error("Registration needs only an output path")
        with args.out.open("x") as out:
            json.dump(registration(), out, indent=2)
            out.write("\n")
        return
    if args.holdout:
        if not args.cache or args.v03 or digest(args.holdout.read_bytes()) != args.expected:
            cli.error("The holdout needs v0.4, a cache path and a matching --expected hash")
        verify(json.loads(LOCK.read_bytes()) == registration(), "Held-out ranking protocol changed")
    elif args.cache or args.live or args.expected:
        cli.error("Development questions already have fixed inputs")
    verify(not args.out.exists(), "Use a new output path")
    kwargs = {"current": True} if args.v03 else {"expanded": True}
    with open_library(Settings(), **kwargs) as lib, ExitStack() as stack:
        model = DesignModel(stack.enter_context(Flash())) if args.live else None
        report = measure(lib, holdout=args.holdout, cache=args.cache, model=model)
    with args.out.open("x") as out:
        json.dump(report, out, separators=(",", ":"))
        out.write("\n")
    print(json.dumps(report["summary"]["all"], indent=2))


if __name__ == "__main__":
    main()
