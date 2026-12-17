"""Enumerate policy behavior and independently certify every returned bound and example."""

from collections import Counter
from hashlib import sha256
from pathlib import Path
from time import perf_counter

from funatlas.studio.bounded_choice import bounded
from research.maker_workflows.architecture.common import check, digest, fingerprint, raw, save

from .enumerate_policies import certify, enumerate_actions, mixed, small

DEST = Path(".cache/work/decisions")
HERE = Path(__file__).parent


def trial(cases, name, horizons):
    evidence = sha256(b"memory-controllers/1\n")
    counters = Counter()
    for i, study in enumerate(cases, 1):
        previous = (0, 0)
        counters["trees"] += len(study.scenarios)
        counters["cases"] += 1
        evidence.update(raw(study.model_dump()) + b"\n")
        for k in horizons:
            goal, leaves = enumerate_actions(study, k, limit=5_000_000)
            result = bounded(study, k)
            complete = certify(study, result, goal)
            check(complete, "Small trial should close")
            check(
                all(x >= y for x, y in zip(goal, previous, strict=True)),
                "Recall made control worse",
            )
            previous = goal
            if k == horizons[-1]:
                check(
                    goal == (result.full_history.lower, result.full_history.upper),
                    "Full recall mismatch",
                )
            counters["problems"] += 1
            counters["policies"] += leaves
            counters["examples"] += int(result.example is not None)
            counters["definite_gap"] += int(result.cost_of_forgetting.lower > 0)
            counters["unknown"] += int(goal[0] < goal[1])
            if k == 0:
                brief = bounded(study, k, budget=1)
                counters["limited"] += 1
                counters["open"] += int(not certify(study, brief, goal))
                check(
                    brief.restricted.lower <= goal[0] and goal[1] <= brief.restricted.upper,
                    "Limit error",
                )
            evidence.update(raw([k, goal, leaves, result.model_dump()]) + b"\n")
        if i % 1000 == 0:
            print(name, i, flush=True)
    out = dict(name=name, horizons=horizons, results=dict(counters), proof=evidence.hexdigest())
    print(out, flush=True)
    save(DEST / (name + ".json"), out)
    return out


def main():
    start = perf_counter()
    versions = [
        Path("src/funatlas/studio") / f"{k}.py"
        for k in ["bounded_choice", "choice_tree", "choice_audit"]
    ]
    versions.extend(HERE / p for p in ("enumerate_policies.py", "validate_memory.py"))
    pin = {p.name: fingerprint(p) for p in versions}
    all_pairs = trial(small(), "binary", [0, 1, 2])
    random = trial(mixed(3000), "mixed", [0, 1, 2, 3, 4])
    data = dict(binary=all_pairs, mixed=random, files=pin)
    save(DEST / "checked.json", data)
    print("Verified", digest(data), round(perf_counter() - start, 2), flush=True)


if __name__ == "__main__":
    main()
