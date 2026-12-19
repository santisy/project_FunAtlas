"""Audit syntax and possible condition leakage without replacing any original grade."""

import json
import re
from collections import Counter

from scripts.companion import precedent

from . import comparison as cm
from .conditional import unpack
from .meter import HERE, read
from .recheck import replies


def audit():
    doc = unpack(HERE / "comparison.json.gz")
    answers = replies(doc)
    study = read(HERE / "comparison-results.json")
    if cm.summarize(doc["inputs"], answers) != study:
        raise ValueError("Changed study.")
    totals = {k: Counter() for k in cm.ARMS}
    complete = Counter()
    for case, r in zip(doc["inputs"]["rows"], study["items"], strict=True):
        if all(r[k]["status"] == "answered" for k in cm.ARMS):
            complete.update(
                dict(
                    n=1,
                    memory=int(r["memory"]["useful"]),
                    library=int(r["library"]["useful"]),
                    useful_and_supported=int(r["library"]["useful"] and r["library"]["supported"]),
                )
            )
        for arm in cm.ARMS:
            raw = answers["cm-" + arm, r["id"]]
            saved, item = cm.candidate(case, arm, raw)
            count = totals[arm]
            if saved != r[arm]["status"]:
                raise ValueError("Changed answer validity.")
            if item:
                prose = json.dumps(item["comparison"], ensure_ascii=False)
                count["labels_in_graded_prose"] += int(bool(re.search(r"\bR\d+\b", prose)))
                count["original"] += 1
            normalized = precedent.transport(raw)
            if arm == "memory":
                parsed = cm.validated(cm.Recall, normalized)
            else:
                parsed = precedent.decode(raw, len(case["notes"]))
            if parsed and parsed.example:
                count["readable_now"] += 1
                if not item:
                    count["ungraded"] += 1
            else:
                count["still_invalid"] += 1
            if item and normalized.content != raw.content:
                raise ValueError("A graded answer changed.")
    delta = study["totals"]["library"]["useful"] - study["totals"]["memory"]["useful"]
    return dict(
        assigned=study["assigned"],
        by_arm=totals,
        complete_pairs=complete,
        difference_in_passing_counts=[
            delta - totals["memory"]["ungraded"],
            delta + totals["library"]["ungraded"],
        ],
        interpretation="Range if the recoverable answers have unknown outcomes. The original grades are unchanged.",
    )


if __name__ == "__main__":
    print(json.dumps(audit(), indent=2))
