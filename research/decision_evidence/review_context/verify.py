"""Reconstruct every reported review count without importing the private source reader."""

from __future__ import annotations

import json
import re
from collections import Counter

from ..secondary import digest, file_hash, require, table
from . import schedule, tally
from .queue import worksheet
from .tally import DATA, HERE

STRENGTH = {"part_or_focus": "FP", "focus": "F"}
MARK = re.compile(r"[SHXB](?:[FP][ELH]|[WH]-)(?:[FP][EOSNH]|[WH]-)*")
SHA = re.compile("[0-9a-f]{64}")


def public_inputs(load):
    ranks = load("review-ranks")
    require(ranks["inputs"]["edition"] == load("integrity")["edition"], "Different edition")
    for value in (ranks["index"], ranks["inputs"]["frame"]):
        require(SHA.fullmatch(value), "Invalid local receipt")
    passages = ranks["candidates"]
    for r in passages:
        sp = r["span"]
        require(
            set(r) == {"app", "document", "language", "span", "anchor", "characters"}
            and set(sp) == {"start", "end", "sha256"}
            and all(type(i) is int for i in (r["app"], r["characters"], sp["start"], sp["end"]))
            and (r["anchor"] is None or (isinstance(r["anchor"], str) and r["anchor"]))
            and SHA.fullmatch(r["document"])
            and SHA.fullmatch(sp["sha256"]),
            "Unexpected passage metadata",
        )
    games = {r["app"] for r in passages}
    counts = ranks["counts"]
    require(
        counts["titles"] == len(games) == 167
        and counts["rules"] == sum(r["app"] in games for r in load("link-grades").values()) == 388
        and counts["blocked_core"] == 156
        and counts["no_other"] == 336
        and counts["other_channels"] == 15,
        "Changed source attrition",
    )
    for order in ranks["orders"].values():
        require(
            set(order) == {"lexical", "dense"}
            and all(
                type(i) is int and 0 <= i < len(passages) for seq in order.values() for i in seq
            ),
            "Invalid passage index",
        )
    return passages


def read_marks(rows, marks, sources, outcomes):
    require(set(marks) == set(range(1, len(rows) + 1)), "Incomplete source marks")
    require({r["rule"] for r in rows} == set(sources), "Incomplete Wikipedia receipts")
    rules = {}
    cells = {}
    records = []
    for n, r in enumerate(rows, 1):
        code = marks[n]
        q = r["rule"]
        source = sources[q]
        d = outcomes["decisions"][q]
        require(
            MARK.fullmatch(code) and len(code) == 3 + 2 * len(r["selected"]), "Invalid detail marks"
        )
        require(
            "-w" + str(source["revision"]) + "-" in q
            and source["app"] == d["app"]
            and type(source["page"]) is int
            and source["page"] > 0
            and source["blocked"] is (code[0] == "B")
            and rules.setdefault(q, code[0]) == code[0]
            and SHA.fullmatch(source["witness"])
            and q.endswith("-" + source["witness"][:10]),
            "Inconsistent rule source",
        )
        for j, i in enumerate([r["original"], *r["selected"]]):
            found = bool(j or r["matched"])
            k = (q, i)
            require(k not in cells, "Repeated pair")
            item = dict(
                slot=n,
                rule=q,
                original=r["original"],
                segment=i,
                matched_twice=found,
                rule_check=code[0],
                scope=code[1 + 2 * j],
                detail=code[2 + 2 * j],
            )
            cells[k] = item
            records.append(item)
    return rules, cells, records


def keep(item, accepted):
    return (
        item["matched_twice"]
        and item["rule_check"] == "S"
        and item["scope"] in accepted
        and item["detail"] in "ELONS"
    )


def sensitivity(group, cells, accepted):
    n = len(group)
    methods = {}
    for method in schedule.ROLES:
        only = []
        both = []
        status = Counter()
        for q, d in group.items():

            def chosen(name, q=q, d=d):
                return d["hit"][name] and keep(cells[q, d["arms"][name]], accepted)

            flag = chosen(method)
            if flag:
                status[cells[q, d["arms"][method]]["detail"]] += 1
            only.append(flag)
            both.append(flag or chosen("first"))
        methods[method] = dict(
            alone=sum(only),
            at_two=sum(both) if method in schedule.ARMS else None,
            details=dict(status),
        )
    return {"assigned": n, "methods": methods}


def describe(cells, group):
    items = [r for (q, _), r in cells.items() if q in group and r["matched_twice"]]
    summary = {}
    for part in ("first", "wide"):
        rows = [cells[q, v["arms"][part]] for q, v in group.items() if v["hit"][part]]
        summary[part] = dict(Counter(m["rule_check"] + m["scope"] + m["detail"] for m in rows))
    return dict(
        cells=len(items),
        decisions=dict(Counter(r["scope"] for r in items)),
        rule_screen=dict(Counter(r["rule_check"] for r in items)),
        by_piece=summary,
        **{name: sensitivity(group, cells, accepted) for name, accepted in STRENGTH.items()},
    )


def changed(outcomes, pieces):
    def local(name):
        return json.loads((HERE / name).read_bytes())

    plan = local("scope-order.json")
    rows = worksheet(outcomes, pieces)
    require(
        local("scope-tail.json")
        == dict(before=file_hash(HERE / "scope-order.json"), marks=file_hash(HERE / "scope.tsv"))
        and plan["order"] == digest(rows)
        and plan["plan"] == file_hash(HERE / "followup.md")
        and plan["reader"] == file_hash(HERE / "scope.py")
        and plan["queue"] == file_hash(HERE / "queue.py")
        and plan["votes"] == file_hash(HERE / "reviewed.json")
        and plan["result"] == file_hash(DATA / "review-results.json")
        and SHA.fullmatch(plan["view"]),
        "Changed interpretation worksheet",
    )
    rules, cells, records = read_marks(rows, table(HERE / "scope.tsv"), plan["sources"], outcomes)
    for r in records:
        r["player"] = pieces[r["original"]]["anchor"]
    groups = {}
    for g in ("gap", "reference"):
        group = {q: v for q, v in outcomes["decisions"].items() if v["group"] == g}
        groups[g] = describe(cells, group)
    return dict(rule_grades=dict(Counter(rules.values())), groups=groups, records=records)


def check_all(load):
    pieces = public_inputs(load)
    result = tally.analyze(load)
    require(digest(result) == digest(load("review-results")), "Changed primary results")
    study = changed(result, pieces)
    require(digest(study) == digest(load("review-scope")), "Changed scope check")
    return {
        k: {s: g[s]["methods"]["wide"]["at_two"] for s in STRENGTH}
        for k, g in study["groups"].items()
    }


if __name__ == "__main__":
    from ..common import save
    from ..replay import load

    calculated = tally.analyze(load)
    require(digest(calculated) == digest(load("review-results")), "Changed comparison")
    report = changed(calculated, public_inputs(load))
    save(DATA / "review-scope.json", report)
    print("Rule checks", report["rule_grades"])
    for k, g in report["groups"].items():
        print(k, g)
