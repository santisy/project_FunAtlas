"""Recompute the principal effects in an extracted bundle using only the standard library."""

import csv
import hashlib
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "inputs"


def check(test, why):
    if not test:
        raise ValueError(why)


def read(path):
    return json.loads(path.read_bytes())


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def digest(obj):
    return sha(json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode())


def table(name):
    with (DATA / name).open(encoding="utf8", newline="") as f:
        return list(csv.DictReader(f, delimiter="\t", strict=True))


def integrity():
    rows = (ROOT / "SHA256SUMS").read_text().splitlines()
    seen = set()
    for row in rows:
        want, name = row.split("  ", 1)
        p = ROOT / name
        check(
            p.resolve().is_relative_to(ROOT) and not p.is_symlink() and name not in seen,
            "Invalid path",
        )
        check(sha(p.read_bytes()) == want, "Checksum mismatch: " + name)
        seen.add(name)
    check(
        {"cases.json", "results.json", "inputs/actions.tsv", "verify.py"} <= seen,
        "Incomplete manifest",
    )
    print("Verified", len(seen), "file digests")


def lines(path):
    return [json.loads(line) for line in (DATA / path).read_bytes().splitlines()]


def frozen_methods():
    source = ROOT / "source/research/maker_workflows/effects"
    for name in (
        "search-lock",
        "panel-fix",
        "edition-lock",
        "transfer-lock",
        "handoff-lock",
        "consumer-lock",
        "design-lock",
        "cold-lock",
    ):
        frozen = read(source / (name + ".json"))
        for file, expected in (frozen.get("files") or frozen["method"]).items():
            path = source / file
            if name == "search-lock" and file == "panel.py":
                path = DATA / "panel-before-fix.txt"
            check(sha(path.read_bytes()) == expected, "Frozen method drift")
    fix = read(source / "panel-fix.json")
    check(
        sha((DATA / "search.json").read_bytes()) == fix["locked_rankings"],
        "Rankings changed during presentation fix",
    )
    for file, expected in read(source / "reader-digests.json").items():
        check(sha((DATA / file).read_bytes()) == expected, "Changed masked ballot")
    for name, tag in (
        ("edition", "read-lock"),
        ("transfer", "transfer-read"),
        ("consumer", "consumer-lock"),
        ("handoff", "handoff-lock"),
        ("design", "design-lock"),
    ):
        locked = read(source / (tag + ".json"))
        check(
            sha(read(DATA / (name + "-seed.json")).encode()) == locked["seed"],
            "Changed assignment seed",
        )
        groups = locked.get("packets", locked.get("panels"))
        for i in range(2) if isinstance(groups, list) else "ab":
            check(
                sha((DATA / f"{name}-{i}/panel.jsonl").read_bytes()) == groups[i],
                "Changed reader input",
            )
    print("Verified frozen methods, masked panels and ballot digests")


def ballot_index(panel, ballot):
    """Index the words that a reader saw together with that reader's vote."""
    packets = lines(panel)
    offered = [(p, item) for p in packets for item in p["items"]]
    result = {}
    for (p, item), vote in zip(offered, table(ballot), strict=True):
        key = item["id"]
        check(
            key == vote["id"]
            and key not in result
            and p.get("id") == vote.get("question")
            and vote["fit"] in ("direct", "partial", "none"),
            "Mismatched or repeated record vote",
        )
        result[key] = (p["question"], p["criterion"], item["game"], item["statement"], vote["fit"])
    return result


