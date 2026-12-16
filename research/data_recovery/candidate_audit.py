"""Seal blind claim assessments for the single-topic workflow entirely outside construction."""

from .claim_audit import sample
from .decision_pass import PRIVATE, load
from .run import read_lines


def prepare():
    source = {r["key"]: r["passage"] for r in load("confirm")}
    path = PRIVATE / "specific-confirm.jsonl"
    what = {"passed": [], "held": []}
    for row in read_lines(path):
        if "proposal" not in row:
            continue
        group = "passed" if "checked" in row else "held"
        key = row["key"]
        what[group].append(
            {"key": key, "passage": source[key], "card": row.get("checked", row["proposal"])}
        )
    sample(
        "operational",
        {"passed": (what["passed"], len(what["passed"])), "held": (what["held"], 36)},
        [path],
    )


if __name__ == "__main__":
    prepare()
