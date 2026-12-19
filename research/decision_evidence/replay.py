"""Recompute the published endpoints from redacted choices. Needs Python and NumPy only."""

from __future__ import annotations

import gzip
import json
import re
from collections import Counter
from hashlib import sha256
from pathlib import Path

from . import metrics, secondary
from .certificates import export, pivot
from .certificates import study as proofs
from .formatting import tally as formatting
from .lab import startup_receipt
from .memory import cpu, stream
from .memory import verify as series
from .outcomes import study as outcomes
from .probes import assay, observed
from .questions import history, oracle, stories, study
from .review_context import examples as review_examples
from .review_context import verify as review_check
from .selection import analyze as selection
from .timing import conflicts, transcripts
from .timing import reader as loss_view
from .timing import study as timing
from .triads import tally

BASE = Path(__file__).parent
DATA = BASE / "evidence"


def ensure(flag, why):
    if not flag:
        raise ValueError(why)


def load(name):
    return json.loads((DATA / (name + ".json")).read_bytes())


def subset(actual, expected, why):
    for key, value in actual.items():
        ensure(expected[key] == value, why + " / " + key)


def source_check(report):
    slots = load("context-sample")
    ensure(len(slots) == len({r["app"] for r in slots.values()}) == 367, "Title repetition")
    entries = json.loads((BASE / "context.json").read_bytes())["entries"]
    curated = {r["key"]: r["decision"] for r in entries}
    ensure(curated == {k: r["final"] for k, r in slots.items() if r["final"]}, "Supplement keys")
    ensure(
        {r["source"]["key"] for r in load("precedents")}
        == {k for k, v in curated.items() if v == "keep"},
        "Supplement mismatch",
    )
    for name, expected in report["samples"].items():
        rows = [
            r
            for r in slots.values()
            if r["group"] == name or (r["group"] == "study" and r["stratum"] == name)
        ]
        graded = [r for r in rows if r["slot"]]
        gain = sum(
            r["span"]["status"] != "supported" and r["window"]["status"] == "supported"
            for r in rows
        )
        loss = sum(
            r["span"]["status"] == "supported" and r["window"]["status"] != "supported"
            for r in rows
        )
        subset(
            dict(
                n=len(rows),
                checked=len(graded),
                gain=gain,
                loss=loss,
                sign_p=metrics.sign_test(gain, loss),
                opportunities=sum(r["opportunity"] != "N-" for r in graded),
            ),
            expected,
            "Source comparison",
        )
        for mode in ("span", "window"):
            ratings = Counter(r[mode]["reading"] for r in graded if r[mode]["reading"])
            reasons = Counter(r[mode]["status"] for r in rows)
            subset(
                dict(
                    eligible=reasons["supported"],
                    disposition=dict(reasons),
                    accepted=ratings["yes"],
                    proposed=sum(ratings.values()),
                    reading=dict(ratings),
                ),
                expected[mode],
                "Source judgments",
            )
    return dict(Counter(curated.values()))


def reproduce_votes(rows, votes, arms, name):
    ensure(set(rows) == set(votes), "Lost decision slots")
    by_position = {a: Counter() for a in arms}
    for q, r in rows.items():
        ensure(set(votes[q]) == set(arms), "Incomplete comparisons")
        for a in arms:
            raw = votes[q][a]
            ensure(
                isinstance(raw, list) and (raw in ([], ["identical"]) or len(raw) == 2),
                "Malformed ballot",
            )
            if len(raw) == 2:
                for v in raw:
                    ensure(
                        isinstance(v, dict)
                        and set(v) == {"order", "issues", "choice", "conflict"}
                        and isinstance(v["order"], list)
                        and len(v["order"]) == 2
                        and set(v["order"]) == {a, name}
                        and type(v["conflict"]) is bool
                        and v["choice"] in (a, name, "tie")
                        and isinstance(v["issues"], list)
                        and len(set(v["issues"])) == len(v["issues"])
                        and set(v["issues"]) <= {a, name},
                        "Malformed ballot",
                    )
                ensure(
                    raw[0]["order"] == raw[1]["order"][::-1],
                    "Judge order",
                )
                positions = "".join(
                    "T" if v["choice"] == "tie" else "AB"[v["order"].index(v["choice"])]
                    for v in raw
                )
                if r.get("group", "primary") == "primary":
                    by_position[a][positions] += 1
            ensure(metrics.resolve(raw, a, name) == r[a], "Ballots disagree with score")
    return {k: dict(v) for k, v in by_position.items()}


