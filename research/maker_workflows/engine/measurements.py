"""Numerical checks for the engine report. No provider or database calls."""

from collections import Counter
from statistics import mean

from .bench import ROOT, read
from .grades import fp, require
from .load_test import percentile

HOSTED = ("original", "confirm", "replicate", "bridge")


def sessions(name, account):
    data = read(ROOT / name / "results.json")
    arms = {}
    for a in ("published", "candidate"):
        trials = [r[a] for r in data.values()]
        turns = [t for r in trials for t in r["turns"]]
        costs = [r["cost"] for r in trials]
        for q, d in data.items():
            row = d[a]
            require(
                read(ROOT / name / (q + "-" + a + ".json")) == row, "Trial differs from summary"
            )
            require(sum(len(t["digests"]) for t in row["turns"]) == row["calls"], "Dropped calls")
            folder = ROOT / "calls" / name / q
            tapes = []
            if "shared_calls" in row:
                tapes = sorted((folder / "plan").glob("*.json"))
                require(len(tapes) == row["shared_calls"], "Shared calls")
            tapes += sorted((folder / a).glob("*.json"))
            require(
                [read(f)["reply"]["input_sha256"] for f in tapes]
                == [s for t in row["turns"] for s in t["digests"]],
                "Different input digests",
            )
        arms[a] = dict(
            n=len(trials),
            turns=len(turns),
            calls=sum(r["calls"] for r in trials),
            units=sum(costs),
            mean_units=round(mean(costs)),
            errors=sum(bool(t["error"]) for t in turns),
            fallback=sum(bool((t["result"] or {}).get("format_fallback")) for t in turns),
            statuses=dict(Counter((t["result"] or {}).get("status", "missing") for t in turns)),
            model_ms_per_turn={
                str(p): percentile([t["model_ms"] for t in turns], p) for p in (0.5, 0.95)
            },
        )
    shared_calls = shared_units = 0
    for d in data.values():
        a, b = (d[k] for k in arms)
        if "shared_calls" in a:
            n = a["shared_calls"]
            require(
                n == b["shared_calls"]
                and a["shared_cost"] == b["shared_cost"]
                and a["turns"][0]["digests"][:n] == b["turns"][0]["digests"][:n],
                "Planner difference",
            )
            shared_calls += n
            shared_units += a["shared_cost"]
    units = sum(s["units"] for s in arms.values()) - shared_units
    calls = sum(s["calls"] for s in arms.values()) - shared_calls
    require(
        calls == account["calls"] and units == account["peak_units"],
        "Billing reconciliation failed",
    )
    return dict(
        arms=arms,
        shared_calls=shared_calls,
        shared_units=shared_units,
        charged_calls=calls,
        units=units,
    )


def pilot():
    stages = {}
    for n in ("components", "calibration", "literal", "writer-comparison", "split", "experiment"):
        raw = read(ROOT / (n + ".json"))
        if isinstance(raw, list):
            pairs = [(r["arm"], r) for r in raw]
        elif n == "writer-comparison":
            pairs = [(k, r) for item in raw.values() for k, r in item["arms"].items()]
        elif n in {"split", "experiment"}:
            pairs = [("turn", r) for item in raw.values() for r in item["outputs"]]
        else:
            pairs = [("trial", r) for r in raw.values()]
        stages[n] = {
            name: dict(
                n=sum(a == name for a, _ in pairs),
                missing=sum(a == name and not r.get("result") for a, r in pairs),
            )
            for name in sorted({a for a, _ in pairs})
        }
    return stages


def controls():
    groups = read(ROOT / "local/controls.json")
    groups["vectors"] = read(ROOT / "vectors-local.json")
    return {
        a: {
            prefix: {
                str(c): sum(
                    v["target"] in v["keys"][:c] for q, v in values.items() if q.startswith(prefix)
                )
                for c in (1, 3, 8)
            }
            for prefix in ("d", "r")
        }
        for a, values in groups.items()
    }


def screens():
    old = read(ROOT / "screen.json")
    new = read(ROOT / "screen-pages.json")
    ranks = {}
    additions = []
    for q, v in new.items():
        for a, keys in v["windows"].items():
            if a != "page-reader":
                require(keys == old[q]["windows"][a], "Changed screening order")
            slot = next((i for i, k in enumerate(keys, 1) if k in v["labels"]), None)
            require(slot == v["positive"][a], "Support position")
            ranks.setdefault(a, []).append(slot)
        additions.append(len(set(v["windows"]["page-reader"]) - set(v["windows"]["hybrid-reader"])))
    return dict(
        n=len(new),
        labeled=sum(bool(v["labels"]) for v in new.values()),
        labels=sum(len(v["labels"]) for v in new.values()),
        hits={
            a: {str(c): sum(0 < (x or 999) <= c for x in ranks) for c in (10, 24, 48)}
            for a, ranks in ranks.items()
        },
        additional=sum(additions),
        affected=sum(n > 0 for n in additions),
    )


def rank_audit(name):
    results = read(ROOT / name / "retrieval.json")
    for method, scores in results["summary"].items():
        ranks = []
        for row in results["cases"].values():
            target = row["target"]
            options = row["candidates"][method]
            position = options.index(target) + 1 if target in options else None
            require(position == row["ranks"][method], "Changed rank")
            ranks.append(position)
        require(
            scores["hits"]
            == {k: sum(0 < (r or 999) <= int(k) for r in ranks) for k in scores["hits"]},
            "Changed count",
        )
        require(scores["mrr"] == mean(1 / x if x else 0.0 for x in ranks), "Changed MRR")
    return results["summary"]


def traffic(name):
    data = read(ROOT / (name + ".json"))
    require(data["corpus"] == fp(read(ROOT / "agent/results.json")), "Reference changed")
    for b in data["blocks"]:
        rows = b.pop("rows")
        require(
            len(rows) == b["attempts"] == 264
            and not b["errors"]
            and all("error" not in r for r in rows),
            "Incomplete pressure test",
        )
        require(sum(r["records"] for r in rows) == b["records"], "Inspection count")
        for a, cols in b["latency_ms"].items():
            subset = [r for r in rows if r["arm"] == a]
            require(
                Counter(r["q"] for r in subset)
                == {q: 2 for q in read(ROOT / "agent/results.json")},
                "Missing repeats",
            )
            for field, stats in cols.items():
                for p, value in stats.items():
                    require(
                        percentile([r[field] for r in subset], float(p)) == value,
                        "Latency calculation differs",
                    )
    return data
