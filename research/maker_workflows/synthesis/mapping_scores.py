"""Portable source-level and answer-level checks for a fixed eight-record budget."""

import hashlib
import json
from collections import Counter
from statistics import median


def digest(obj):
    raw = json.dumps(
        obj, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(",", ":")
    ).encode()
    return hashlib.sha256(raw).hexdigest()


def timing(items):
    values = sorted(items)
    return dict(
        median=round(median(values), 3),
        p95=values[(95 * len(values) - 1) // 100],
        count=len(values),
    )


def threshold(audit, overall, metric):
    def adjust(names):
        return audit.holm({k: overall["paired"][k][metric]["p"] for k in names})

    adjusted = adjust(["AM", "QM"])
    counts = overall["counts"]
    cleared = {}
    for k, v in adjusted.items():
        delta = counts["M"][metric] - counts[k[0]][metric]
        safe = metric != "complete" or counts["M"]["flag"] <= counts[k[0]]["flag"]
        cleared[k] = v < 0.05 and delta >= 12 and safe
    return dict(holm=adjusted, passed=cleared, gate=all(cleared.values()))


def audit_sources(audit, evidence, pool, study):
    check = audit.check
    tasks = study["cases"]
    raw = study["source"]
    lock = study["questions"]
    check(len(tasks) == 96 and tasks.keys() == raw.keys(), "Request set")
    check(lock["criteria"] == digest(tasks), "Changed control targets")
    check(
        lock["questions"]
        == digest(
            {
                q: {x: v for x, v in t.items() if x not in ("criterion", "keys")}
                for q, t in tasks.items()
            }
        ),
        "Unblinded request",
    )
    check(study["lock"]["needs"] == digest(study["plans"]), "Plans changed")
    check(
        study["validated"]["rows"] == digest(raw)
        and study["validated"]["edition"] == evidence["edition"],
        "Unverified study",
    )
    check(
        study["validated"]["verified"] == 3 * sum(bool(t["question"]) for t in tasks.values()),
        "Missing replay",
    )
    check(
        Counter(t["genre"] for t in tasks.values())
        == Counter(dict.fromkeys({t["genre"] for t in tasks.values()}, 16)),
        "Genre imbalance",
    )
    arms = "ABQSFMTL"
    grades = {a: {} for a in arms}
    seen = set()
    lengths = {a: [] for a in arms}
    excluded = {note["document"] for note in evidence["notes"].values()}
    excluded.update(
        pool["notes"][k]["document"]
        for entries in pool["nominations"]["items"].values()
        for k in entries
    )
    for q, t in tasks.items():
        target = t["keys"]
        check(len(target) == (2 if t["question"] else 0), "Expected two records")
        for key in target:
            item = pool["notes"][key]
            check(
                item["genre"] == t["genre"] and item["document"] not in excluded | seen,
                "Used a previously selected document",
            )
            seen.add(item["document"])
        check(set(raw[q]) == set(arms), "Methods changed")
        if t["question"]:
            spec = study["plans"][q]
            check(
                len(set(spec["needs"])) == 2
                and len(set(spec["parts"])) == 2
                and all(p in t["question"] for p in spec["parts"]),
                "Invalid decomposition",
            )
        for arm, page in raw[q].items():
            keys = page["keys"]
            records = [pool["notes"][k] for k in keys]
            check(
                len(keys) <= 8
                and len({r["document"] for r in records}) == len(keys)
                and all(r["genre"] == t["genre"] for r in records),
                "Excess or repeated source",
            )
            check(
                type(page["failed"]) is bool and not (page["failed"] and keys), "Failure handling"
            )
            hits = set(keys) & set(target)
            grades[arm][q] = dict(
                any=bool(hits),
                both=len(hits) == 2,
                two_by_four=len(set(target) & set(keys[:4])) == 2,
                first=bool(target) and target[0] in keys,
                second=bool(target) and target[1] in keys,
                failed=page["failed"],
            )
            lengths[arm].append(sum(len(r["statement"]) + len(r["game"]) for r in records))
    results = audit.report(
        tasks,
        grades,
        ["AM", "QM", "SM", "TM", "BM", "FM", "LM", "AB", "AF", "AQ", "AT", "AS", "QS"],
    )
    stats = threshold(audit, results["overall"], "both")
    stats["split_alternatives"] = audit.holm(
        {s: results["overall"]["paired"][s]["both"]["p"] for s in ("SM", "TM")}
    )
    stats["characters"] = {k: sum(v) for k, v in lengths.items()}
    stats["latency"] = {a: timing([r[a] for r in study["timing"].values()]) for a in "AQM"}
    return dict(tables=results, decision=stats)


def audit_answers(audit, pool, study):
    checks = audit.check
    tasks, ratings = study["cases"], study["grades"]
    checks(set(ratings) == set(study["answers"]) == set("AQM"), "Unexpected arms")
    result = {}
    for a, rows in study["answers"].items():
        counts = {}
        for q, entry in rows.items():
            assessed = ratings[a][q]
            keys = entry["keys"]
            expected = study["source"][q][a]["keys"]
            checks(
                len(set(keys)) == len(keys) <= 2 and set(keys) <= set(expected), "Invalid citation"
            )
            checks(study["verified"][a][q] == keys, "Citation replay mismatch")
            observations = [
                {k: pool["notes"][row][k] for k in ("game", "statement")} for row in keys
            ]
            visible = entry["answer"]
            checks(
                (not visible and not observations)
                or (observations and visible and visible["observations"] == observations),
                "Unattributed reply",
            )
            targets = tasks[q]["keys"]
            score = audit.scored(assessed)
            checks(
                observations or not (score["complete"] or score["useful"] or score["flag"]),
                "Grade without response",
            )
            checks(
                len(keys) == 2 or not score["complete"], "Insufficient sources for complete claim"
            )
            hits = len(set(keys).intersection(targets))
            counts[q] = dict(
                any=bool(hits), both=hits == 2, strict=score["complete"] and hits == 2, **score
            )
        result[a] = counts
    tables = audit.report(tasks, result, ["AM", "QM", "AQ"])
    return dict(
        tables=tables,
        decision={
            metric: threshold(audit, tables["overall"], metric) for metric in ("both", "complete")
        },
    )


def earlier(audit, evidence, pool, census, single, natural):
    source = evidence["ranking"]["control"]
    checks = audit.check
    data = {}
    for a in "ABFLK":
        data[a] = {}
        for q, row in source.items():
            keys = single[q] if a == "F" else row[a][:8]
            checks(len(keys) == 8 and all(k in pool["notes"] for k in keys), "Wrong controls")
            data[a][q] = {"top" + str(cut): row["target"] in keys[:cut] for cut in (1, 2, 4, 8)}
    lone = audit.report(evidence["tasks"]["control"], data, ["AF", "BF", "FK"])
    request = {
        q: t for q, t in evidence["tasks"]["makers"].items() if t["kind"] in ("personal", "compare")
    }
    scores = {}
    for a in "PQFM":
        scores[a] = {}
        for q, t in request.items():
            keys = pool["members"][a][q] if a in "PQ" else natural[q][a]
            checks(
                len(keys) == len(set(keys)) == 32
                and all(pool["notes"][k]["genre"] == t["genre"] for k in keys),
                "Natural panel",
            )
            item = census["cases"][q]
            scores[a][q] = dict(
                partial=bool(set(keys) & set(item["partial"])),
                side=bool(set(keys) & set(item["direct"])),
                all=any(set(group) <= set(keys) for group in item["sets"]),
            )
    return dict(control=lone, natural=audit.report(request, scores, ["PF", "PM", "QM"]))