def decisions(report, cohorts):
    initial = load("context-pairs")
    old = ("original", "control", "unaided")
    by_position = reproduce_votes(initial, load("context-ballots"), old, "extended")
    for key in ("primary", "related"):
        sub = {q: r for q, r in initial.items() if r["group"] == key}
        result = metrics.summarize_group(sub, sub, old)
        subset(result, report["context"]["comparison"][key], "Ablation")
        for arm in ("extended", "control", "original"):
            treatments = [row["treatments"].get(arm) for row in sub.values()]
            for field in ("fit", "role", "fidelity"):
                counts = Counter(t[field] if t else "absent" for t in treatments)
                ensure(counts == report["context"]["use"][key][arm][field], "Use mismatch")
    current = load("decisions")
    arms = ("unaided", "first")
    labels = reproduce_votes(current, load("decision-ballots"), arms, "selected")
    check = report["decisions"]
    valid = {q for q, r in initial.items() if r["group"] == "primary"}
    ensure(valid == set(current) == set(cohorts) and len(valid) == 216, "Changed cohort")
    for q, row in current.items():
        r = cohorts[q]
        offered = r["routes"]["review_literal"]
        ensure(
            (
                row["direct"],
                row["app"],
                row["role"],
                row["first_app"],
                row["batch"],
                row["genre"],
                row["intact"],
            )
            == (
                offered["grade"] == "DD",
                offered["app"],
                offered["role"],
                r["routes"]["literal"]["app"],
                r["batch"],
                r["genre"],
                r["status"] == "ok",
            ),
            "Selection and judgment populations differ",
        )
        if row["intact"] and not row["app"]:
            ensure(row["unaided"]["outcome"] == "identical", "Abstention differs from baseline")
    summaries = {
        arm: metrics.summarize(
            [dict(r[arm], batch=r["batch"], app=r["app"]) for r in current.values()]
        )
        for arm in arms
    }
    adjusted = metrics.holm({arm: r["sign_p"] for arm, r in summaries.items()})
    sources = {r["app"] for r in current.values()} - {None}
    ensure(len(sources) == check["games"], "Wrong source grouping")
    tests = []
    for arm, s in summaries.items():
        s["holm_p"] = adjusted[arm]
        s["by_first"] = metrics.cluster_interval(
            [dict(r[arm], title=r["first_app"]) for r in current.values()], "title"
        )
        s["checks"] = dict(
            coverage=s["complete"] >= 0.95 * s["slots"],
            net=s["net"] >= 0.10,
            batches=s["by_author"][0] > 0,
            titles=s["by_title"][0] > 0,
            holm=s["holm_p"] < 0.05,
            safety=s["rules"] <= s["comparator_rules"],
            games=len(sources) >= 30,
        )
        tests.extend(s["checks"].values())
        ensure(s == check["arms"][arm], "Final recommendation scores")
    ensure(all(tests) == check["clears_all"], "Promotion rule")
    selected = [r for r in current.values() if r["app"]]
    ensure(len(selected) == check["used"], "Selection count")
    for col, key in [("source_check", "attribution"), ("report_use", "use")]:
        ensure(Counter(r[col] or "missing" for r in selected) == check[key], "Usage count")
    joint = Counter()
    for r in current.values():
        if read := r["independent"]:
            opponent = read["other"]
            result = {"selected": "win", opponent: "loss"}.get(read["winner"], read["winner"])
            joint[r[opponent]["outcome"] + "_" + result] += 1
    ensure(dict(joint) == check["second"]["joint"], "Second reader agreement")
    return dict(context=by_position, selection=labels)


