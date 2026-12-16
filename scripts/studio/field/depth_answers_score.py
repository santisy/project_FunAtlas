"""Replay the two editions, create masked answer pairs or score a sealed reading."""

import argparse
from collections import Counter
from pathlib import Path

from funatlas.studio.discovery import describe
from funatlas.studio.engine import Request

from ..host import digest
from ..reference_check import write
from ..v4_dialogue_live import usage, verify_turn
from .audit import lines, require, tsv
from .depth_answers import ARMS, DEST, FAILURES, LIMIT, charge, check_session, requests, seal
from .depth_questions import questions
from .depth_search import editions
from .replay import read

SIDES = ("left", "right")
FIELDS = ("first", "first_cited", "selected", "cited", "explanation", "passed", "alternative")


def validate_turn(pack, spec, row):
    require(all(row.get(k) == v for k, v in spec.items()), "Changed question, order or settings")
    fields = set(spec)
    failure = row.get("failure")
    if failure:
        require(failure in FAILURES, "Unknown failure")
        fields.add("failure")
    if "response" not in row:
        require(failure and failure != "inspection" and set(row) == fields, "Missing response")
        return
    require(failure in (None, "inspection", "transport"), "Unexpected failure after an answer")
    args = dict(spec["request"])
    require(args.pop("new_project") is True, "No project reset")
    body = row["response"]
    result, _ = verify_turn(pack, Request(**args), [], body, source_policy="serving")
    fields.add("response")
    refs = [r.key for r in result.references]
    if failure:
        require(refs, "Inspection failure without citations")
    elif refs:
        fields.add("inspection")
        proof = describe(pack, result.edition, refs).model_dump(mode="json")
        require(digest(proof) == row.get("inspection"), "Different inspected evidence")
    require(set(row) == fields, "Unknown transcript fields")


def public_answer(row):
    if "response" not in row:
        return None
    body = row["response"]
    sources = [
        {k: r[k] for k in ("game", "statement", "version", "limit")} for r in body["sources"]
    ]

    def clean(text):
        for key in [*body["retrieved"], body["edition"]]:
            if text:
                text = text.replace(key, "[review]")
        return text

    return dict(
        answer=clean(body["answer"]), clarification=clean(body["question"]), sources=sources
    )


def mask(items, rows, seed):
    panels, labels = [], {}
    for number, item in enumerate(sorted(items, key=lambda r: digest([seed, r["id"]])), 1):
        label = item["id"]
        panel = dict(question=item["question"])
        arms = sorted(ARMS, key=lambda a, label=label: digest([seed, label, a]))
        for side, arm in zip(SIDES, arms, strict=True):
            labels[str(number), side] = (label, arm)
            panel[side] = public_answer(rows[label, arm])
        panels.append(panel)
    return panels, labels


def audit(path, pair):
    items = questions()
    header, *turns = lines(path / "turns.jsonl")
    lock = seal(pair, items, header["seed"])
    require(
        lock == read(path / "seal.json")
        and set(header) == {"seed", "registration", "sessions"}
        and header["registration"] == digest(lock),
        "Changed study definition or editions",
    )
    sessions = header["sessions"]
    require(set(sessions) == set(ARMS) and sessions["base"] == sessions["update"], "Session drift")
    check_session(sessions["base"])
    cases = {r["id"]: r for r in items}
    rows = {}
    packs = dict(zip(ARMS, pair, strict=True))
    spent, stopped = 0, False
    for spec, row in zip(requests(items), turns, strict=True):
        name, arm = spec["id"], spec["arm"]
        require(
            (stopped or spent >= LIMIT) == (row.get("failure") == "stopped"),
            "Unexpected stop or continuation",
        )
        validate_turn(packs[arm], spec, row)
        rows[name, arm] = row
        spent += charge(row)
        stopped = row.get("failure") not in (None, "invalid")
    panels, labels = mask(items, rows, header["seed"])
    evidence = dict(
        registration=digest(lock),
        turns=digest([header, *turns]),
        panels=digest(panels),
        usage={
            arm: usage(
                [
                    bill
                    for row in turns
                    if row["arm"] == arm
                    for bill in row.get("response", {}).get("receipts", [])
                ]
            )
            for arm in ARMS
        },
    )
    return panels, labels, rows, cases, evidence


def decision(item, row, mark):
    require(
        list(mark) == ["pair", "side", "support", "grounded", "reason"]
        and mark["support"] in {"direct", "partial", "none"}
        and mark["grounded"] in {"0", "1"}
        and mark["reason"].isprintable()
        and 10 <= len(mark["reason"]) <= 280,
        "Invalid support assessment",
    )
    body = row.get("response", {})
    if not body:
        require(mark["support"] == "none" and mark["grounded"] == "0", "Missing answer rated")
    keys = [r["key"] for r in body.get("sources", [])]
    passed = (
        mark["support"] == "direct"
        and mark["grounded"] == "1"
        and "inspection" in row
        and "failure" not in row
    )
    trace = body.get("source_review", {})
    selected = body.get("retrieved", [])
    key = item["key"]
    return dict(
        status=body.get("status", "missing"),
        failure=row.get("failure"),
        review=trace.get("outcome"),
        inspected="inspection" in row,
        first=key in trace.get("original_keys", selected),
        first_cited=key in trace.get("original_citations", keys),
        selected=key in selected,
        cited=key in keys,
        explanation=key in keys and body["status"] == "explanation",
        support=mark["support"],
        grounded=mark["grounded"] == "1",
        passed=passed,
        alternative=passed and key not in keys,
    )


def summarize(cases):
    def totals(arm):
        answers = [r[arm] for r in cases]
        return dict(
            **{k: sum(a[k] for a in answers) for k in (*FIELDS, "inspected", "grounded")},
            **{
                k: dict(Counter(a[k] for a in answers if a[k]))
                for k in ("status", "failure", "review", "support")
            },
        )

    return dict(
        n=len(cases),
        base=totals("base"),
        update=totals("update"),
        gains=[r["id"] for r in cases if r["update"]["passed"] and not r["base"]["passed"]],
        losses=[r["id"] for r in cases if r["base"]["passed"] and not r["update"]["passed"]],
    )


def evaluate(path, pair):
    _, labels, rows, items, evidence = audit(path, pair)
    marks = list(tsv(path / "judgments.tsv"))
    results = {k: dict(id=k, style=i["style"]) for k, i in items.items()}
    for (pair_id, side), mark in zip(labels, marks, strict=True):
        require((pair_id, side) == (mark["pair"], mark["side"]), "Changed review order")
        name, arm = labels[pair_id, side]
        results[name][arm] = decision(items[name], rows[name, arm], mark)
    cases = list(results.values())
    return dict(
        **evidence,
        judgments=digest(marks),
        all=summarize(cases),
        **{g: summarize([r for r in cases if r["style"] == g]) for g in ("named", "anonymous")},
        cases=cases,
    )


def verify(editions_pair=None):
    summary = evaluate(DEST, editions_pair or editions())
    require(summary == read(DEST / "summary.json"), "Changed answer comparison")
    return summary


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--mask", nargs=2, type=Path, metavar=("RUN", "OUT"))
    mode.add_argument("--write", action="store_true", help="Score once after the reader seals")
    args = cli.parse_args()
    if args.mask:
        folder, out = args.mask
        panels, _, _, _, evidence = audit(folder, editions())
        write(out, panels)
        print(evidence["panels"])
        return
    if args.write:
        write(DEST / "summary.json", evaluate(DEST, editions()))
        return
    stats = verify()
    print(stats["all"])


if __name__ == "__main__":
    main()
