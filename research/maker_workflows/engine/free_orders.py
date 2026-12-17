"""Follow the incumbent's original and discarded searches for all free questions."""

import argparse
from collections import Counter

from funatlas.studio import snapshot
from funatlas.studio.design_evidence import Scope, retrieve, select
from funatlas.studio.revision_types import ReviewState

from . import agent_cases, orders
from .bench import ROOT, read
from .grades import fp, require
from .replication import save
from .vectors import temporary

PATH = ROOT / "free-orders.json"


def windows():
    """Recover both actual inputs, even if the answer returned used only one."""
    labs = {name: read(ROOT / name / "results.json") for name in ("confirm", "replicate", "bridge")}
    original = read(ROOT / "planning/results.json")
    exposure = read(ROOT / "exposure/lists.json")
    for q, task in agent_cases.cases().items():
        if task["stratum"] != "free":
            continue
        name = task["study"]
        answer = labs[name][q]["published"]["turns"][0]["result"]
        first = original[f"{name}/{q}/published"]
        second = answer.get("source_review")
        if second:
            attempts = [
                (second["original_scope"], second["original_searches"], second["original_keys"]),
                (second["next_scope"], [second["query"]], second["next_keys"]),
            ]
            final = {"still_missing": 0, "new_citation": 1}[second["outcome"]]
        else:
            attempts = [(answer["grounding"]["scope"], answer["searches"], answer["retrieved"])]
            final = 0
        scope = Scope(
            apps=[],
            channels=["discussion", "review"],
            unresolved=[],
            excluded_pins=[],
            genres=[task["genre"]],
        )
        require(
            all(Scope.model_validate(s) == scope for s, _, _ in attempts),
            "Unexpected search scope",
        )
        require(
            first["searches"] == attempts[0][1] and first["keys"] == attempts[0][2][:8],
            "First search drift",
        )
        require(attempts[0][1][0] == task["question"], "Changed question")
        require(
            attempts[final][1] == answer["searches"]
            and attempts[final][2] == answer["retrieved"] == exposure[q]["windows"]["hosted"],
            "Final writer mismatch",
        )
        require(
            [r["key"] for r in answer["references"]] == exposure[q]["cited"]["hosted"],
            "Citation drift",
        )
        yield q, scope, attempts, final


def rebuild():
    data = {}
    with temporary() as lib:
        for q, scope, inputs, _final in windows():
            data[q] = []
            for _, phrases, keys in inputs:
                pool = retrieve(lib, phrases[0], "", phrases[1:], [], scope, ReviewState())
                require(not pool.pins and pool.phrases == phrases, "Changed retrieval")
                require([r.key for r in pool.candidates(lib)] == keys, "Candidate mismatch")
                data[q].append(
                    [
                        dict(
                            phrase=phrase,
                            text=r.lexical,
                            vector=r.vector,
                            cosine=[r.cosine[k] for k in r.vector],
                        )
                        for phrase, r in zip(phrases, pool.rankings, strict=True)
                    ]
                )
    return data


def place(seq, key):
    return seq.index(key) + 1 if key in seq else None


def priority(pack, weights, key, earlier):
    """Recompute the rule for one player statement at a given slot, without the runtime counters."""
    note = pack.notes[key]
    same_game = sum(pack.apps[k] == pack.apps[key] for k in earlier)
    previous = [pack.notes[k] for k in earlier]
    same_document = sum(n.digest == note.digest for n in previous)
    same_kind = sum(n.kind == note.kind for n in previous)
    stance = note.experience.stance if note.experience else None
    repetitions = 0
    if stance in ("positive", "negative"):
        repetitions = sum(
            n.experience is not None and n.experience.stance == stance for n in previous
        )
    factor = 1 + 0.25 * same_game + 0.2 * same_document + 0.1 * same_kind
    view = 1 + 0.15 * repetitions
    return dict(
        key=key,
        kind=note.kind,
        stance=stance,
        same_game=same_game,
        same_document=same_document,
        same_kind=same_kind,
        repetitions=repetitions,
        base=weights[key],
        factor=factor,
        view=view,
        priority=weights[key] / factor / view,
    )


def replay_diversity(pack, weights, chosen):
    remaining = set(weights)
    for step, next_key in enumerate(chosen):
        scores = {key: priority(pack, weights, key, chosen[:step]) for key in remaining}
        best = min(scores, key=lambda key: (-scores[key]["priority"], key))
        require(next_key == best, "Changed diversity priority")
        remaining.remove(best)
    return scores


