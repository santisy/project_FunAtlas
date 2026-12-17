"""Trace a recovered account without silently blaming a filter that never saw it."""

import csv
import re
from collections import Counter, defaultdict
from pathlib import Path

from funatlas.studio import snapshot
from research.data_recovery import inventory

from .archive import PRIVATE, eligible
from .cohort import PAST, immutable, read, require
from .raw_panel import baseline, grades


def relation(hit, start, end, digest):
    if (start, end) == (hit.start, hit.end):
        require(hit.span == digest, "Same interval with different bytes")
        return "same"
    if hit.span == digest:
        return "repeated"
    return "overlap" if max(start, hit.start) < min(end, hit.end) else "disjoint"


def lookup(hits, pack, *, bilingual=False):
    if bilingual:
        from .contrast_search import certify

        certify([(pack.genres[h.app], h) for h in hits])
    else:
        require(all(eligible(h) for h in hits), "Withheld source")
    documents = defaultdict(list)
    need = {(h.app, h.sha256) for h in hits}
    for k, n in pack.notes.items():
        src = pack.sources[n.source]
        if src.channel == "review" and (pack.apps[k], src.sha256) in need:
            documents[pack.apps[k], src.sha256].append(k)
    routed = {}
    for older in (False, True):
        with inventory.inventory(older=older) as db:
            for app, doc in need:
                row = db.execute(
                    "SELECT * FROM inputs WHERE document=? AND app=?", (doc, app)
                ).fetchone()
                if not row:
                    continue
                require(
                    (app, doc) not in routed and row["cohort"] == "candidate",
                    "Duplicate or withheld document",
                )
                source = inventory.resolve(row)
                routed[app, doc] = dict(
                    span=source["span"],
                    pool=row["pool"],
                    route=row["route"] or "pending",
                    item=row["item"],
                )
    prior = defaultdict(list)
    mapping = {(app, d[:14]): d for app, d in need}
    require(len(mapping) == len(need), "Ambiguous digest prefix")
    with Path("eval/v04/field/decisions.tsv").open(encoding="utf8") as f:
        for row in csv.DictReader(f, delimiter="\t"):
            match = re.fullmatch(r"[a-z0-9-]+-r([a-f0-9]{14})-([a-f0-9]{10})", row["key"])
            if not match:
                continue
            key = (int(row["app"]), match.group(1))
            if key in mapping:
                prior[key].append(dict(outcome=row["outcome"], span=match.group(2)))
    results = {}
    for h in hits:
        doc = (h.app, h.sha256)
        records = {
            k: relation(h, n.span.start, n.span.end, n.span.sha256)
            for k in documents[doc]
            if (n := pack.notes[k])
        }
        trace = {"published": records}
        if doc in routed:
            a = routed[doc]
            s = a["span"]
            trace["queue"] = dict(
                route=a["route"],
                pool=a["pool"],
                match=relation(h, s["start"], s["end"], s["sha256"]),
            )
        trace["legacy_by_prefix"] = [
            dict(outcome=e["outcome"], same_prefix=h.span.startswith(e["span"]))
            for e in prior[h.app, h.sha256[:14]]
        ]
        trace["path"] = classify(trace)
        results[h.key] = trace
    return results


def classify(r):
    if pub := r["published"]:
        if "same" in pub.values() or "repeated" in pub.values():
            return "published_same"
        if "overlap" in pub.values():
            return "published_overlap"
        return "published_elsewhere"
    if a := r.get("queue"):
        if a["match"] in {"overlap", "disjoint"}:
            return "queue_" + a["match"]
        return "queue_" + a["route"]
    if legacy := r["legacy_by_prefix"]:
        return (
            "older_draw_prefix"
            if any(row["same_prefix"] for row in legacy)
            else "older_other_prefix"
        )
    return "untraced"


def evaluate(name, hit_map, joint, pack):
    by_key = {h.key: h for v in hit_map.values() for h in v}
    trace = lookup(list(by_key.values()), pack)
    old = read(PAST / "exposure/score.json")["cases"]
    seen = read(PAST / "exposure/lists.json")
    stats = {}
    for strength in ("all", "useful", "direct"):
        items = {}
        for q, hits in hit_map.items():
            matches = []
            for h in hits:
                votes = joint[q][h.key]
                if strength == "useful" and "none" in votes:
                    continue
                if strength == "direct" and votes != ["direct", "direct"]:
                    continue
                matches.append(h.key)
            if matches:
                items[q] = matches
        counts = Counter(trace[k]["path"] for m in items.values() for k in m)
        unique = Counter(trace[k]["path"] for k in {k for m in items.values() for k in m})
        new = {q: len(v) for q, v in items.items() if not old[q]["accepted"]}
        exposures = Counter()
        for q, m in items.items():
            for k in m:
                for pub in trace[k]["published"]:
                    for arm, lane in seen[q]["windows"].items():
                        exposures[arm] += pub in lane
        stats[strength] = dict(
            questions=len(items),
            pairs=counts,
            distinct=unique,
            opportunities_among_30=len(new),
            exposed=exposures,
        )
        print(name, strength, len(items), counts, "outside previous direct", len(new))
        if strength == "direct":
            print("Resolved", [(q, [trace[k]["path"] for k in v]) for q, v in items.items()])
    immutable(PRIVATE / name / "origin.json", trace)
    immutable(PRIVATE / name / "paths.json", stats)
    return stats


if __name__ == "__main__":
    _, hits = baseline()
    evaluate("initial", hits, grades("initial"), snapshot.load().pack)
