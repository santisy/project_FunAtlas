"""Reapply only the citation boundary to actual past turns, including regressions."""

from collections import Counter

from funatlas.studio import snapshot
from funatlas.studio.advisor import AdviceV5
from funatlas.studio.source_boundary import enforce

from .bench import ROOT, read, write
from .panels import fingerprint

STUDIES = ("original", "confirm", "replicate", "bridge")


def evaluate():
    counts = Counter()
    attempts = {}
    pack = snapshot.load().pack
    for name in STUDIES:
        trials = read(ROOT / name / "results.json")
        ratings = read(
            ROOT / ("original-qa" if name == "original" else name + "-source") / "scores.json"
        )["grades"]
        for q, arms in trials.items():
            for a, trial in arms.items():
                for t, raw in enumerate(trial["turns"]):
                    counts["total"] += 1
                    if raw["error"]:
                        counts["tool_errors"] += 1
                        continue
                    data = AdviceV5.model_validate(raw["result"])
                    after, boundary = enforce(pack, data)
                    if (
                        data.receipts != after.receipts
                        or data.turn != after.turn
                        or data.grounding != after.grounding
                    ):
                        raise ValueError("Changed ledger, scope or history")
                    key = f"{name}/{q}/{a}/{t + 1}"
                    if not boundary:
                        if after != data:
                            raise ValueError("Changed a decision outside evidence mode")
                        counts["other_intent"] += 1
                        continue
                    if t != 0 or q not in ratings:
                        raise ValueError("Unexpected evidence question")
                    grade = ratings[q][a]
                    counts[boundary.state] += 1
                    receipt = boundary.model_dump(mode="json")
                    if boundary.state == "attached":
                        if (
                            data != after
                            or [r.key for r in data.references] != boundary.inspect_evidence.keys
                        ):
                            raise ValueError("A cited response changed")
                        counts["attached_risk"] += int(grade["unsafe"])
                    else:
                        if (
                            after.status != "insufficient"
                            or after.references
                            or after.mechanism
                            or after.experiment
                        ):
                            raise ValueError("Uncited answer left as a supported claim")
                        if after.memory == data.memory and after.memory:
                            raise ValueError("Retained generated memory on an unbound response")
                        counts["withheld_unsafe"] += int(grade["unsafe"])
                        counts["withheld_useful"] += int(grade["useful"])
                    attempts[key] = dict(
                        before=fingerprint(raw["result"]),
                        citation_check=receipt,
                        prior_grade=grade,
                        answer=after.answer,
                        changed=after.answer != data.answer,
                    )
    return dict(summary=dict(counts), rows=attempts)


if __name__ == "__main__":
    value = evaluate()
    write(ROOT / "boundary.json", value)
    print(value["summary"])
