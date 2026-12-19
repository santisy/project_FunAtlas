"""Recompute the markup comparison and verify the masked draw using only public receipts."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

from ..secondary import digest, file_hash, rank, require, table

SRC = Path(__file__).parent
DATA = SRC.parent / "evidence"
POLICIES = ("literal", "study", "paragraph", "cautious")


def guards(load):
    def record(name):
        return json.loads((SRC / (name + ".json")).read_bytes())

    def locked(links):
        for key, v in links.items():
            require(file_hash(SRC / key) == v, "Changed input " + key)

    meta = record("lock")
    locked({"plan.md": meta["plan"], "audit.py": meta["code"]})
    require(meta["rows"] == file_hash(DATA / "formatting.json"), "Changed population")
    privacy = record("privacy")
    locked(
        {
            "lock.json": privacy["initial"],
            "privacy.md": privacy["plan"],
            "privacy.py": privacy["method"],
        }
    )
    locked(record("labels"))
    locked(load("format-examples")["inputs"])
    return meta["reading"], privacy["blocked"], record("scope")


def cells(group):
    return dict(
        count=len(group),
        games=len({r["app"] for r in group}),
        documents=len({r["document"] for r in group}),
    )


def select(rows):
    roster = {}
    for flag in ("recovered", "retained"):
        eligible = {}
        seen = {rows[x]["app"] for x in roster}
        for key in sorted(rows, key=lambda k: rank("format-" + flag, k)):
            record = rows[key]
            if record["seen"] or record["app"] in seen or record["cautious"] < 2:
                continue
            if (record["study"] == 2) != (flag == "retained"):
                continue
            eligible.setdefault(record["app"], key)
        roster.update(dict.fromkeys(list(eligible.values())[:40], flag))
    return {k: roster[k] for k in sorted(roster, key=lambda x: rank("format-joint", x))}


def stats(rows):
    results = {}
    for size, name in [(1, "span"), (2, "context")]:

        def complete(k, threshold=size):
            return {n for n, r in rows.items() if r[k] >= threshold}

        accepted = {k: complete(k) for k in POLICIES}
        comparisons = {}
        for ref, new in [("literal", "study"), ("study", "paragraph"), ("study", "cautious")]:
            left, right = accepted[ref], accepted[new]
            comparisons[ref + "-" + new] = dict(
                gained=cells([rows[n] for n in right - left]),
                lost=cells([rows[n] for n in left - right]),
            )
        results[name] = dict(
            policies={k: cells([rows[n] for n in values]) for k, values in accepted.items()},
            changes=comparisons,
        )
    return results


def verify_examples(load, panel, scopes):
    details = table(SRC / "review.tsv")
    require(
        {t["position"] for t in panel if t["mark"] in "DBP"}
        == details.keys()
        == set(map(int, scopes)),
        "Missing second reading",
    )
    cases = load("format-examples")["records"]
    by_position = {v["position"]: v for v in cases}
    require(
        len(by_position) == len(cases) and set(by_position) <= set(details), "Unexpected example"
    )
    for i, text in details.items():
        zone, scope, detail, limit = text.split("\t")
        record = panel[i - 1]
        require(record["position"] == i and scopes[str(i)]["key"] == record["key"], "Different row")
        if zone == "hold":
            require(
                i not in by_position and None in scopes[str(i)]["fragments"],
                "Withheld record reentered",
            )
            continue
        v = by_position[i]
        a = v["addition"]
        note = v["source"]
        source = note["source"]
        require(
            a["kind"] == {"D": "motive", "B": "boundary", "P": "prior"}[record["mark"]],
            "Changed grade",
        )
        require(
            note["role"] == "developer"
            and source["key"] == record["key"]
            and v["group"] == record["group"]
            and not note["context"],
            "Different source",
        )
        require(
            note["document"] == scopes[str(i)]["document"] == record["document"]
            and note["original_span"]["sha256"] == record["span"],
            "Unexpected document",
        )
        segment = note["original_span"]
        require((scope, detail, limit) == (a["scope"], a["detail"], a["limit"]), "Scope changed")
        x, y = a["context"], a["witness"]
        lo, hi = {
            "span": (segment["start"], segment["end"]),
            "before": (x["start"], segment["start"]),
            "after": (segment["end"], x["end"]),
        }[zone]
        require(
            0 <= x["start"] <= lo < hi <= x["end"]
            and (y["zone"], y["start"], y["end"]) == (zone, lo, hi),
            "Wrong region",
        )
        require(zone != "span" or y["sha256"] == segment["sha256"], "Different passage")
        require(digest(["local-reading-1", i, source, a]) == v["receipt"], "Changed annotation")
    return dict(illustrations=len(cases), held=len(details) - len(cases))


def analyze(load):
    roster, blocked, scope = guards(load)
    frame = load("formatting")
    rows = frame["rows"]
    require(
        len(rows) == 2345 and frame["missing"] == load("integrity")["unmatched"], "Source inventory"
    )
    require(
        all(
            r["cautious"] <= r["paragraph"] and all(r[k] in (0, 1, 2) for k in POLICIES)
            for r in rows.values()
        ),
        "Changed gate",
    )
    require(
        all(r["study"] == r["paragraph"] or sum(r["tags"]) for r in rows.values()),
        "Changes outside paragraph tags",
    )
    sample = select(rows)
    grades = table(SRC / "reading.tsv")
    require(
        list(sample) == [r["key"] for r in roster]
        and set(grades) == set(range(1, len(roster) + 1)),
        "Different draw",
    )
    studies = []
    for i, (key, group) in enumerate(sample.items(), 1):
        code, why = grades[i].split("\t")
        require(
            code in ("D", "B", "P", "H", "N", "X") and (code == "N") == (why == "-") and bool(why),
            "Bad grade",
        )
        require(
            (i in blocked) == (why == "Additional signature hold")
            and (i not in blocked or code == "H"),
            "Masked hold",
        )
        r = rows[key]
        studies.append(
            dict(
                position=i, group=group, key=key, mark=code, document=r["document"], span=r["span"]
            )
        )
    counts = {}
    for group in ("recovered", "retained"):
        panel = [r for r in studies if r["group"] == group]
        counts[group] = dict(
            n=len(panel),
            labels=dict(Counter(r["mark"] for r in panel)),
            useful=sum(r["mark"] in "DBP" for r in panel),
            privacy=sum(r["position"] in blocked for r in panel),
        )
    return dict(
        total=cells(list(rows.values())),
        prior=cells([r for r in rows.values() if r["prior"]]),
        **stats(rows),
        reading=counts,
        **verify_examples(load, studies, scope),
    )


if __name__ == "__main__":
    from ..common import save
    from ..replay import load

    result = analyze(load)
    print(result)
    save(DATA / "format-counts.json", result)
