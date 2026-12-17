"""Recompute question-level results from released counts and grades using only the standard library."""

import hashlib
import json
import math
import sys
from collections import Counter
from pathlib import Path


def check(ok, message):
    if not ok:
        raise ValueError(message)


def load(path):
    return json.loads(path.read_bytes())


def diff(earlier, later):
    """Two-sided exact sign probability on discordant pairs, counting a question once."""
    check(earlier.keys() == later.keys(), "Unpaired keys")
    wins = sorted(q for q in earlier if later[q] and not earlier[q])
    losses = sorted(q for q in earlier if earlier[q] and not later[q])
    n = len(wins) + len(losses)
    tail = sum(math.comb(n, k) for k in range(min(len(wins), len(losses)) + 1))
    return dict(wins=wins, losses=losses, p=min(1.0, 2 * tail / 2**n))


def holm(raw):
    ordered = sorted(raw, key=raw.get)
    result = {}
    current = 0.0
    for i, k in enumerate(ordered):
        check(0 <= raw[k] <= 1, "Probability outside zero to one")
        current = max(current, min(1.0, raw[k] * (len(raw) - i)))
        result[k] = current
    return result


def scored(entry):
    check(set(entry) == {"left", "right"}, "Unexpected raw assessment fields")
    both = list(entry.values())
    for grade, flag in both:
        check(
            grade in {"C", "P", "N"}
            and type(flag) is int
            and flag in (0, 1)
            and not (grade == "C" and flag),
            "Invalid two-reader observation",
        )
    blocked = any(flag for _, flag in both)
    return dict(
        complete=not blocked and all(x == "C" for x, _ in both),
        useful=not blocked and all(x != "N" for x, _ in both),
        flag=blocked,
    )


def maker(pair):
    check(set(pair) == {"one", "two"}, "Incomplete maker assessment")
    dimensions = ("legal", "behavior", "test")
    for row in pair.values():
        check(set(row) == {*dimensions, "flag", "contributions"}, "Unexpected maker fields")
        for k, v in row.items():
            check(
                type(v) is int and 0 <= v <= (2 if k == "contributions" else 1),
                "Invalid assessment",
            )
    flags = {k: all(r[k] for r in pair.values()) for k in dimensions}
    answered = all(flags.values())
    blocked = any(r["flag"] for r in pair.values())
    n = 0 if blocked else min(r["contributions"] for r in pair.values())
    return dict(
        **flags, advice=answered, one=n >= 1, two=n == 2, flag=blocked, grounded=answered and n == 2
    )


def table(rows, arms, subset):
    check(len(set(subset)) == len(subset) > 0, "Repeated or missing question")
    measures = set(rows[arms[0]][subset[0]])
    for arm in arms:
        for q in subset:
            check(
                set(rows[arm][q]) == measures
                and all(type(v) is bool for v in rows[arm][q].values()),
                "Expected Boolean outcomes",
            )
    counts = {a: {m: sum(rows[a][q][m] for q in subset) for m in sorted(measures)} for a in arms}
    return dict(n=len(subset), counts=counts)


def report(tasks, rows, comparisons, split=False):
    check(
        bool(rows) and all(r.keys() == tasks.keys() for r in rows.values()),
        "Changed task population",
    )
    out = {}
    subsets = {"overall": list(tasks)}
    for dim in ("kind", "author", "genre"):
        for key in sorted({t[dim] for t in tasks.values()}):
            if dim == "kind" and len({t[dim] for t in tasks.values()}) == 1:
                continue
            subsets[dim + "-" + key] = [q for q, t in tasks.items() if t[dim] == key]
    if split:
        for name, kinds in (
            ("personal", {"action", "reaction"}),
            ("combined", {"contrast", "synthesis"}),
        ):
            ids = [q for q, t in tasks.items() if t["kind"] in kinds]
            check(len(ids) == 36, "Question family changed")
            subsets[name] = ids
    for name, ids in subsets.items():
        summary = table(rows, list(rows), ids)
        if name == "overall" or name in {"personal", "combined"} or name.startswith("kind-"):
            pairs = {}
            for a, b in comparisons:
                pairs[a + b] = {
                    m: diff({q: rows[a][q][m] for q in ids}, {q: rows[b][q][m] for q in ids})
                    for m in rows[a][ids[0]]
                }
            summary["paired"] = pairs
        out[name] = summary
    return out


