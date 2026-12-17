"""Audit the evidence census from anonymous released statements and panel submissions."""

import hashlib
import json
from collections import Counter


def check(value, hint):
    if not value:
        raise ValueError(hint)


def identity(data):
    return hashlib.sha256(
        json.dumps(
            data, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(",", ":")
        ).encode()
    ).hexdigest()


def verify_inputs(evidence, study):
    notes = study["notes"]
    log = study["assignment"]
    lock = study["lock"]
    hits = study["hits"]
    members = study["members"]
    chosen = evidence["matched_keys"]
    trials = {
        q: r for q, r in evidence["tasks"]["makers"].items() if r["kind"] in ("personal", "compare")
    }
    expected = {q: {k: t[k] for k in ("kind", "question", "genre")} for q, t in trials.items()}
    check(len(trials) == 36 and identity(expected) == lock["questions"], "Questions changed")
    check(
        identity({k: t["statement"] for k, t in notes.items()}) == lock["notes"],
        "Study population changed",
    )
    check(identity(log) == lock["assignment"] and hits.keys() == log.keys(), "Different packets")
    check(all(notes[k] == v for k, v in evidence["notes"].items()), "Different edition")
    seen, again = set(), set()
    controls, nominees = {}, {}
    for name, packet in log.items():
        group = "repeat" if name.startswith("r") else "initial"
        pool = again if group == "repeat" else seen
        ids = packet["keys"]
        check(pool.isdisjoint(ids) and len(set(ids)) == len(ids), "Repeated row")
        pool.update(ids)
        check(all(notes[k]["genre"] == packet["genre"] for k in ids), "Scope changed")
        check(set(hits[name]) <= set(packet["names"].values()), "Unknown nomination")
        questions = {q for q, t in trials.items() if t["genre"] == packet["genre"]}
        check(len(questions) == 6 and questions <= set(packet["names"].values()), "Missing request")
        for q in packet["names"].values():
            found = hits[name].get(q, [])
            check(set(found) <= set(ids) and len(found) == len(set(found)), "Invalid vote")
            if q in questions:
                for k in found:
                    nominees.setdefault((q, k), set()).add(group)
            else:
                target = evidence["ranking"]["control"][q]["target"]
                check(target in ids, "Hidden control missing")
                controls[name + "-" + q] = target in found
    raw = study["nominations"]
    check(
        again <= seen == notes.keys()
        and len(seen) == raw["covered"] == 16570
        and len(again) == raw["duplicate"]
        and raw["comparisons"] == 6 * len(seen),
        "Invalid denominator",
    )
    check(controls == raw["control"], "Control results changed")
    check(
        trials.keys() == raw["items"].keys() and set(members) == set(chosen) == {"P", "Q"},
        "Wrong audience",
    )
    for label in "PQ":
        check(
            trials.keys() == members[label].keys() == chosen[label].keys(),
            "Incomplete original study",
        )
        for q, row in members[label].items():
            check(
                len(row) == len(set(row)) == 32 and set(chosen[label][q]) <= set(row),
                "Exposure changed",
            )
            check(
                all(notes[k]["genre"] == trials[q]["genre"] for k in row), "Display outside genre"
            )
            for k in chosen[label][q]:
                nominees.setdefault((q, k), set()).add(label)
    check(
        set(nominees) == {(q, k) for q, rows in raw["items"].items() for k in rows},
        "Unexpected nominee",
    )
    for (q, k), origins in nominees.items():
        item = raw["items"][q][k]
        check(
            item
            == dict(
                nominated=sorted(origins),
                duplicate=k in again,
                shown=[m for m in "PQ" if k in members[m][q]],
            ),
            "Incorrect origin",
        )
    return trials


