"""What can the old readings establish about a new order without grading incoming records?"""

from collections import Counter


def compare(questions, released, traces, history, facet_votes, lists):
    universe = set(questions)
    if any(set(raw) != universe for raw in (released, traces, history, lists)):
        raise ValueError("Each arm must contain the same questions")
    counts = {arm: Counter() for arm in ("current", "interleaved", "roles")}
    report = {}
    for q in sorted(universe):
        groups = lists[q]
        if set(groups) != set(counts):
            raise ValueError("Incomplete method set")
        baseline = released[q]["checked"]
        if groups["current"]["keys"] != baseline:
            raise ValueError("Baseline changed")
        case = questions[q]
        judged = set()
        for ed in ("v04", "v05"):
            for group in case["lists"][ed].values():
                judged.update(case["records"][i]["key"] for i in group)
        # Both older lists used the unchanged parent. No targeted additions.
        for arm in ("standard", "fixed"):
            judged.update(history[q][arm]["offered"])
        judged.update(facet_votes.get(q, ()))
        positives = {row["key"] for row in traces[q]["records"] if row["released"]}
        judged.update(positives)
        if any(
            case["records"][i]["first"] == case["records"][i]["second"] == "direct"
            and case["records"][i]["key"] not in positives
            for i in case["lists"]["v05"]["checked"]
        ):
            raise ValueError("Incomplete known positives")
        current = bool(positives.intersection(baseline))
        report[q] = {}
        for name, arm in groups.items():
            seq = arm["keys"]
            if (
                len(set(seq)) != len(seq)
                or len(seq) > len(baseline)
                or not 0 < arm["characters"] <= 11_500
            ):
                raise ValueError("Incompatible comparison budget")
            matching = [n for n, k in enumerate(seq, 1) if k in positives]
            unknown = set(seq) - judged
            record = dict(
                positions=len(seq),
                characters=arm["characters"],
                ungraded=len(unknown),
                seen=bool(matching),
                gained=bool(matching) and not current,
                lost=current and not matching,
                changed=len(set(seq) - set(baseline)),
            )
            counts[name].update(record)
            report[q][name] = dict(record, matching=matching)
    return dict(cases=report, counts={arm: dict(v) for arm, v in counts.items()})


def facet_keys(mapping):
    by_question = {}
    for items in mapping.values():
        for q, k in items:
            by_question.setdefault(q, set()).add(k)
    return by_question
