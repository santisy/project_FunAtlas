"""Decision-level follow-up. Only original attributed statements reach the maker."""

from __future__ import annotations

import argparse

from funatlas.flash import request_digest

from .. import decisions, masked
from ..common import ask, check, digest, fingerprint, parse, read, save, seal, sort_key
from ..meter import dispatch, display
from ..reading import grades
from .corpus import HERE, ROOT
from .full_fit import data

PROMPTS = ROOT / "application.json"
VOTES = ROOT / "application-ballots.json"
FAITH = ROOT / "application-use.json"
BLIND = ROOT / "blind-application.json"
LABELS = HERE / "application.tsv"

COMPARATORS = ("unaided", "first")
ROUTES = {"selected": "review_literal", "first": "literal"}
ROLES = dict(
    player="One player's account", developer="A developer announcement", rule="A wiki rule summary"
)


def schedule():
    docs, tasks, selected = data()
    valid = {q for q, t in tasks.items() if t["status"] == "ok"}
    check(valid == set(selected), "Treatment population differs")
    cases = {}
    for q, t in tasks.items():
        r = {}
        for condition, lookup in ROUTES.items():
            key = selected.get(q, {}).get(lookup)
            if key:
                item = docs[key]
                check(item["allowed"], "Inadmissible statement")
                r[condition] = dict(
                    key=key,
                    app=item["app"],
                    role=item["role"],
                    report=ROLES[item["role"]] + ". " + item["text"],
                )
            else:
                r[condition] = None
        cases[q] = dict(t, reports=r)
    return cases


def baseline(cases):
    jobs = {
        q: decisions.make_body(r, {}, "unaided") for q, r in cases.items() if r["status"] == "ok"
    }
    # Do not rely on an unverified copy of a previous prediction.
    frozen = read(decisions.ANSWERS)
    answers = {q: decisions.decode(parse(reply)) for q, reply in dispatch("maker", jobs).items()}
    check(
        all(answers[q] and answers[q] == frozen[q]["unaided"] for q in jobs),
        "Stored answer or its input changed",
    )
    return answers


def request(case, arm):
    report = case["reports"][arm]
    return decisions.make_body(case, dict(original=report["report"]), "original")


def generate(cases, live):
    base = baseline(cases)
    jobs = {
        (q, arm): request(r, arm) for q, r in cases.items() for arm in ROUTES if r["reports"][arm]
    }
    seal(
        "use01-proposals",
        protocol=fingerprint(HERE / "outcomes.md"),
        source=fingerprint(HERE / "outcomes.py"),
        controls=fingerprint(decisions.HERE / "decisions.py"),
        projects=digest(cases),
        unaided=digest(base),
        requests=digest({q + "_" + a: request_digest(v) for (q, a), v in jobs.items()}),
    )
    replies = dispatch("apply", jobs, live=live, workers=8)
    answers = {q: dict.fromkeys(["unaided", *ROUTES], base.get(q)) for q in cases}
    for (q, arm), r in replies.items():
        answers[q][arm] = decisions.decode(parse(r))
    save(PROMPTS, answers)
    print(seal("use02-results", answers=digest(answers)))
    print(len(jobs), "items", len(set(request_digest(v) for v in jobs.values())), "unique")
    display()


def sides(q, opponent, turn, salt="judge"):
    check(opponent in COMPARATORS and turn in (0, 1), "Bad comparison")
    flip = int(sort_key("policy-" + salt, [q, opponent])[:8], 16) % 2
    return ("selected", opponent) if flip == turn else (opponent, "selected")


def changed(row, other):
    a, b = row["selected"], row[other]
    return not a or not b or decisions.visible(a) != decisions.visible(b)


def jobs_for(cases, answers):
    ballots = {q: {arm: [] for arm in COMPARATORS} for q in cases}
    jobs = {}
    for q, r in cases.items():
        row = answers[q]
        for m in COMPARATORS:
            if not (row[m] and row["selected"]):
                continue
            if not changed(row, m):
                ballots[q][m] = ["identical"]
                continue
            for turn in (0, 1):
                a, b = sides(q, m, turn)
                jobs[q, m, turn] = decisions.judge_body(r["question"], row[a], row[b])
    return jobs, ballots


def evaluate(cases, live):
    jobs, votes = jobs_for(cases, read(PROMPTS))
    seal("use03-ballots", judges=digest([[i, request_digest(v)] for i, v in jobs.items()]))
    for (q, m, turn), reply in dispatch("apply-review", jobs, live=live, workers=8).items():
        votes[q][m].append(decisions.ballot(parse(reply), sides(q, m, turn)))
    save(VOTES, votes)
    print(len(jobs), seal("use04-votes", ballots=digest(votes)))
    display()


def faith(cases, live):
    answers = read(PROMPTS)
    jobs = {
        q: ask(
            decisions.READER,
            dict(
                project=r["question"],
                reports=[r["reports"]["selected"]["report"]],
                proposal=answers[q]["selected"],
            ),
            132,
        )
        for q, r in cases.items()
        if r["reports"]["selected"] and answers[q]["selected"]
    }
    seal("use05-faith", requests=digest([[q, request_digest(v)] for q, v in jobs.items()]))
    out = {
        q: decisions.check_use(parse(r), "original")
        for q, r in dispatch("apply-use", jobs, live=live, workers=8).items()
    }
    save(FAITH, out)
    print(len(jobs), seal("use06-reading", judgments=digest(out)))
    display()


def sample(cases, answers):
    seen = {q for q, _, _ in masked.choose({q: dict(t, group="primary") for q, t in cases.items()})}
    chosen = []
    for _ in range(30):
        for m in COMPARATORS:
            options = [
                q
                for q, r in cases.items()
                if q not in seen and r["status"] == "ok" and changed(answers[q], m)
            ]
            if not options:
                continue
            q = min(options, key=lambda q: sort_key("apply-read", [m, q]))
            seen.add(q)
            chosen.append((q, m, sides(q, m, 0, salt="alternate")))
    return sorted(chosen, key=lambda r: sort_key("apply-order", r[0]))


def panel(cases):
    answers = read(PROMPTS)
    keys = sample(cases, answers)
    result = []
    for i, (q, _, order) in enumerate(keys, 1):
        line = [str(i) + " " + cases[q]["question"]]
        for label, arm in zip("AB", order, strict=True):
            item = answers[q][arm]
            line.append(label + " " + (" ".join(decisions.visible(item).values()) if item else "-"))
        result.append("\n".join(line))
    save(BLIND, result)
    print(seal("use-read-01", keys=digest(keys), masked=digest(result)))
    return keys


def read_panel(cases):
    keys = panel(cases)
    labels = grades(LABELS, len(keys), ("A", "B", "tie", "missing"))
    seal("use-read-02", marks=digest(labels))
    answers = read(PROMPTS)
    readings = {}
    for i, (q, m, order) in enumerate(keys, 1):
        value = labels[i][0]
        check((value == "missing") == any(not answers[q][a] for a in order), "Bad blank")
        verdict = {"A": order[0], "B": order[1]}.get(value, value)
        readings[q] = dict(other=m, winner=verdict, slot=i)
    return readings


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("make", "judge", "fidelity", "blind", "read"))
    parser.add_argument("--live", action="store_true")
    args = parser.parse_args()
    steps = {"make": generate, "judge": evaluate, "fidelity": faith}
    if args.stage in steps:
        steps[args.stage](schedule(), args.live)
    elif args.stage == "read":
        print("Read", len(read_panel(schedule())))
    else:
        print("Masked", len(panel(schedule())))
