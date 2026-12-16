"""Count how far each sampled passage traveled, including every rejection."""

from collections import Counter
from itertools import accumulate, pairwise

STEPS = (
    "sampled",
    "proposed",
    "aligned",
    "supported",
    "fields",
    "admission",
    "precision",
    "passed",
    "published",
)
CHANNELS = ("review", "discussion", "announcement")


class Flow:
    def __init__(self, groups):
        self.cells = {
            group: {source: Counter() for source in CHANNELS} for group in sorted(set(groups))
        }

    def add(self, group, row, fields, admission, precision):
        key = row["key"]
        sample = row["sample"]
        if sample.startswith(("en-", "zh-")):
            source = "review"
        elif sample in ("discussion", "patch"):
            source = "discussion" if sample == "discussion" else "announcement"
        else:
            raise ValueError("Unclassified passage")
        flags = (
            True,
            row["assessment"] == "pass",
            row["alignment"] == "ok",
            row["entailment"] == "yes",
            key in fields,
            key in admission,
            key in precision,
            precision.get(key) == "pass",
            row["outcome"] == "published",
        )
        if len(flags) != len(STEPS) or any(b and not a for a, b in pairwise(flags)):
            raise ValueError("Passage skipped a screening step")
        self.cells[group][source][sum(flags)] += 1

    def summary(self):
        """Cumulative survival at each step from the last successful stage of each row."""
        result = {}
        for group in (*self.cells, "all"):
            block = {}
            rows = self.cells.values() if group == "all" else [self.cells[group]]
            for source in (*CHANNELS, "all"):
                counts = Counter()
                for row in rows:
                    counts.update(sum(row.values(), Counter()) if source == "all" else row[source])
                levels = range(len(STEPS), 0, -1)
                values = list(accumulate(counts[i] for i in levels))
                block[source] = dict(zip(STEPS, reversed(values), strict=True))
            result[group] = block
        return result
