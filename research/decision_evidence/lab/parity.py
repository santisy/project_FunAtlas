"""Check local search against all frozen hybrid pools, plus the independent lexical option."""

from __future__ import annotations

from collections import Counter
from contextlib import closing
from statistics import median
from time import perf_counter

from ..author import TASKS
from ..common import WORK, check, digest, fingerprint, read, save
from ..transfer.final_scores import REPLAY
from ..transfer.full import ALL
from ..transfer.plan_search import POOLS
from .library import INDEX, PLAYERS, WIKI, Inspect, Released, Search


def run(hybrid):
    clock = perf_counter()
    pool, tasks, replay = read(POOLS), read(TASKS), read(REPLAY)["discovery"]
    method = "hybrid" if hybrid else "lexical"
    with closing(Released(hybrid=hybrid)) as lib:
        print(method, "startup", round(perf_counter() - clock, 3), flush=True)
        check(lib.docs == read(ALL), "Wrong dataset")
        allowed = lib.available()
        check(lib.more.keys() <= allowed, "Ineligible addition")
        for k in sorted(allowed):
            record = lib.open(Inspect(key=k), allowed)
            check(
                record.source.key == k and record.statement == lib.docs[k]["text"], "Record drift"
            )
        times = []
        counter = Counter()
        outputs = {}
        for q, expected in pool.items():
            query = tasks[q]["question"]
            if hybrid:
                raw = lib.candidates(query, (), 16)
                check(raw == expected["literal"], "Ranks changed")
            t = perf_counter()
            result = lib.search(Search(question=query, limit=16), allowed)
            times.append((perf_counter() - t) * 1000)
            keys = [c.source.key for c in result.candidates]
            check(all(k in allowed for k in keys), "Unscreened output")
            outputs[q] = keys
            base = [k for k in expected["literal"] if k in allowed]
            if hybrid:
                check(keys == base, "Order changed on adjustment")
            counter["same_first"] += bool(keys and keys[:1] == base[:1])
            counter["shared_candidates"] += len(set(keys).intersection(base))
            row = replay[q]["routes"]["review_literal"]
            if row["grade"] == "DD":
                counter["target_in_16"] += int(row["key"] in keys)
                counter["targets"] += 1
            counter["queries"] += 1
            counter["empty"] += not keys
        info = dict(
            mode=method,
            opened=len(allowed),
            by_role=dict(Counter(lib.docs[k]["role"] for k in allowed)),
            index_size=len(lib.keys),
            context=len(lib.more),
            output_digest=digest(outputs),
            counts=dict(counter),
        )
        if hybrid:
            info["features"] = {f.name: fingerprint(f) for f in (INDEX, PLAYERS, WIKI)}
        print(info, flush=True)
        print(
            "Latency p50 / p95 ms",
            round(median(times), 2),
            round(sorted(times)[int(0.95 * len(times))], 2),
        )
        save(WORK / "lab" / ("verified-" + method + ".json"), info)


if __name__ == "__main__":
    run(False)
    run(True)