def preference(ratings):
    """Compare practical preference. A tie from either reader gives no win."""
    check(set(ratings) == set("UCAD"), "Unknown review arm")
    ids = sorted(ratings["U"])
    check(len(ids) == 36 and all(sorted(r) == ids for r in ratings.values()), "Unpaired revisions")
    result = {}
    for a, b in ("CD", "AD", "UD", "UC", "UA", "CA"):

        def delta(reader, q, first=a, second=b):
            gap = ratings[first][q][reader]["rank"] - ratings[second][q][reader]["rank"]
            return (gap > 0) - (gap < 0)

        votes = {r: {q: delta(r, q) for q in ids} for r in ("one", "two")}

        def result_for(flags):
            return diff({q: x < 0 for q, x in flags.items()}, {q: x > 0 for q, x in flags.items()})

        left, right = votes.values()
        consensus = result_for({q: left[q] if left[q] == right[q] else 0 for q in ids})
        consensus.update(
            readers={r: result_for(s) for r, s in votes.items()},
            tie=[q for q in ids if left[q] == right[q] == 0],
            conflict=[q for q in ids if left[q] * right[q] == -1],
            mixed=[q for q in ids if abs(left[q]) + abs(right[q]) == 1],
        )
        check(
            sum(len(consensus[k]) for k in ("tie", "conflict", "mixed", "wins", "losses"))
            == len(ids),
            "Missing vote",
        )
        result[a + b] = consensus
    return result


def challenge(data, tasks):
    reviews = data["reviews"]
    ratings = reviews["ratings"]
    output = reviews["changes"]
    windows = reviews["windows"]
    check(
        set(output) == set(ratings) == set("UCAD") and windows.keys() == tasks.keys(),
        "Unmatched reviews",
    )
    grouped = {a: {} for a in output}
    for q, t in tasks.items():
        raw = data["designs"][q]["U"]
        original = output["U"][q]
        check(all(raw[k] == original[k] for k in ("proposal", "test")), "Changed control proposal")
        seen = {}
        for a in "UCAD":
            g = ratings[a][q]
            choice = output[a][q]
            keys = choice["keys"]
            pool = windows[q][a]
            action = (
                "original"
                if a == "U"
                else "revise"
                if original["proposal"] != choice["proposal"]
                else "change_test"
                if original["test"] != choice["test"]
                else "keep"
            )
            check(choice["action"] == action, "Unexpected revision")
            check(
                len(set(keys)) == len(keys) <= 2
                and set(keys) <= set(pool)
                and len(set(pool)) == len(pool) <= (8 if a in "AD" else 0)
                and (bool(keys) == bool(choice["link"])),
                "Invalid review sources",
            )
            check(
                all(data["notes"][k]["genre"] == t["genre"] for k in pool), "Outside review scope"
            )
            check(
                keys == [pool[i - 1] for i in choice["cite"] if 1 <= i <= len(pool)]
                and len(keys) == len(choice["cite"]),
                "Unbound review",
            )
            check(
                sum(len(choice[k].split()) for k in ("proposal", "test")) <= 115, "Draft word limit"
            )
            view = tuple(choice[k] for k in ("proposal", "test"))
            marks = {
                r: {k: v for k, v in grade.items() if k in ("rank", "legal", "test", "behavior")}
                for r, grade in g.items()
            }
            check(marks == seen.setdefault(view, marks), "Different marks on an identical proposal")
            check(
                all(
                    0 <= r["contributions"] <= len(keys) and (keys or r["flag"] == 0)
                    for r in g.values()
                ),
                "Uncited credit",
            )
            grouped[a][q] = maker(
                {
                    r: {
                        k: v
                        for k, v in grade.items()
                        if k not in ("rank", "advice_reason", "evidence_reason")
                    }
                    for r, grade in g.items()
                }
            )
        for r in ("one", "two"):
            ranks = {ratings[a][q][r]["rank"] for a in output}
            check(
                all(type(n) is int for n in ranks) and ranks == set(range(1, len(ranks) + 1)),
                "Invalid rank",
            )
    stats = report(tasks, grouped, ["UD", "UC", "UA", "CD", "AD"])
    stats["decisions"] = {
        a: dict(Counter(v["action"] for v in group.values())) for a, group in output.items()
    }
    stats["preference"] = pref = preference(ratings)
    checked = holm({k: pref[k]["p"] for k in ("CD", "AD")})
    counts = stats["overall"]["counts"]
    stats["decision"] = dict(
        adjusted=checked,
        passes=all(
            checked[k] < 0.05
            and len(pref[k]["wins"]) - len(pref[k]["losses"]) >= 6
            and counts["D"]["legal"] >= counts[k[0]]["legal"]
            for k in checked
        )
        and counts["D"]["flag"] <= counts["A"]["flag"],
    )
    return stats