def outcomes(kind, entries, grades, pair):
    check(entries.keys() == grades.keys(), "Unassessed nominations")
    for joint in grades.values():
        check(
            set(joint) == {"one", "two"}
            and all(x["grade"] in {"D", "P", "N"} for x in joint.values()),
            "Invalid reading",
        )
    each = {r: {k for k, a in grades.items() if a[r]["grade"] == "D"} for r in ("one", "two")}
    same = each["one"] & each["two"]
    any_direct = each["one"] | each["two"]
    both_partial = {k for k, a in grades.items() if all(g["grade"] != "N" for g in a.values())}
    check(
        bool(pair) == (kind == "compare" and len(any_direct) >= 2),
        "Pair review missing or extraneous",
    )
    sets = []
    if kind == "personal":
        sets = [[k] for k in sorted(same)]
        possible = bool(any_direct)
        agreement = all(each.values())
    elif pair:
        check(set(pair) == {"first", "second"}, "Missing pair judge")
        a, b = (set(pair[r]["keys"]) for r in ("first", "second"))
        check(all(len(row) in (0, 2) and row <= any_direct for row in (a, b)), "Invalid pair")
        possible = bool(a or b)
        agreement = bool(a and b)
        if a and a == b and a <= same:
            sets = [sorted(a)]
    else:
        possible = agreement = False

    def covered(arm, field):
        return any(all(arm in entries[k][field] for k in row) for row in sets)

    return dict(
        candidates=len(entries),
        direct=sorted(same),
        any_direct=sorted(any_direct),
        partial=sorted(both_partial),
        sets=sets,
        verified=bool(sets),
        possible=possible,
        agreement=agreement,
        offered={a: covered(a, "shown") for a in "PQ"},
        selected={a: covered(a, "nominated") for a in "PQ"},
        partial_offered={a: any(a in entries[k]["shown"] for k in both_partial) for a in "PQ"},
        partial_selected={a: any(a in entries[k]["nominated"] for k in both_partial) for a in "PQ"},
        direct_offered={a: any(a in entries[k]["shown"] for k in same) for a in "PQ"},
        direct_selected={a: any(a in entries[k]["nominated"] for k in same) for a in "PQ"},
    )


def census(evidence, study):
    tasks = verify_inputs(evidence, study)
    info = study["nominations"]
    rows = info["items"]
    grades, pairs = study["grades"], study["pairs"]
    check(
        set(grades) == {q for q, m in rows.items() if m} and set(pairs) <= set(tasks),
        "Unknown grade",
    )
    by_id = {}
    counts, matched, repeat = Counter(), Counter(), Counter()
    for q, entries in rows.items():
        record = outcomes(tasks[q]["kind"], entries, grades.get(q, {}), pairs.get(q, {}))
        by_id[q] = record
        for sample in record["sets"]:
            check(
                len({study["notes"][k]["document"] for k in sample}) == len(sample),
                "Repeated source",
            )
        for key, r in entries.items():
            sources = set(r["nominated"])
            counts.update(sources)
            counts["maker_only"] += int(not sources & {"initial", "repeat"})
            counts["records"] += 1
            counts["screen"] += int(bool(sources & {"initial", "repeat"}))
            if r["duplicate"]:
                for k in ("initial", "repeat"):
                    repeat[k] += int(k in sources)
                repeat["both"] += int({"initial", "repeat"} <= sources)
                repeat["union"] += int(bool(sources & {"initial", "repeat"}))
            matched["".join(grades[q][key][a]["grade"] for a in ("one", "two"))] += 1
    summaries = {}
    for g in ("all", "personal", "compare"):
        selected = [v for q, v in by_id.items() if g == "all" or tasks[q]["kind"] == g]
        row = {
            k: sum(bool(v[k]) for v in selected)
            for k in (
                "candidates",
                "partial",
                "any_direct",
                "direct",
                "possible",
                "agreement",
                "verified",
            )
        }
        for field in (
            "offered",
            "selected",
            "partial_offered",
            "partial_selected",
            "direct_offered",
            "direct_selected",
        ):
            row[field] = {a: sum(v[field][a] for v in selected) for a in "PQ"}
        summaries[g] = dict(count=len(selected), **row)
    checks = {}
    for letter in "pr":
        sub = [v for k, v in info["control"].items() if k[0] == letter]
        checks[letter] = dict(correct=sum(sub), n=len(sub))
    return dict(
        counts=dict(counts),
        overlap=dict(repeat),
        grades=dict(matched),
        controls=checks,
        cases=by_id,
        summary=summaries,
    )