def trace(pack, scope, inputs, rows, accepted):
    _, phrases, keys = inputs
    require([r["phrase"] for r in rows] == phrases, "Changed search")
    require(all(len(row[c]) <= 40 for row in rows for c in ("text", "vector")), "Bad rank window")
    weights = orders.scores(dict(rows=rows, statements=[]))["weighted"]
    require(
        all(
            k in pack.notes
            and pack.genres[pack.apps[k]] in scope.genres
            and pack.sources[pack.notes[k].source].channel in scope.channels
            for k in weights
        ),
        "Escaped filter",
    )
    order = sorted(weights, key=lambda k: (-weights[k], k))
    # Only the first ten were shown. Continue exactly the same greedy rule
    # past the production cutoff for an explicitly hypothetical position.
    extended = select(pack, weights, [], len(order) if accepted else 10)
    chosen = extended[:10]
    require(chosen == keys and len(chosen) == 10, "Different input after diversity")
    last = replay_diversity(pack, weights, chosen)
    return dict(
        last=last[chosen[-1]],
        phrases=phrases,
        pool=len(order),
        records=[
            dict(
                key=k,
                text=[place(r["text"], k) for r in rows],
                vector=[place(r["vector"], k) for r in rows],
                value=weights.get(k),
                weighted=place(order, k),
                shown=place(chosen, k),
                extended=place(extended, k),
                remaining=last[k] if k in last and k not in chosen else None,
            )
            for k in accepted
        ],
    )


def verify(data, pack=None):
    pack = pack or snapshot.load().pack
    graded = read(ROOT / "exposure/score.json")["cases"]
    views = read(ROOT / "exposure/lists.json")
    reports = {}
    depth = {str(n): 0 for n in (8, 10, 12, 16, 24, 32, 40)}
    counts = Counter()
    for q, scope, inputs, final in windows():
        accepted = graded[q]["accepted"]
        require(
            accepted
            == sorted(k for k, v in graded[q]["grades"].items() if v == ["direct", "direct"]),
            "Changed direct votes",
        )
        turns = [
            trace(pack, scope, i, rows, accepted) for i, rows in zip(inputs, data[q], strict=True)
        ]
        counts.update(
            questions=1,
            attempts=len(turns),
            replayed_slots=10 * len(turns),
            phrases=sum(len(t["phrases"]) for t in turns),
            accepted_keys=len(accepted),
        )
        if not accepted:
            counts["unresolved"] += 1
            continue
        counts["resolved"] += 1
        for label, attempt in [("original", turns[0]), ("final", turns[final])]:
            records = attempt["records"]
            counts[label + "_in_pool"] += int(any(r["weighted"] for r in records))
            counts[label + "_in_top10"] += int(any((r["weighted"] or 11) <= 10 for r in records))
            counts[label + "_shown"] += int(any(r["shown"] for r in records))
        records = turns[final]["records"]
        for n in depth:
            depth[n] += int(any(r["extended"] and r["extended"] <= int(n) for r in records))
        offered = any(r["shown"] for r in records)
        cited = set(views[q]["cited"]["hosted"]).intersection(accepted)
        in_weighted = any((r["weighted"] or 11) <= 10 for r in records)
        if offered:
            counts["lifted"] += int(not in_weighted)
        if cited:
            issue = "cited"
        elif offered:
            issue = "unselected"
        elif in_weighted:
            issue = "diversity"
        elif any(r["weighted"] for r in records):
            issue = "weighted_cutoff"
        else:
            issue = "outside_lists"
        counts[issue] += 1
        counts["extra_seen"] += int(
            not offered and any(r["shown"] for t in turns for r in t["records"])
        )
        require(
            graded[q]["fate"]["hosted"]
            == ("answered" if cited else "unselected" if offered else "outside_input"),
            "Mismatch with exposure audit",
        )
        reports[q] = dict(issue=issue, final=final, attempts=turns, cited=sorted(cited))
    require(counts["questions"] == 42 and len(data) == 42, "Changed population")
    return dict(counts=dict(counts), sha256=fp(data), cases=reports, depth=depth)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--rebuild", action="store_true")
    options = p.parse_args()
    rows = rebuild() if options.rebuild else read(PATH)
    report = verify(rows)
    if options.rebuild:
        save(PATH, rows)
    print(report["counts"], report["sha256"], report["depth"])
    for q, r in report["cases"].items():
        print(
            q,
            r["issue"],
            [
                [(k["weighted"], k["extended"], k["shown"]) for k in t["records"]]
                for t in r["attempts"]
            ],
        )