def verify_charges(receipts, meter):
    seen = {}
    totals = Counter()
    for row in receipts:
        check(
            set(row)
            == {"stage", "digest", "prompt", "cached", "generated", "finish", "ms", "amount"},
            "Receipt fields",
        )
        k = (row["stage"], row["digest"])
        check(k not in seen and len(bytes.fromhex(row["digest"])) == 32, "Receipt collision")
        seen[k] = row
        check(
            all(type(row[n]) is int for n in ("cached", "prompt", "generated", "amount"))
            and 0 <= row["cached"] <= row["prompt"]
            and row["generated"] >= 0,
            "Token counts",
        )
        # Conservative study tariff in units of 10^-8 CNY. This does not verify a cloud invoice.
        computed = (
            200 * (row["prompt"] - row["cached"]) + 4 * row["cached"] + 800 * row["generated"]
        )
        check(computed == row["amount"], "Changed charge")
        totals.update({k: row[k] for k in ("cached", "prompt", "generated", "amount")})
        totals.update(calls=1)
    check(
        totals == meter["total"]
        and meter["scale"] == 100_000_000
        and totals["amount"] <= meter["ceiling"] == 500_000_000,
        "Cost or budget mismatch",
    )
    grouped = Counter()
    for name, stage in meter["stages"].items():
        subset = [row for row in receipts if row["stage"] == name]
        check(
            stage
            == dict(
                calls=len(subset),
                **{
                    k: sum(t[k] for t in subset)
                    for k in ("cached", "prompt", "generated", "amount")
                },
            ),
            "Wrong stage",
        )
        grouped.update(stage)
    check(grouped == totals, "Stage totals")
    return seen


def ranking(tasks, traces, notes, index):
    check(tasks.keys() == traces.keys(), "Dropped control")
    ranks = {a: {} for a in ("A", "B", "L", "K")}
    costs = Counter()
    for q, t in tasks.items():
        rec = traces[q]
        goal = rec["target"]
        check(goal in notes and notes[goal]["genre"] == t["genre"], "Missing control")
        check(set(rec["receipts"]) == {"intent", "plan", "pick", "quick"}, "Missing receipt")
        for stage, key in rec["receipts"].items():
            charge = index[("pick" if stage == "quick" else stage, key)]
            costs["one" if stage == "quick" else "three"] += charge["amount"]
        selected = rec["selected"]
        check(
            len(selected) == len(set(selected)) <= 6 and set(selected) <= set(rec["B"]),
            "Invalid selection",
        )
        check(rec["K"] == list(dict.fromkeys(selected + rec["B"]))[:8], "Invalid backfill")
        for a in ranks:
            shown = rec[a]
            check(len(set(shown)) == len(shown) <= (32 if a == "B" else 8), "Unbounded list")
            check(all(notes[k]["genre"] == t["genre"] for k in shown), "Genre changed")
            ranks[a][q] = {f"top{n}": goal in shown[:n] for n in (1, 3, 8)}
    result = report(tasks, ranks, ["AB", "AK", "AL", "BK", "LK"])
    result["costs"] = dict(costs)
    return result


