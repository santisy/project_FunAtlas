"""Attribute the locations of selected archival observations. Export counts and coarse paths only."""

from collections import Counter

from funatlas.studio.snapshot import load

from .archive import ix
from .cohort import immutable, read, require
from .contrast_search import context
from .paired_plan import BASE
from .provenance import lookup


def classify(parts):
    """Keep distinct outcomes. A match to another part of one document says little about the target."""
    labels = {record["path"] for record in parts}
    for key in ("published_same", "published_overlap", "published_elsewhere"):
        if key in labels:
            return key
    for direct in sorted(labels):
        if direct.startswith("queue_") and direct not in ("queue_overlap", "queue_disjoint"):
            return direct
    for key in (
        "queue_overlap",
        "queue_disjoint",
        "older_draw_prefix",
        "older_other_prefix",
        "untraced",
    ):
        if key in labels:
            return key
    raise ValueError("Unrecognized location")


def trace():
    pack = load().pack
    sources = read(BASE / "search.json")
    chosen = read(BASE / "private/selected.json")
    records = {}
    audit = {}
    for arm, results in chosen.items():
        audit[arm] = {}
        for q, indices in results.items():
            row = sources[q]
            keys = row["original" if arm == "R" else "revised"]
            audit[arm][q] = []
            for idx in indices:
                key = keys[idx - 1]
                center = ix.Hit(**row["chosen"][key])
                parts = [ix.Hit(**r) for r in row["parts"][key]]
                require(context(center, parts) == parts and center.key == key, "Unexpected window")
                for h in parts:
                    require(records.setdefault(h.key, h) == h, "Ambiguous occurrence")
                audit[arm][q].append([r.key for r in parts])
    locations = lookup(list(records.values()), pack, bilingual=True)
    immutable(BASE / "private/origins.json", dict(locations=locations, selected=audit))
    output = {}
    for arm, qset in audit.items():
        output[arm] = {}
        for q, rows in qset.items():
            routes = []
            for keys in rows:
                details = [locations[k] for k in keys]
                route = classify(details)
                routes.append(
                    dict(
                        parts=len(keys),
                        chinese=records[keys[0]].language == "schinese",
                        path=route,
                        same_document=bool(details[0]["published"]),
                        queue_seen=bool(details[0].get("queue")),
                        exact=any(
                            any(x in {"same", "repeated"} for x in part["published"].values())
                            or part.get("queue", {}).get("match") in {"same", "repeated"}
                            for part in details
                        ),
                    )
                )
            output[arm][q] = routes
        summary = Counter(r["path"] for rows in output[arm].values() for r in rows)
        print(arm, summary)
    immutable(BASE / "paths.json", output)
    metrics = read(BASE / "private/review/metrics.json")
    print(
        "Direct",
        [
            (q, output[arm][q])
            for arm, trials in metrics.items()
            for q, row in trials.items()
            if row["complete"]
        ],
    )
    return output


if __name__ == "__main__":
    trace()