def labels(method, rows, *, omit_copy=False):
    pairs = [
        (y, value)
        for row in rows
        for i, (y, value) in enumerate(zip(row["expected"], row[method], strict=True))
        if y != "absent" and not (omit_copy and row["identical"][i])
    ]
    return dict(
        n=len(pairs),
        correct=sum(x == y for x, y in pairs),
        false_approvals=sum(x != "support" and y == "support" for x, y in pairs),
        open_conflict=pairs.count(("open", "conflict")),
    )


def labels_by_title(group, key, q):
    if key == "R":
        ranks = group["lookup"][q]["ranks"]
        return [(ranks[arm] or 33) <= 8 for arm in ("literal", "extended")]
    if key == "N":
        return [group["fit"][q]["grades"][m] == "DD" for m in ("extended", "review_extended")]
    if key == "F":
        return [
            group["discovery"][q]["routes"][m]["grade"] == "DD"
            for m in ("review_literal", "review_planned")
        ]
    row = group["checks" if key == "C" else "verification"][q]
    if key == "B":
        return [
            not any(
                y == "open" and g == "conflict"
                for y, g in zip(row["expected"], row[m], strict=True)
            )
            for m in ("scope", "coexist")
        ]
    return [row[m] == row["expected"] for m in ("direct", "scope")]


def components(name, data, report):
    replication = name == "followup"
    if replication:
        for role, results in report["verification"].items():
            rows = [r for r in data["verification"].values() if r["role"] == role]
            for m in ("scope", "direct", "coexist"):
                subset(labels(m, rows), results["methods"][m], "Role errors")
    else:
        for method, values in report["retrieval"]["hits"].items():
            for cutoff, target in values.items():
                n = sum(
                    (row["ranks"][method] or 33) <= int(cutoff) for row in data["lookup"].values()
                )
                ensure(n == target, "Rank cutoff")
        for m in ("scope", "direct"):
            for group in ("all", "nonidentical"):
                subset(
                    labels(m, data["checks"].values(), omit_copy=group == "nonidentical"),
                    report["verification"][m][group],
                    "Interpretation errors",
                )
    observed = {}
    for tag, rows in data["pairs"].items():
        ensure(len(rows) == len({r["id"] for r in rows}), "Duplicate endpoint")
        for r in rows:
            ensure(
                labels_by_title(data, tag, r["id"]) == [r["previous"], r["candidate"]],
                "Incorrect outcome flag",
            )
        deltas = [
            dict(cluster=r["cluster"], delta=int(r["candidate"]) - int(r["previous"])) for r in rows
        ]
        amounts = Counter(r["delta"] for r in deltas)
        observed[tag] = dict(
            n=len(rows),
            gains=amounts[1],
            losses=amounts[-1],
            unchanged=amounts[0],
            previous=sum(r["previous"] for r in rows),
            candidate=sum(r["candidate"] for r in rows),
            net=(amounts[1] - amounts[-1]) / len(rows),
            p=metrics.sign_test(amounts[1], amounts[-1]),
            interval=metrics.cluster_interval(deltas, "cluster"),
        )
    adjusted = metrics.holm({tag: r["p"] for tag, r in observed.items()})
    for tag, r in observed.items():
        safe = True
        if tag == "C":
            ver = report["verification"]
            safe = ver["scope"]["all"]["false_approvals"] <= ver["direct"]["all"]["false_approvals"]
        if tag == "B":
            methods = report["verification"]["developer"]["methods"]
            a, b = methods["scope"], methods["coexist"]
            safe = (
                b["false_approvals"] <= a["false_approvals"] and b["correct"] >= a["correct"] - 7.2
            )
        if replication:
            r["safety"] = safe
        r.update(
            corrected=adjusted[tag],
            passes=r["net"] >= 0.10 and r["interval"][0] > 0 and adjusted[tag] < 0.05 and safe,
        )
        ensure(r == report["tests"][tag], "Paired endpoint " + tag)