def assess(data):
    meter = data["usage"]
    index = verify_charges(data["receipts"], meter)
    tasks = data["tasks"]
    check(
        {k: len(t) for k, t in tasks.items()} == dict(control=96, earlier=48, open=72, makers=72),
        "Cohort changed",
    )
    for key in ("open", "makers", "control"):
        check(
            len(set(t["question"] for t in tasks[key].values())) == len(tasks[key]),
            "Repeated prompt",
        )
    results = {}
    for name in ("control", "earlier"):
        results[name] = ranking(tasks[name], data["ranking"][name], data["notes"], index)
    for name, trial in data["readers"].items():
        requests = {q: tasks[trial["population"]][q] for q in trial["ids"]}
        rows = {
            a: {q: scored(pair) for q, pair in values.items()}
            for a, values in trial["marks"].items()
        }
        results[name] = report(requests, rows, trial["compare"], trial.get("split", False))
    target = data["target_writer"]
    rows = {}
    for a, answers in target.items():
        rows[a] = {}
        for q, r in answers.items():
            keys = r["keys"]
            goal = data["ranking"]["control"][q]["target"]
            window = r["window"]
            check(set(keys) <= set(window) and len(window) <= 8, "Citation outside input")
            if a in ("A", "L"):
                check(window == data["ranking"]["control"][q][a], "Unmatched input")
            rows[a][q] = dict(
                input=goal in window,
                citation=goal in keys,
                **scored(data["readers"]["target_grade"]["marks"][a][q]),
            )
    results["target_answer"] = report(tasks["control"], rows, ["AL", "SL"])
    for name in ("design", "revised"):
        selected = {q: t for q, t in tasks["makers"].items() if t["kind"] in {"design", "revision"}}
        counts = {a: {q: maker(r) for q, r in values.items()} for a, values in data[name].items()}
        results[name] = report(selected, counts, ["AP", "UP", "BP", "AB"])
        for q, rows in data["designs"].items():
            for code, response in rows.items():
                check(len(response["keys"]) == len(response["rows"]) <= 2, "Proposal citations")
                if code == "U":
                    check(not response["keys"] and not response["characters"], "Untreated material")
                if not response["keys"]:
                    check(not counts[code][q]["one"], "Ungrounded citation credit")
                if data["design"][code][q] != data["revised"][code][q]:
                    check(
                        q in data["edits"] and code == data["edits"][q]["arm"],
                        "Unrelated treatment changed",
                    )
                for key in response["keys"]:
                    check(data["notes"][key]["genre"] == selected[q]["genre"], "Proposal scope")
    if "contrast_fit" in data:
        rows = {}
        for arm, entries in data["contrast_fit"].items():
            rows[arm] = {}
            for q, v in entries.items():
                check(
                    len(v) == 2 and all(0 <= s * 2 <= n <= 2 and type(s) is bool for n, s in v),
                    "Invalid support",
                )
                rows[arm][q] = dict(
                    one=min(t[0] for t in v) > 0,
                    two=min(t[0] for t in v) == 2,
                    split=all(t[1] for t in v),
                )
        results["contrast_fit"] = report(
            {q: t for q, t in tasks["open"].items() if t["kind"] == "contrast"}, rows, ["VH"]
        )
    if "reviews" in data:
        results["challenge"] = challenge(data, selected)
    return results


def verify(root):
    manifest = load(root / "sha256.json")
    paths = [
        f
        for f in root.rglob("*")
        if f.is_file() and "__pycache__" not in f.parts and f != root / "sha256.json"
    ]
    check({str(p.relative_to(root)) for p in paths} == set(manifest), "Extra or missing file")
    for path in paths:
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        check(
            not path.is_symlink() and digest == manifest[str(path.relative_to(root))],
            "File changed",
        )
    evidence = load(root / "evidence.json")
    scores = assess(evidence)
    check(scores == load(root / "scores.json"), "Changed outcomes")
    print("Verified", len(paths), "files and", len(scores), "tables.")
    print("Usage", evidence["usage"]["total"]["amount"] / 1e8, "CNY")
    for name, study in scores.items():
        print(name, study["overall"]["counts"])
    return scores


if __name__ == "__main__":
    verify(Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent)