def source_grades(questions):
    archived = {}
    for i in range(3):
        votes = ballot_index(f"prior/source-panel-{i}.jsonl", f"prior/source-{i}.tsv")
        check(not archived.keys() & votes.keys(), "Repeated historical item")
        archived.update(votes)
    repeat = ballot_index("prior/check-panel.jsonl", "prior/check.tsv")
    check(repeat.keys() <= archived.keys(), "Unmatched secondary vote")
    for uid in archived:
        if uid in repeat:
            check(archived[uid][:4] == repeat[uid][:4], "Changed secondary text")
        else:
            check(archived[uid][-1] != "direct", "Missing positive check")
    masks = {}
    for name in ("read", "edition", "transfer"):
        seed = read(DATA / ("seed.json" if name == "read" else f"{name}-seed.json"))
        for side in "ab":
            d = name + "-" + side
            masks[name, side] = seed, ballot_index(f"{d}/panel.jsonl", f"{d}/grades.tsv")
    origins = Counter()
    for q, case in questions.items():
        for token, item in case["records"].items():
            text = case["question"], case["criterion"], item["game"], item["statement"]
            key = item["key"]
            origin = item["origin"]
            origins[origin] += 1
            if origin == "historical":
                uid = sha(f"record-window/{q}/{key}".encode())[:14]
                check(archived[uid] == (*text, item["first"]), "Incorrect historical vote")
                check(
                    repeat.get(uid) == ((*text, item["second"]) if item["second"] else None),
                    "Incorrect historical check",
                )
                continue
            name, parts = {
                "new": ("edition", [q, key]),
                "supplement": ("transfer", [[q, token]]),
                "facet": ("read", [q, item["game"], item["statement"]]),
            }[origin]
            for side, field in (("a", "first"), ("b", "second")):
                seed, votes = masks[name, side]
                uid = digest([seed, side, *parts])[:16]
                check(votes[uid] == (*text, item[field]), "Wrong statement or source grade")
    print("Verified reader votes for", sum(origins.values()), "distinct question and text pairs")
    return {k: archived[k][:4] for k in repeat if archived[k][-1] == repeat[k][-1] == "direct"}


def rank_diagnostics(questions, votes):
    """Check the historical lower bound independently of the retrieval experiment."""
    released = read(DATA / "editions.json")["v05"]["cases"]
    parent = read(DATA / "editions.json")["v04"]["cases"]
    historical = read(DATA / "response-prospective.json")
    trials = read(DATA / "cold.json")
    supply = read(ROOT / "supply.json")
    scores = read(ROOT / "cold-score.json")
    expected = set(questions)
    for group in (released, parent, historical, trials, supply["cases"], scores["cases"]):
        check(set(group) == expected, "A diagnostic dropped a question")
    earlier = {q: set() for q in questions}
    for aliases in read(DATA / "map-a.json").values():
        for q, key in aliases:
            earlier[q].add(key)
    used = set()
    totals = Counter()
    counts = {k: Counter() for k in ("current", "interleaved", "roles")}
    for q, request in questions.items():
        baseline = released[q]["checked"]
        seen = set()
        diagnostic = supply["cases"][q]
        for record in diagnostic["records"]:
            key = record["key"]
            token = sha(f"record-window/{q}/{key}".encode())[:14]
            check(
                token not in used
                and votes[token]
                == (request["question"], request["criterion"], record["game"], record["statement"]),
                "Changed prior observation",
            )
            used.add(token)
            rank = baseline.index(key) + 1 if key in baseline else None
            check(
                record["shown"] == rank and (rank is None or rank == record["fused"]),
                "Wrong candidate rank",
            )
            for name, arm in historical[q].items():
                seq = arm["offered"]
                check(
                    record["historical"][name] == (seq.index(key) + 1 if key in seq else None),
                    "Incorrect earlier rank",
                )
            if record["released"]:
                seen.add(key)
            else:
                check(
                    not any(record[k] for k in ("shown", "initial", "standalone", "fused")),
                    "Unreleased account credited",
                )
        present = bool(seen.intersection(baseline))
        if present:
            status = "visible"
        elif seen:
            status = "outside"
        else:
            status = "supplement" if diagnostic["records"] else "unresolved"
        check(diagnostic["status"] == status, "Incorrect missing-source classification")
        totals[status] += 1
        graded = seen | earlier[q]
        for arm in (released[q], parent[q]):
            graded.update(arm["checked"], arm["standard"])
        for name in ("standard", "fixed"):
            graded.update(historical[q][name]["offered"])
        check(
            trials[q]["current"]["keys"] == baseline and trials[q].keys() == counts.keys(),
            "Ranking baseline changed",
        )
        for name, entry in trials[q].items():
            seq = entry["keys"]
            check(
                len(set(seq)) == len(seq) <= len(baseline) and 0 < entry["characters"] <= 11500,
                "Invalid candidate budget",
            )
            matches = [i for i, k in enumerate(seq, 1) if k in seen]
            d = dict(
                seen=bool(matches),
                gained=bool(matches) and not present,
                lost=present and not matches,
                positions=len(seq),
                characters=entry["characters"],
                ungraded=len(set(seq) - graded),
                changed=len(set(seq) - set(baseline)),
            )
            check(
                dict(d, matching=matches) == scores["cases"][q][name], "Unverified ranking result"
            )
            counts[name].update(d)
    check(used == votes.keys() and dict(totals) == supply["totals"], "Omitted historical positives")
    check(counts == scores["counts"], "Different ranking totals")
    print("Historical locations", dict(totals))
    print("Known direct coverage", {k: c["seen"] for k, c in counts.items()})


