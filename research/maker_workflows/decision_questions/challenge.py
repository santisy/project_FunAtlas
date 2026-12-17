"""A decision about game edits after diagnostic play traces of ambiguous builds."""

import argparse
from collections import Counter
from pathlib import Path
from statistics import mean

from funatlas.studio.design_probes import Request
from funatlas.studio.probe_choice import advise
from research.maker_workflows.architecture.common import (
    GENRES,
    check,
    digest,
    fingerprint,
    read,
    save,
)

from . import oracle, proof, worlds

HERE = Path("research/maker_workflows/decision_questions")
BASE = Path(".cache/work/decision_questions")
SEAL = BASE / "registration.json"
METHODS = ("adaptive", "static", "split", "cost", "identity")
CASES = 256


def settings():
    files = [
        HERE / k for k in ("challenge.py", "oracle.py", "proof.py", "worlds.py", "protocol.md")
    ]
    files.extend(HERE.parent / "maker_lab" / k for k in ("games.py", "criteria.py", "play.py"))
    files.extend(
        Path("src/funatlas/studio") / k
        for k in ("design_probes.py", "probe_choice.py", "probe_mcp.py")
    )
    return {str(p): fingerprint(p) for p in files}


def verify():
    stored = read(SEAL)
    check(stored == settings(), "Diagnostic changed")
    return digest(stored)


def evaluate(p):
    cost, calls = proof.replay(p)
    fixed = oracle.nonadaptive(p)
    prices = {
        "adaptive": cost,
        "static": fixed,
        **{name: oracle.by_elimination(p, name) for name in METHODS[2:]},
    }
    check((cost is None) == (fixed is None), "Static and adaptive disagree on existence")
    check(all(v is None or (cost is not None and cost <= v) for v in prices.values()), "Suboptimal")
    tested = advise(Request(plan=p.model_copy(update={"budget": 3})))
    check((tested.status in ("ready", "test")) == (cost is not None and cost <= 3), "Wrong cap")
    return dict(identity=p.identity, prices=prices, checks=calls, status=tested.status)


def run():
    seed = verify()
    for genre in GENRES:
        rows = []
        for i in range(CASES):
            w = worlds.setup(seed, genre, i)
            rows.append(
                {
                    cond: evaluate(worlds.plan(w, lossy=(cond == "missing")))
                    for cond in ("clean", "missing")
                }
            )
        save(BASE / (genre + ".json"), rows)
        print("Finished", genre, len(rows), digest(rows), flush=True)


def stats(rows):
    outcomes = Counter(row["status"] for row in rows)
    matches = {}
    for method in METHODS:
        costs = [(row["prices"]["adaptive"], row["prices"][method]) for row in rows]
        both = [(u, v) for u, v in costs if u is not None and v is not None]
        matches[method] = dict(
            within=sum(v is not None and v <= 3 for u, v in costs),
            both=len(both),
            average=mean(v for u, v in both) if both else None,
            adaptive_average=mean(u for u, v in both) if both else None,
            guaranteed=sum(v is not None for u, v in costs),
            cheaper_adaptive=sum(u < v for u, v in both),
        )
    return dict(
        n=len(rows),
        status=dict(outcomes),
        methods=matches,
        checks=sum(row["checks"] for row in rows),
    )


def report():
    seed = verify()
    groups = {g: read(BASE / (g + ".json")) for g in GENRES}
    check(all(len(t) == CASES for t in groups.values()), "Missing task")
    info = {}
    for condition in ("clean", "missing"):
        groups_by_genre = {
            g: stats([r[condition] for r in records]) for g, records in groups.items()
        }
        combined = stats([r[condition] for records in groups.values() for r in records])
        info[condition] = dict(by_genre=groups_by_genre, total=combined)
        print(condition, combined)
    result = dict(seed=seed, panels=info, digest=digest(groups))
    save(BASE / "replays.json", result)
    print("Replay", digest(result))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("seal", "run", "check", "report"))
    action = parser.parse_args().action
    if action == "seal":
        save(SEAL, settings())
        print(verify())
    elif action == "check":
        print(verify())
    elif action == "run":
        run()
        report()
    else:
        report()
