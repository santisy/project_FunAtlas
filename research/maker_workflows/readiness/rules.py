"""Pre-answer policies. No target, grade, question text or hidden task labels."""

from collections import Counter, defaultdict
from random import Random

from research.maker_workflows.architecture.common import check

ARMS = ("M24", "M96", "C96")
STRATEGIES = (
    "M24 all",
    "M24 ready",
    "C96 all",
    "C96 ready",
    "M96 all",
    "M96 ready",
    "M96 overlap",
    "M96 agreement",
)


def rules(inputs):
    """Expose only sight of the eight IDs and a categorical subjective signal."""
    check(set(inputs) == set(ARMS), "Methods")
    marked = {}
    for arm, r in inputs.items():
        check(
            set(r) == {"keys", "valid", "ready"} and r["ready"] in ("0", "1", "2"),
            "Unexpected input",
        )
        ids = r["keys"]
        check(len(ids) == len(set(ids)) == (8 if r["valid"] else 0), "Bad prefix")
        marked[arm + " all"] = bool(r["valid"])
        marked[arm + " ready"] = bool(r["valid"] and r["ready"] == "2")
    shared = marked["M96 ready"] and marked["C96 ready"]
    choices = set(inputs["M96"]["keys"][:2])
    other = inputs["C96"]["keys"]
    marked["M96 overlap"] = shared and choices <= set(other)
    marked["M96 agreement"] = shared and choices == set(other[:2])
    return marked


def summarize(rows, *, interval=False):
    """One item per question, in the full denominator whether signalled or not."""
    acc = Counter()
    authors = defaultdict(Counter)
    for author, valid, signalled, first, second, complete in rows:
        check(valid or not (first or second or signalled), "Positive without a selection")
        both = first and second
        vals = dict(
            n=1,
            valid=int(valid),
            accepted=int(both),
            signalled=int(signalled),
            agreed_signals=int(both and signalled),
            unconfirmed=int(signalled and not both),
            missed=int(both and not signalled),
            split=int(first != second),
            left=int(first),
            right=int(second),
            left_signals=int(first and signalled),
            right_signals=int(second and signalled),
            full_with_signal=int(complete and signalled),
            full_without_signal=int(complete and not signalled),
        )
        acc.update(vals)
        authors[author].update(vals)
    check(
        acc["n"] == len(rows) > 0
        and acc["signalled"] == acc["agreed_signals"] + acc["unconfirmed"],
        "Invalid rate",
    )
    check(acc["missed"] + acc["agreed_signals"] == acc["accepted"], "Lost positives")
    result = dict(
        acc,
        precision=acc["agreed_signals"] / acc["signalled"] if acc["signalled"] else None,
        retention=acc["agreed_signals"] / acc["accepted"] if acc["accepted"] else None,
    )
    if interval:
        check(len(authors) == 25 and len(rows) == 300, "Natural group only")
        rng = Random(90015)
        names = sorted(authors)
        pairs = [(authors[k]["agreed_signals"], authors[k]["signalled"]) for k in names]
        precisions = []
        for _ in range(10_000):
            good, total = map(sum, zip(*rng.choices(pairs, k=len(pairs)), strict=True))
            precisions.append(good / total if total else 0)
        precisions.sort()
        leave = {}
        for i, k in enumerate(names):
            hits = acc["accepted"] - authors[k]["accepted"]
            leave[i + 1] = (
                (acc["agreed_signals"] - authors[k]["agreed_signals"]) / hits if hits else None
            )
        result.update(
            precision_interval=[precisions[249], precisions[9749]], retention_omitting=leave
        )
        result["candidate"] = bool(
            acc["signalled"] >= 30
            and result["precision"] >= 0.9
            and result["retention"] is not None
            and result["retention"] >= 0.80
            and precisions[249] >= 0.80
            and all(v is not None and v >= 0.75 for v in leave.values())
        )
    return result