def price():
    row = load("usage")
    ensure(
        row["model"] == "deepseek-flash"
        and row["deployment"] == "73542ed2c8053d571c85d712aa4ac397"
        and row["unit_denominator"] == 100_000_000
        and row["peak_limit"] == 1_200_000_000
        and len(row["stages"]) == 21,
        "Wrong price basis",
    )
    counters = {
        "tickets",
        "pending",
        "receipts",
        "prompt",
        "cached",
        "completion",
        "receipt_peak",
        "receipt_off_peak",
        "pending_ceiling",
        "total_peak",
    }
    total = Counter()
    for data in row["stages"].values():
        ensure(all(type(data[k]) is int and data[k] >= 0 for k in counters), "Invalid usage")
        peak = (
            200 * (data["prompt"] - data["cached"]) + 4 * data["cached"] + 800 * data["completion"]
        )
        ensure(
            0 <= data["cached"] <= data["prompt"]
            and data["receipt_peak"] == peak
            and data["receipt_off_peak"] * 2 == peak
            and data["total_peak"] == peak + data["pending_ceiling"]
            and (data["pending"] == 0) == (data["pending_ceiling"] == 0)
            and data["tickets"] == data["receipts"] + data["pending"],
            "Inconsistent meter",
        )
        total.update({k: data[k] for k in counters})
    ensure(dict(total) == row["totals"] and total["total_peak"] <= row["peak_limit"], "Ceiling")
    return total["receipt_off_peak"] / row["unit_denominator"]


def browser():
    def positions(data):
        return {p + str(i + 1) for p, n in data.items() for i in range(len(n["menu"]))}

    arcs = load("paths")
    total = 0
    for run in load("browser"):
        mode = str(run["opening"])
        raw = gzip.decompress((DATA / ("sky-" + mode + ".json.gz")).read_bytes())
        ensure(sha256(raw).hexdigest() == run["file"], "Changed trace")
        tape = json.loads(raw)
        nodes = tape["nodes"]
        ensure(positions(nodes) == set(nodes) - {""}, "Missing action")
        ensure(tape["build"] == run["build"] and len(nodes) == run["prefixes"], "Wrong build")
        ends = {p: n for p, n in nodes.items() if n["result"]}
        ensure(
            len(ends) == run["histories"]
            and sum(n["result"] == "delivered" for n in ends.values()) == run["deliverable"],
            "End count",
        )
        for path, n in nodes.items():
            a = arcs[mode]["positions"][path]
            children = {p: x for p, x in ends.items() if p.startswith(path)}
            ensure(
                a["won"] == sum(c["result"] == "delivered" for c in children.values())
                and a["endings"] == len(children)
                and a["furthest"] == max(c["distance"] for c in children.values())
                and children[a["best"]]["distance"] == a["furthest"],
                "Path closure",
            )
            if n["result"]:
                ensure((n["result"] == "delivered") == (n["distance"] >= 22), "Bad receipt")
            for i, choice in enumerate(n["menu"], 1):
                after = nodes[path + str(i)]
                if choice["label"].startswith("Add "):
                    ensure(all(n[k] == after[k] for k in ("distance", "fuel", "left")), "Gift cost")
                    total += 3
                else:
                    delta = re.search(
                        r"([+-]?\d+) km ([+-]?\d+) fuel", choice["text"].replace("−", "-")
                    )
                    end = re.search(r"Reach (\d+) km with (\d+) fuel", choice["label"])
                    ensure(
                        delta
                        and end
                        and n["left"] - 1 == after["left"]
                        and all(
                            n[k] + int(delta[i]) == after[k] == int(end[i])
                            for i, k in enumerate(("distance", "fuel"), 1)
                        ),
                        "Bad preview",
                    )
                    total += 5
        total += len(ends)
    return total