def coverage(report, questions):
    editions = read(DATA / "editions.json") | read(DATA / "transfer-lists.json")
    check(
        len(questions) == 30 and set(editions) == {"v04", "v05", "same", "other"},
        "Expected 30 paired cases",
    )
    for arm, trial in editions.items():
        check(set(trial["cases"]) == set(questions), "Different evaluation set")
        for mode, max_size in (("standard", 10), ("checked", 24)):
            hits = []
            for q, row in questions.items():
                ranks = row["lists"][arm][mode]
                check(len(set(ranks)) == len(ranks) <= max_size, "Bad rank count")
                notes = [row["records"][k] for k in ranks]
                check([n["key"] for n in notes] == trial["cases"][q][mode], "Record order mismatch")
                for k, r in zip(ranks, notes, strict=True):
                    check(
                        digest([r["key"], r["game"], r["statement"]]) == k,
                        "Different reviewed text",
                    )
                    check(
                        r["first"] != "direct" or r["second"] is not None, "Missing secondary vote"
                    )
                direct = any(r["first"] == r["second"] == "direct" for r in notes)
                check(
                    report["comparison"]["editions"][arm][mode]["cases"][q]["direct"] == direct,
                    "Unpaired direct vote",
                )
                if direct:
                    hits.append(q)
            check(
                len(hits) == report["comparison"]["editions"][arm][mode]["counts"]["direct"],
                "Hit count",
            )
            print(arm, mode, len(hits), "/ 30", ",".join(hits))
    for mode in ("standard", "checked"):

        def pairs(arm, mode=mode):
            return {(q, t) for q, item in questions.items() for t in item["lists"][arm][mode]}

        prior, later = pairs("v04"), pairs("v05")
        for stage, pool in (("entered", later - prior), ("displaced", prior - later)):
            rows = [questions[q]["records"][k] for q, k in pool]
            summary = report["release"]["shifts"][mode][stage]
            check(
                len(rows) == summary["pairs"]
                and sum(t["first"] == t["second"] == "direct" for t in rows) == summary["direct"]
                and sum(t["first"] != "none" for t in rows) == summary["related"],
                "Displacement mismatch",
            )


