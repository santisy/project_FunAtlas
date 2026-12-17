"""Independent endpoint verification, paired comparisons, and disagreement diagnostics."""

from __future__ import annotations

from collections import Counter
from itertools import combinations
from statistics import mean

from . import outcomes, roles
from .commit import verify
from .common import BASE, check, digest, fingerprint, read, save
from .overlap import ARCHIVE, matches
from .requests import FAMILIES, HOME

DEST = BASE / "analysis"
READERS = ("left", "right")


def validate():
    key = verify()
    files = read(HOME / "requests.json")
    check(all(fingerprint(HOME / path) == value for path, value in files.items()), "Changed issue")
    for family in FAMILIES:
        folder = HOME / family
        proof = read(folder / "verification.json")
        check(
            proof["requests"] == digest(files)
            and proof["verified"]
            and proof["result"] == fingerprint(folder / "result/sources.json"),
            "Source verification failed",
        )
    check(read(DEST / "roles.json")["lock"] == key, "Verify all role packets")
    return key


def exposures(tasks, sources):
    windows = {}
    for q, t in tasks.items():
        item = sources.get(q, {})
        first = item.get("first", [])
        arms = {}
        for a in roles.arms(t):
            if a == "H":
                window = dict(shown=first[:8], considered=first[:8])
            elif a == "U" or not first:
                window = dict(shown=[], considered=[])
            else:
                r = item["arms"][a]
                window = dict(shown=r["keys"], considered=first + r["additional"]["keys"])
            seen, queue = window["shown"], window["considered"]
            check(
                set(seen) <= set(queue)
                and len(set(seen)) == len(seen) <= 8
                and len(set(queue)) == len(queue) <= 24,
                "Exposure mismatch",
            )
            arms[a] = window
        windows[q] = arms
    return windows


def groups(tasks):
    def unit(t):
        if t["family"] == "natural":
            return "practical" if roles.design(t) else "open"
        return "pairs" if t["family"] == "controls" else "stress"

    return {
        name: [q for q, t in tasks.items() if unit(t) == name]
        for name in ("open", "practical", "pairs", "stress")
    }


def agreements(pairs):
    """Unweighted Cohen kappa and all off-diagonal counts."""
    tab = Counter(pairs)
    x, y = Counter(), Counter()
    for (a, b), n in tab.items():
        x[a] += n
        y[b] += n
    n = sum(tab.values())
    match = sum(v for (a, b), v in tab.items() if a == b)
    marginal = sum(x[key] * y[key] for key in x)
    return dict(
        n=n,
        match=match,
        kappa=round((n * match - marginal) / (n * n - marginal), 6) if n * n != marginal else None,
        tab={str(a) + "/" + str(b): k for (a, b), k in sorted(tab.items())},
    )


def agreement(tasks, evidence, ranks):
    out = {}
    for label, qs in groups(tasks).items():
        ids = [q for q in qs if tasks[q]["question"]]
        letters = roles.arms(tasks[qs[0]])
        out[label] = {}
        for a in letters:
            data = {}
            for name in ("support", "error"):
                data[name] = agreements(tuple(v[q][a][name] for v in evidence) for q in ids)
            if label == "practical":
                for name in ("legal", "test"):
                    data[name] = agreements(tuple(v[q][a][name] for v in ranks) for q in ids)
            out[label][a] = data
        if label == "practical":
            for a, b in combinations(letters, 2):
                marks = []
                for q in ids:
                    votes = []
                    for p in ranks:
                        s = p[q][a]["rank"] - p[q][b]["rank"]
                        votes.append((s > 0) - (s < 0))
                    marks.append(tuple(votes))
                out[label][a + b] = agreements(marks)
    return out