def extra_checks(evidence, addon):
    sky = addon["sky"]
    log = addon["stdio"]
    unique = {}
    for spec in sky["builds"].values():
        report = spec["report"]
        check(unique.setdefault(report["build"], spec) == spec, "Duplicate build")
        check(
            report["scenarios"] == len(spec["routes"]) == 2 and report["unknown"] == 0,
            "Scenario count",
        )
        check(
            report["visible"] == report["hindsight"] == dict(lower=2, upper=2),
            "Unexpected reachability",
        )
        for target, source in (("nodes", "states"), ("wins", "won"), ("losses", "lost")):
            check(report[target] == sum(r[source] for r in spec["routes"].values()), "Tree counts")
    check(len(unique) == log["charts"] == 7 and len(sky["builds"]) == 8, "Missing build")
    moves = Counter()
    for group, values in (("totals", sky["builds"]), ("distinct", unique)):
        counts = Counter()
        for spec in values.values():
            for row in spec["routes"].values():
                losses = row["by_move"]
                check(
                    sum(losses.values()) == row["lost"] and row["won"] + row["lost"] == 486,
                    "Bad path count",
                )
                counts.update(
                    won=row["won"],
                    lost=row["lost"],
                    early=row["lost"] - losses.get("6", 0),
                    states=row["states"],
                )
                if group == "distinct":
                    moves.update(losses)
        check(dict(counts) == sky[group], "Bad aggregate")
    changes = evidence["reviews"]["changes"]["D"]
    check(
        len(changes) == log["resolved"] == log["rejected_drafts"] == 36
        and log["uncited"] == sum(not c["keys"] for c in changes.values())
        and log["citations"] == sum(len(c["keys"]) for c in changes.values()),
        "Review counts changed",
    )
    check(
        addon["replay"]["live"] == 0
        and addon["replay"]["replayed"] == sum(len(t) for t in evidence["ranking"].values()),
        "Wrong request count",
    )
    gen = addon["generator"]
    check(gen["exact"] + gen["incomplete"] == gen["checked"] == 10000, "Oracle counts")
    archive = {}
    allowed = {
        "older_other_prefix",
        "older_draw_prefix",
        "untraced",
        "published_same",
        "published_overlap",
        "published_elsewhere",
        "queue_overlap",
        "queue_disjoint",
        "queue_pending",
        "queue_prioritize",
        "queue_retain",
        "queue_reject",
        "queue_defer",
    }
    check(set(addon["paths"]) == {"R", "H"}, "Invalid treatment")
    for label, entries in addon["paths"].items():
        marks = evidence["readers"]["matched_private"]["marks"][label]
        check(entries.keys() == marks.keys(), "Different archive tasks")

        def count(only, entries=entries):
            selected = [v for q, r in entries.items() if q in only for v in r]
            return dict(
                records=len(selected),
                locations=dict(Counter(v["path"] for v in selected)),
                documents=sum(v["same_document"] for v in selected),
                exact=sum(v["exact"] for v in selected),
                queue=sum(v["queue_seen"] for v in selected),
                chinese=sum(v["chinese"] for v in selected),
            )

        for q, rows in entries.items():
            for r in rows:
                check(
                    r["path"] in allowed
                    and type(r["parts"]) is int
                    and 1 <= r["parts"] <= 3
                    and set(r)
                    == {"path", "parts", "same_document", "queue_seen", "chinese", "exact"}
                    and all(
                        type(r[f]) is bool
                        for f in ("same_document", "queue_seen", "chinese", "exact")
                    ),
                    "Invalid attribution",
                )
            if label == "H":
                stat = evidence["matched_language"][q]
                check(
                    len(rows) == stat["sources"]
                    and sum(r["chinese"] for r in rows) == stat["chinese"],
                    "Language count changed",
                )
        complete = [q for q, x in marks.items() if all(r == ["C", 0] for r in x.values())]
        archive[label] = dict(selected=count(marks), complete=count(complete), questions=complete)
    return dict(archive=archive, by_move=dict(moves), builds=len(unique), **sky["distinct"])