def makers(report, questions):
    seed = read(DATA / "handoff-seed.json")
    ordered = sorted(questions, key=lambda q: digest([seed, "assign", q])[:14])
    p = {}
    for i in range(2):
        ballots = table(f"handoff-{i}/answers.tsv")
        subsets = [
            json.loads(line)
            for line in (DATA / f"handoff-{i}/panel.jsonl").read_bytes().splitlines()
        ]
        check(len(subsets) == len(ballots) == 30, "Incomplete reader input")
        for row, item in zip(ballots, subsets, strict=True):
            check(row["id"] == item["id"] and row["id"] not in p, "Invalid ballot identity")
            p[row["id"]] = (row, item)
    for j, q in enumerate(ordered):
        d = questions[q]
        for a, name in enumerate(("v04", "v05")):
            uid = digest([seed, "order", (a + j) % 2, q])[:14]
            row, group = p[uid]
            seq = d["lists"][name]["checked"]
            check(
                group["question"] == d["question"] and len(group["accounts"]) == len(seq),
                "Wrong request",
            )
            for i, k in enumerate(seq):
                r = d["records"][k]
                check(
                    group["accounts"][i]
                    == {"slot": i + 1, "game": r["game"], "statement": r["statement"]},
                    "Wrong offer",
                )
            choice = report["selection"]["editions"][name]["cases"][q]
            n = int(row["slot"])
            check(
                0 <= n <= len(seq) and n == choice["slot"] and choice["fit"] == row["fit"],
                "Different selection",
            )
            info = d["records"][seq[n - 1]] if n else None
            check(choice["key"] == (info["key"] if info else None), "Revision mismatch")
            check(
                choice["direct"] == bool(info and info["first"] == info["second"] == "direct"),
                "Maker awarded own credit",
            )
    for arm, view in report["selection"]["editions"].items():
        check(
            sum(v["direct"] for v in view["cases"].values()) == view["totals"]["direct"],
            "Selection mismatch",
        )
        print("Maker", arm, view["totals"]["direct"], "direct choices out of 30")
    before, after = 0, 0
    for q, d in questions.items():
        first = report["selection"]["editions"]["v04"]["cases"][q]
        old = d["lists"]["v04"]["checked"]
        new = d["lists"]["v05"]["checked"]
        key = old[first["slot"] - 1] if first["slot"] else None
        repeat = [*new[:-1], key] if key and key not in new else new
        before += int(key in new)
        after += int(key in repeat)
        for seq, stage in ((new, "before"), (repeat, "after")):
            positives = [d["records"][k] for k in seq]
            check(
                report["revisit"]["cases"][q][stage]["direct"]
                == any(t["first"] == t["second"] == "direct" for t in positives),
                "Unverified carryover",
            )
    totals = report["revisit"]["totals"]
    check((before, after) == (totals["before_selected"], totals["after_selected"]), "Lost repeat")


def actions(report):
    rows = table("actions.tsv")
    check(len({(r["wave"], r["id"]) for r in rows}) == len(rows), "Duplicate passage")
    for group, expected in report["losses"]["strata"].items():
        counts = Counter()
        for wave in ("coverage", "depth"):
            intake = read(DATA / f"action-counts-{wave}.json")["strata"][group]
            counts["passages"] += sum(intake.values())
            subset = [r for r in rows if r["group"] == group and r["wave"] == wave]
            check(len(subset) == intake["supported"], "Missing model approval")
            for r in subset:
                counts["approved"] += 1
                issue = next(
                    (
                        axis
                        for axis in ("support", "useful", "fields")
                        if any(r[s + "_" + axis] != "1" for s in "ab")
                    ),
                    "full",
                )
                counts[issue] += 1
                check(
                    bool(r["later_a"] and r["later_b"]) == (issue == "full"),
                    "Missing response check",
                )
                counts["response"] += int(r["later_a"] == r["later_b"] == "response")
        check(dict(counts) == expected, "Intake count drift")
        print(group, counts["passages"], "passages", counts["response"], "responses")
    rows = table("passages.tsv")
    check(len(rows) == 720, "Expected 20 x 36 development passages")
    for name, total in report["losses"]["passages"]["stages"].items():
        subset = [r for r in rows if r[name] == "1"]
        check(
            len(subset) == total["passages"]
            and sorted({r["question"] for r in subset if r["fit"] == "direct"}) == total["direct"],
            "Passage funnel mismatch",
        )


