"""Review shortlisted short accounts together with an unmarked sample of refusals."""

from .claim_audit import sample
from .decision_pass import PRIVATE, load
from .run import read_lines


def prepare():
    text = {r["key"]: r["passage"] for r in load("confirm")}
    path = PRIVATE / "relation-trial.jsonl"
    parts = {"passed": [], "held": []}
    for r in read_lines(path):
        if "proposal" in r:
            parts["passed" if "checked" in r else "held"].append(
                {
                    "key": r["key"],
                    "passage": text[r["key"]],
                    "card": r.get("checked", r["proposal"]),
                }
            )
    sample(
        "short",
        {"passed": (parts["passed"], len(parts["passed"])), "held": (parts["held"], 30)},
        [path],
    )


if __name__ == "__main__":
    prepare()
