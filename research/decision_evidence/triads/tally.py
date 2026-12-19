"""Independent portable reconstruction of three-source opportunities and dispositions."""

from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from pathlib import Path

from ..secondary import digest, file_hash, rank, require, table

SRC = Path(__file__).parent
DATA = SRC.parent / "evidence"


def labels(side, population, seal):
    apps = defaultdict(set)
    updates = defaultdict(set)
    for r in population:
        apps[r["app"]].add(r[side])
        updates[r["app"]].add(r["change"])
    rows = table(SRC / f"{side}.tsv")
    require(set(rows) == set(range(1, len(apps) + 1)), "Incomplete title census")

    def order(tag, items):
        return sorted(items, key=lambda k: rank("triad-" + side + "-" + tag, k))

    panels = {}
    votes = {}
    locations = {}
    for i, app in enumerate(order("title", apps), 1):
        left = {chr(65 + j): k for j, k in enumerate(order("left", apps[app]))}
        right = {str(j + 1): k for j, k in enumerate(order("right", updates[app]))}
        panels[str(i)] = dict(left=left, right=right)
        tokens = [] if rows[i] == "-" else rows[i].split()
        cells = {}
        for tok in tokens:
            require(
                re.fullmatch("[A-Z][0-9]+[SR]", tok)
                and tok[:-1] not in cells
                and tok[0] in left
                and tok[1:-1] in right,
                "Unknown cell",
            )
            cells[tok[:-1]] = tok[-1]
        for a, x in left.items():
            for b, y in right.items():
                votes[x, y] = cells.get(a + b, "N")
                locations[x, y] = f"{i}-{a}{b}"
    require(digest(panels) == seal["groups"][side], "Silent order change")
    return votes, locations


def locks():
    def record(name):
        return json.loads((SRC / (name + ".json")).read_bytes())

    first = record("lock")
    require(
        first["code"] == file_hash(SRC / "frame.py")
        and first["plan"] == file_hash(SRC / "plan.md"),
        "Changed construction",
    )
    require(
        first["inputs"]
        == [file_hash(DATA / (n + ".json")) for n in ("connections", "triad-changes")],
        "Study inputs",
    )
    require(
        record("two")
        == dict(
            lock=file_hash(SRC / "lock.json"),
            sheets={k: file_hash(SRC / f"{k}.tsv") for k in ("rule", "player")},
        ),
        "First readings changed",
    )
    require(
        record("joint")
        == dict(
            previous=file_hash(SRC / "two.json"),
            files={k: file_hash(SRC / k) for k in ("joint.tsv", "reasons.tsv")},
        ),
        "Joint reading changed",
    )
    return first


def analyze(load):
    first = locks()
    pack = load("connections")
    changes = load("triad-changes")
    source = load("triad-source")
    require(changes["links"] == digest(pack), "Edition mismatch")
    require(
        source["labels"] == file_hash(SRC / "joint.json")
        and source["scope"] == file_hash(SRC / "format.md")
        and source["procedure"] == file_hash(SRC / "source.py"),
        "Source check changed",
    )
    corpus = changes["eligible"]
    require(
        set(corpus) == set(changes["terms"]) and not set(corpus) & set(changes["screened"]),
        "Invalid candidates",
    )
    require(
        all(
            k == c["source"]["key"] and c["role"] == "developer" and c["dataset"] == pack["edition"]
            for k, c in corpus.items()
        ),
        "Wrong update citation",
    )
    pairs = {p["receipt"]: p for p in pack["links"]}
    population = [
        dict(app=c["app"], rule=v["rule"], player=v["player"], joint=j, change=k)
        for k, c in sorted(corpus.items())
        for j, v in pairs.items()
        if c["app"] == pack["cards"][v["player"]]["app"]
    ]
    roles = ("rule", "player", "joint")
    sets = {side: labels(side, population, first) for side in roles}
    marks = {}
    for line in (SRC / "reasons.tsv").read_text(encoding="utf8").splitlines():
        game, cell, why = line.split("\t")
        k = game + "-" + cell
        require(why.strip() and k not in marks, "Missing or duplicate reason")
        marks[k] = why
    full = []
    for r in population:
        u, j = r["change"], r["joint"]
        code = "".join(sets[tag][0][r[tag], u] for tag in roles)
        ref = sets["joint"][1][j, u]
        comment = marks.pop(ref, None)
        require(bool(comment) == (code[2] != "N"), "Missing reason")
        hit = sorted(set(changes["words"][j]) & set(changes["terms"][u]))
        row = dict(cell=ref, link=j, update=u, code=code, shared=hit, reason=comment)
        if code == "SSS":
            proof = source["findings"][u]
            require(
                proof["document"] == corpus[u]["document"]
                and proof["span"] == corpus[u]["original_span"],
                "Evidence mismatch",
            )
            passed = []
            for key in ("literal", "study", "paragraph"):
                flags = proof[key]
                require(
                    len(flags["passed"]) == 4
                    and type(flags["whole"]) is bool
                    and all(type(b) is bool for b in flags["passed"]),
                    "Invalid source check",
                )
                passed.append(flags["whole"] and all(flags["passed"]))
            require(
                not any(passed), "A passed screen requires a separate scope and support reading"
            )
            row["status"] = "source_hold"
        elif code[-1] == "R":
            row["status"] = "near"
        else:
            row["status"] = "separate"
        full.append(row)
    require(
        not marks and set(source["findings"]) == {r["update"] for r in full if r["code"] == "SSS"},
        "Lost dispositions",
    )
    speakers = {p[h] for p in population for h in ("player", "rule")}
    sizes = {
        h: len({p[h] for p in population}) for h in ("app", "rule", "player", "change", "joint")
    }
    sizes["operations"] = len({pairs[p["joint"]]["operation"] for p in population})
    for tag, cards in (
        ("changes", corpus.values()),
        ("rules", (pack["cards"][s] for s in speakers if pack["cards"][s]["role"] == "rule")),
        ("players", (pack["cards"][s] for s in speakers if pack["cards"][s]["role"] == "player")),
    ):
        sizes[tag + "_documents"] = len({c["document"] for c in cards})
    totals = dict(
        same_game=len(full),
        word_overlap=sum(bool(r["shared"]) for r in full),
        double=sum(r["code"][:2] == "SS" for r in full),
        joint=sum(r["code"][-1] == "S" for r in full),
        both_and_joint=sum(r["code"] == "SSS" for r in full),
        admitted=sum(r["status"] == "admitted" for r in full),
    )
    return dict(
        sizes=sizes,
        counts={s: dict(Counter(sets[s][0].values())) for s in roles},
        table=dict(Counter(t["code"] for t in full)),
        outcomes=dict(Counter(t["status"] for t in full)),
        totals=totals,
        rows=full,
    )


if __name__ == "__main__":
    from ..common import save
    from ..replay import load

    result = analyze(load)
    print({k: v for k, v in result.items() if k != "rows"})
    print([r for r in result["rows"] if r["code"] == "SSS"])
    save(DATA / "triads.json", result)