def designs(report):
    originals = report["original_design"]
    packets = lines("prior/design-panel.jsonl")
    assignment = read(DATA / "prior/design-assignment.json")
    check(
        sha((DATA / "prior/design-panel.jsonl").read_bytes()) == assignment["sha256"],
        "Different original draft panel",
    )
    drafts = read(DATA / "design-cases.json")
    check(len(packets) == len(drafts) == 18, "Wrong design task count")
    axes = ("legal", "single", "decision", "metric")
    for grader in "ab":
        grades = table(f"prior/design-{grader}.tsv")
        order = [(p, s) for p in packets for s in "ABC"]
        for (packet, slot), grade in zip(order, grades, strict=True):
            q = packet["id"]
            arm = assignment["cases"][q][slot]
            proposal = packet["answers"][slot]
            check(
                (q, slot) == (grade["id"], grade["slot"]) and proposal == drafts[q]["answers"][arm],
                "Wrong original proposal",
            )
            check(all(grade[k] in ("0", "1") for k in axes), "Nonbinary design grade")
            marks = {k: grade[k] == "1" for k in axes}
            check(bool(proposal) or not any(marks.values()), "Credit for an unavailable draft")
            check(
                originals[grader][arm][q] == dict(marks, passed=all(marks.values())),
                "Altered original grades",
            )
    for side in "ab":
        decode = read(DATA / f"design-{side}/decode.json")
        choices = table(f"design-{side}/decisions.tsv")
        check(len(choices) == len(decode) == 18, "Missing design decision")
        for packet, row in zip(lines(f"design-{side}/panel.jsonl"), choices, strict=True):
            d = decode[row["id"]]
            task = drafts[d["question"]]
            check(
                packet["id"] == row["id"]
                and task["request"] == packet["request"]
                and packet["options"]
                == [
                    {"slot": i, "proposal": task["answers"][name]}
                    for i, name in enumerate(d["options"], 1)
                ],
                "Different maker input",
            )
            check(
                row["ready"] in ("0", "1") and row["slot"] in ("0", "1", "2", "3"),
                "Invalid decision",
            )
            if row["slot"] == "0":
                check(row["ready"] == "0" and not any(task["answers"].values()), "Skipped draft")
            else:
                check(packet["options"][int(row["slot"]) - 1]["proposal"], "Missing proposal")
        for grader in "ab":
            legal = passed = ready = 0
            decoded = set()
            for row in choices:
                d = decode[row["id"]]
                q = d["question"]
                decoded.add(q)
                opt = d["options"][int(row["slot"]) - 1] if int(row["slot"]) else None
                choice = report["design"][side][grader]["cases"][q]
                check(
                    choice["choice"] == opt and choice["ready"] == (row["ready"] == "1"),
                    "Selection changed",
                )
                if choice["ready"]:
                    ready += 1
                    marks = originals[grader][opt][q]
                    legal += int(marks["legal"])
                    passed += int(all(marks[a] for a in ["legal", "single", "decision", "metric"]))
            counts = report["design"][side][grader]["counts"]
            check(
                len(decoded) == 18
                and (ready, legal, passed) == (counts["ready"], counts["legal"], counts["passed"]),
                "Design score drift",
            )
            print(
                "Design maker",
                side,
                "reader",
                grader,
                ready,
                "ready",
                legal,
                "legal",
                passed,
                "passes out of 18",
            )


def responses(report):
    for study in ("development", "prospective"):
        raw = read(DATA / f"response-{study}.json")
        assigned = read(DATA / f"{study}-facts-assignment.json")
        check(
            sha((DATA / f"{study}-facts-panel.jsonl").read_bytes()) == assigned["sha256"],
            "Changed historical answers",
        )
        for reader, results in report["responses"][study].items():
            by_arm = {
                (t["id"], assigned["cases"][t["id"]][t["slot"]]): t
                for t in table(f"{study}-facts-{reader}.tsv")
            }
            for data in results["strategies"].values():
                passes = calls = unsupported = 0
                for q, entry in data["cases"].items():
                    answer = raw[q][entry["arm"]]
                    mark = by_arm[q, entry["arm"]]
                    passes += int(
                        mark["fit"] == "direct"
                        and mark["grounded"] == "1"
                        and bool(answer["cited"])
                    )
                    unsupported += int(mark["grounded"] != "1")
                    calls += len(
                        {
                            x["input_sha256"]
                            for label in entry["read"]
                            for x in raw[q][label]["receipts"]
                        }
                    )
                c = data["counts"]
                check(
                    (passes, calls, unsupported) == (c["passed"], c["calls"], c["unsupported"]),
                    "Answer score drift",
                )


def main():
    integrity()
    frozen_methods()
    results = read(ROOT / "results.json")
    questions = read(ROOT / "cases.json")
    rank_diagnostics(questions, source_grades(questions))
    coverage(results, questions)
    makers(results, questions)
    actions(results)
    designs(results)
    responses(results)
    print("All principal comparisons verified. No external connection or provider required.")


if __name__ == "__main__":
    main()
