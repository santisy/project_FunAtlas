"""Record reused and separate call counts. Never attribute shared cache discounts to a winner."""

from collections import Counter
from statistics import median

from funatlas.studio.billing import SCALE, peak_units

from .accounting import CAP, audit
from .common import check, digest, read, save
from .observations import DEST, groups, validate
from .requests import FAMILIES, HOME
from .roles import tables


def quantities(values):
    ordered = sorted(values)
    n = len(values)
    if not n:
        return {"n": 0}
    return dict(
        n=n,
        mean=round(sum(values) / n, 3),
        median=round(median(values), 3),
        p95=round(ordered[(95 * n - 1) // 100], 3),
        maximum=ordered[-1],
    )


def bill(db, keys):
    used = [db[k] for k in keys]
    return dict(
        calls=len(used),
        unique=len(set(keys)),
        input=sum(r[5] for r in used),
        cached=sum(r[6] for r in used),
        generated=sum(r[7] for r in used),
        charged=sum(r[8] for r in used),
        uncached=sum(peak_units(r[5], 0, r[7]) for r in used),
        provider_ms=quantities([r[9] for r in used]),
        finish=dict(Counter(r[4] for r in used)),
    )


def analyze(tasks, sources, ms, receipts):
    db = {r[1]: r for r in receipts}
    check(len(db) == len(receipts), "Ledger key reused")
    charges = {}
    consumed = set()
    for label, ids in dict(all=list(tasks), **groups(tasks)).items():
        zones = {}
        for a in "ABCD":
            errors, hops, strategies = Counter(), Counter(), Counter()
            ids_used = []
            latency, tokens, candidates = [], [], []
            sides, visited = [], []
            for q in ids:
                s = sources.get(q)
                if not s:
                    errors["missing_prompt"] += 1
                    continue
                if "failed" in s:
                    errors["opening"] += 1
                    continue
                choice = s["arms"][a]
                add = choice["additional"]
                ids_here = [s["inspection"]]
                if choice["selection"] is not None:
                    ids_here.append(choice["selection"])
                ids_used.extend(ids_here)
                latency.append(sum(db[k][9] for k in ids_here))
                tokens.append(sum(db[k][5] for k in ids_here))
                candidates.append(len(s["first"]) + len(add["keys"]))
                visited.append(len(add["visited"]))
                sides.append(len(add["hints"]))
                errors.update(choice["failed"])
                hops.update([s["read"]["status"]])
                strategies.update([s["plan"]["mode"]])
            consumed.update(ids_used)
            zones[a] = dict(
                denominator=len(ids),
                counts=bill(db, ids_used),
                server_sum_ms=quantities(latency),
                tokens=quantities(tokens),
                eligible_windows=quantities(candidates),
                pages=quantities(visited),
                hints=quantities(sides),
                first_reads=hops,
                strategies=strategies,
                errors=errors,
                open_ms=quantities([ms[q]["first"] for q in ids if "first" in ms.get(q, {})]),
                extra_ms=quantities([ms[q][a] for q in ids if a in ms.get(q, {})]),
            )
        charges[label] = zones
    values = list(sorted(consumed))
    all_cost = bill(db, list(sorted(db)))
    check(all_cost["charged"] <= CAP, "Over budget")
    return dict(
        arms=charges,
        used=bill(db, values),
        other=bill(db, sorted(set(db) - consumed)),
        study=all_cost,
        scale=SCALE,
        limit=CAP,
        receipts=digest(receipts),
        signatures=digest(values),
    )


def report():
    validate()
    tasks, sources = tables()
    timing = {k: t for f in FAMILIES for k, t in read(HOME / f / "result/ms.json").items()}
    payload = analyze(tasks, sources, timing, audit())
    save(DEST / "resources.json", payload)
    print("Ledger", payload["study"]["calls"], payload["study"]["charged"] / SCALE)
    for arm, r in payload["arms"]["all"].items():
        print(arm, r["counts"]["uncached"] / SCALE, r["server_sum_ms"], r["errors"])


if __name__ == "__main__":
    report()