def verify_manifest(directory=BASE):
    directory = directory.resolve()
    manifest = directory / "SHA256SUMS"
    ensure(not manifest.is_symlink(), "Linked manifest")
    lines = manifest.read_text(encoding="utf8").splitlines()
    seen = set()
    for line in lines:
        sha, key = line.split("  ", 1)
        item = directory / key
        ensure(
            not Path(key).is_absolute()
            and ".." not in Path(key).parts
            and item.resolve() == item
            and item.is_file()
            and key not in seen
            and sha256(item.read_bytes()).hexdigest() == sha,
            "File mismatch " + key,
        )
        seen.add(key)
    expected = set()
    for path in directory.rglob("*"):
        ensure(not path.is_symlink(), "Linked research file")
        key = path.relative_to(directory)
        if (
            path.is_file()
            and path != manifest
            and "__pycache__" not in key.parts
            and path.name != ".DS_Store"
        ):
            expected.add(key.as_posix())
    ensure(seen == expected and seen, "Incomplete manifest")
    return len(seen)


def run():
    report = load("results")
    first = load("components")
    follow = load("followup")
    curation = source_check(report["context"]["extraction"])
    sides = decisions(report, follow["discovery"])
    print("Net wins required for +10 points", selection.validate(load))
    print("Paired local startup time criterion", startup_receipt.validate(load))
    components("components", first, report["components"])
    components("followup", follow, report["followup"])
    offpeak = price()
    masked = secondary.contribution(load)
    direct = secondary.selector(load)
    connections = secondary.admission(load, secondary.matches(load))
    scripted = secondary.clients(load)
    n = browser()
    questions = load("questions")
    ensure(study.run() == questions, "Changed questions")
    oracle.validate(questions)
    ensure(history.run() == load("history"), "Changed history")
    menus = outcomes.run()
    ensure(menus == load("outcomes"), "Changed outcome sets")
    print("Measured menus", menus["all"]["decisions"], "options", menus["all"]["buttons"])
    windows = timing.run()
    ensure(windows == load("timing"), "Changed timing analysis")
    ensure(conflicts.run() == load("conflicts"), "Changed goal conflicts")
    print("Reconciled playtest response receipts", transcripts.validate(load))
    print("Reconstructed loss reports", len(loss_view.views(load)["games"]))
    print("Budget comparison losses", assay.validate(load))
    print("MCP-driven browser trials", observed.validate(load))
    print("Repeated replay streams", stream.validate(load))
    print(
        "Verified compact proofs",
        proofs.validate(load),
        "historical examples",
        len(export.validate()),
    )
    print("Version challenge controls", pivot.validate(load))
    print("Series browser observations", series.validate(load("series-browser")))
    print(
        "Replay handler observations",
        series.checks(load("repeat-questions"), load("series-check"), load("series-guards")),
    )
    print("Planner CPU repetitions", cpu.validate(load("repeat-cost"), load("repeat-questions")))
    queries = stories.validate(load)
    triples = tally.analyze(load)
    ensure(triples == load("triads"), "Changed three-source reading")
    print("Three-source opportunities", triples["totals"])
    markup = formatting.analyze(load)
    ensure(markup == load("format-counts"), "Changed formatting results")
    print("Source context readings", markup["reading"])
    print("Reviewed alternatives", review_check.check_all(load))
    print("Review illustrations", review_examples.validate(load))
    ensure(
        sum(c["checked"] for b in load("browser") for c in b["checks"].values()) == n,
        "Wrong check count",
    )
    print("Source dispositions", curation)
    print("Selection ballot order", sides["selection"]["unaided"])
    print(
        "Preference comparisons, six component tests, usage and", n, "browser assertions verified."
    )
    print("Observed off-peak estimate CNY", offpeak)
    print("Masked contribution readings", masked, "direct selections", direct)
    print("Reviewed connections", connections, "linked MCP exchanges", scripted)
    print(
        "Decision prefixes",
        sum(t["states"] for t in questions["tables"].values()),
        "clarification exchanges",
        queries,
    )
    return sides


if __name__ == "__main__":
    print(verify_manifest(), "files checked")
    run()
