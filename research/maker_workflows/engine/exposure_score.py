"""Bound what the visible windows could support, separately from the answer assessments."""

from collections import Counter, defaultdict

from . import exposure as study
from .bench import ROOT, read
from .grades import pair, require
from .replication import save

ARMS = ("text", "anchored", "semantic", "hybrid", "two_pages", "hosted", "trial")
LIMITS = (1, 3, 8, 16)


def position(keys, relevant):
    return next((i for i, key in enumerate(keys, 1) if key in relevant), None)


def pool_grades():
    ids, readings = study.ballots()
    per_item = defaultdict(dict)
    same = Counter()
    for code, r in ids.items():
        slot = (r["q"], tuple(r["keys"]))
        side = r["side"]
        require(side not in per_item[slot], "Duplicate source vote")
        per_item[slot][side] = readings[side][code]
    scores = defaultdict(dict)
    for (q, keys), v in per_item.items():
        a, b = (v[s] for s in study.SIDES)
        same[a + " / " + b] += 1
        for key in keys:
            scores[q][key] = [a, b]
    return scores, dict(
        n=len(per_item),
        agree=sum(same[k + " / " + k] for k in ("direct", "partial", "none")),
        joint=dict(same),
    )


def supported(grades):
    return dict(
        direct={k for k, v in grades.items() if v == ["direct", "direct"]},
        useful={k for k, v in grades.items() if "none" not in v},
        a={k for k, v in grades.items() if v[0] == "direct"},
        b={k for k, v in grades.items() if v[1] == "direct"},
    )


def stage(union, seen, cited, answer):
    """A successful answer counts as such even if two other readers differ on its record."""
    if answer:
        return "answered" if cited else "readers_disagree"
    if not union:
        return "outside_observed_union"
    if not seen:
        return "outside_input"
    if not cited:
        return "unselected"
    return "answer_shortfall"


def reachability(groups, arms):
    def covers(which, n):
        return [x[which] is not None and x[which] <= n for x in groups]

    return {a: {str(n): pair(covers("anchored", n), covers(a, n)) for n in LIMITS} for a in arms}


def evaluate():
    examples, agreement = pool_grades()
    tasks = study.population()
    answers = read(ROOT / "agent-source/scores.json")["grades"]
    lists = read(study.OUT / "lists.json")
    cases = {}
    funnel = {a: Counter() for a in ("anchored", "hybrid", "hosted")}
    for q, t in tasks.items():
        view = lists[q]
        windows = view["windows"]
        if t["stratum"] == "target":
            placed = {a: position(keys, {t["target"]}) for a, keys in windows.items()}
            cases[q] = dict(target=placed)
            continue
        require(set(windows) == set(ARMS), "Missing method")
        require(
            set(examples[q]) == {k for keys in windows.values() for k in keys},
            "Incomplete opportunity grades",
        )
        relevant = supported(examples[q])
        ranks = {
            kind: {a: position(keys, items) for a, keys in windows.items()}
            for kind, items in relevant.items()
        }
        direct = relevant["direct"]
        fate = {}
        for a in funnel:
            mark = stage(
                bool(direct),
                ranks["direct"][a] is not None,
                bool(set(view["cited"][a]) & direct),
                answers[q][a]["direct"],
            )
            fate[a] = mark
            funnel[a][mark] += 1
        cases[q] = dict(**ranks, accepted=sorted(direct), fate=fate, grades=examples[q])
    hits = {}
    union = {}
    for kind in ("direct", "useful", "a", "b", "target"):
        rows = [r[kind] for r in cases.values() if kind in r]
        hits[kind] = reachability(rows, rows[0])
        union[kind] = sum(any(x is not None for x in row.values()) for row in rows)
    return dict(
        summary=dict(agreement=agreement, paired_vs_anchored=hits, union=union, stage=funnel),
        cases=cases,
    )


if __name__ == "__main__":
    output = evaluate()
    save(study.OUT / "score.json", output)
    data = output["summary"]
    for key in ("agreement", "stage", "union"):
        print(key, data[key])
    for kind, comps in data["paired_vs_anchored"].items():
        print(kind, {a: group["16"]["after"] for a, group in comps.items()})