def sensitive(tasks, result, risk, evidence, answers):
    authors = {q: t["author"] for q, t in tasks.items()}
    sets = groups(tasks)
    flagged = {q for q, f in risk.items() if any(row["exact"] or row["near"] for row in f.values())}
    detail = {}
    for k in result["primary"]:
        label, methods = k.split("/")
        a, b = methods
        qs = sets[label]
        contrast = result["contrasts"][k]
        positive = set(contrast["gains"])
        negative = set(contrast["regressions"])
        deltas = {q: int(q in positive) - int(q in negative) for q in qs}
        info = dict(
            overlap=len(set(qs) & flagged),
            neutralized=outcomes.pair(
                {q: 0 if q in flagged else s for q, s in deltas.items()}, authors
            ),
            omitted=outcomes.pair({q: s for q, s in deltas.items() if q not in flagged}, authors),
            leave_one_author_out={
                j: outcomes.pair({q: d for q, d in deltas.items() if authors[q] != j}, authors)
                for j in sorted({authors[q] for q in qs})
            },
        )
        if label == "open":
            strict = {}
            just_reader = [{}, {}]
            for q in qs:
                votes = []
                for i, side in enumerate(evidence):
                    enough = 1 if tasks[q]["kind"] == "personal" else 2

                    def complete(arm, side=side, q=q, enough=enough):
                        m = side[q][arm]
                        return int(
                            m["support"] == "C"
                            and m["error"] == "0"
                            and len(set(answers[q][arm]["refs"].values())) >= enough
                        )

                    vote = complete(b) - complete(a)
                    just_reader[i][q] = vote
                    votes.append(vote)
                strict[q] = votes[0] if votes[0] == votes[1] else 0
            info["unanimous_difference"] = outcomes.pair(strict, authors)
            info["one_reader"] = [outcomes.pair(v, authors) for v in just_reader]
        detail[k] = info
    return detail


def difference(tasks, windows, answers):
    """Distinguish a new slate from a new answer. Arm overlap is expected."""
    data = {}
    for label, qids in groups(tasks).items():
        qs = [q for q in qids if tasks[q]["question"]]
        summary = {}
        for a, b in combinations(roles.arms(tasks[qs[0]]), 2):
            d = []
            same = Counter()
            for q in qs:
                i, j = (windows[q][arm] for arm in (a, b))
                same["identical_considered"] += set(i["considered"]) == set(j["considered"])
                same["identical_shown"] += set(i["shown"]) == set(j["shown"])
                left, right = (answers[q][arm] for arm in (a, b))
                same["identical_text"] += left["text"] == right["text"]
                same["identical_cited"] += set(left["refs"].values()) == set(right["refs"].values())
                d.append(len(set(j["shown"]) - set(i["shown"])))
                if set(i["shown"]) == set(j["shown"]):
                    check(left == right, "Writer differs under identical evidence")
            summary[a + b] = dict(n=len(qs), added=round(mean(d), 4), **same)
        data[label] = summary
    return data


def report():
    key = validate()
    tasks, sources = roles.tables()
    windows = exposures(tasks, sources)
    answers = read(HOME / "answers.json")
    evidence = [read(HOME / f"{who}-evidence-ratings.json") for who in READERS]
    ranks = [read(HOME / f"{who}-practical-ratings.json") for who in READERS]
    targets = read(HOME / "controls/targets.json")
    for q, arms in answers.items():
        for name, result in arms.items():
            check(set(result["refs"].values()) <= set(windows[q][name]["shown"]), "Phantom claim")
    metrics = outcomes.metrics(tasks, answers, evidence, ranks, windows, targets)
    categories = outcomes.attribution(tasks, metrics, windows, answers, targets)
    error_counts = {}
    for label in ("open", "pairs"):
        ids = groups(tasks)[label]
        error_counts[label] = {
            a: dict(Counter(categories.get(q, {}).get(a, "unsubmitted") for q in ids))
            for a in "HABCD"
        }
    checks = matches(tasks, read(ARCHIVE)["hashes"])
    result = outcomes.decide(tasks, metrics)
    payload = dict(
        key=key,
        summary=result,
        agreement=agreement(tasks, evidence, ranks),
        attribution=error_counts,
        sensitivity=sensitive(tasks, result, checks, evidence, answers),
        differences=difference(tasks, windows, answers),
        raw=digest([metrics, categories, checks, windows]),
    )
    for name, value in (
        ("metrics", metrics),
        ("attribution", categories),
        ("windows", windows),
        ("overlap", checks),
        ("analysis", payload),
    ):
        save(DEST / (name + ".json"), value)
    print("Decision", result["recommend"], "checks", result["passed"], result["safe"])
    for name, prob in result["primary"].items():
        details = result["contrasts"][name]
        print(name, details["wins"], details["losses"], details["by_author"], prob)
    print("Frozen analysis", digest(payload))


if __name__ == "__main__":
    report()
