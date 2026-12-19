"""Associate each repeated match with its own review, independently of retrieval method."""

from __future__ import annotations

from collections import Counter, defaultdict

from ..secondary import rank, require


def worksheet(outcomes, pieces):
    origins = {(r["app"], r["document"]): i for i, r in enumerate(pieces) if r["anchor"]}
    groups = defaultdict(set)
    for q, row in outcomes["decisions"].items():
        for part, i in row["arms"].items():
            if row["hit"][part]:
                r = pieces[i]
                require(r["app"] == row["app"], "Wrong game")
                groups[q, origins[r["app"], r["document"]]].add(i)
    pairs = []
    for (q, i), ids in sorted(groups.items(), key=lambda p: rank("source-audit", p[0])):
        selected = sorted(ids - {i}, key=lambda n: rank("source-detail", [q, n]))
        pairs.append(dict(rule=q, original=i, selected=selected, matched=i in ids))
    require(
        Counter(outcomes["decisions"][r["rule"]]["group"] for r in pairs)
        == {"gap": 45, "reference": 80}
        and sum(len(r["selected"]) + r["matched"] for r in pairs) == 160,
        "Changed source audit",
    )
    return pairs
