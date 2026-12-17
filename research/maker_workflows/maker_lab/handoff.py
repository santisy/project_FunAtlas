"""Reconstruct every exposure before preparing blinded playtest comparisons."""

from __future__ import annotations

import json
from collections import defaultdict

from research.maker_workflows.architecture import roles
from research.maker_workflows.architecture.common import check, digest, fingerprint, read, save, sha
from research.maker_workflows.architecture.envelopes import collect
from research.maker_workflows.architecture.packet import root
from research.maker_workflows.architecture.packet_reader import validate

from .briefs import FIELDS, REVIEW, brief
from .layout import ARMS, BLOCKS, NUMBERS, SOURCES, stimuli
from .relay import HOME, authorized, from_reports


def displayed(job, action):
    verb = action[0]
    if verb == "brief":
        columns = "|".join(["id", *[f["name"] for f in job["format"]]])
        return (
            job["brief"] + "\n" + f"Rows {len(job['items'])}. Output without header. "
            "Separate fields with vertical bars in this order.\n" + columns + "\n"
        ).encode()
    a, b = map(int, action[1:])
    check(verb == "show" and 1 <= a <= b <= len(job["items"]), "Unexpected command")
    return "".join(
        json.dumps(r, ensure_ascii=False) + "\n" for r in job["items"][a - 1 : b]
    ).encode()


def verify_stage(card, events, rows, arm, version, table):
    ticket = card["writer"]
    folder = root(ticket)
    outputs = collect(ticket)
    authorized(outputs, folder)
    form = read(folder / "input/job.json")
    check(
        form
        == dict(brief=brief(version, arm in NUMBERS, arm in SOURCES), format=FIELDS, items=rows),
        "Trial conditions changed",
    )
    text = "\n".join(
        "|".join([k] + [entry[f["name"]] for f in FIELDS]) for k, entry in outputs.items()
    )
    check(validate(form, text) == outputs, "Delivery changed")
    check(events and events[-1]["verb"] == ["submit"], "No submission")
    shown = set()
    calculations = False
    queries = set()
    for e in events:
        action = e["verb"]
        verb = action[0]
        if verb == "calculate":
            check(arm in NUMBERS and action == ["calculate"], "Calculations leaked")
            projected = read(root(card["calculation"]) / "input/job.json")
            expected = [dict(id=r["id"], facts=table[r["id"]]["values"]) for r in rows]
            check(projected["items"] == expected, "Numeric data shifted")
            msg = displayed(projected, ["show", "1", "6"])
            calculations = True
        elif verb == "search":
            check(arm in SOURCES and action == ["search"], "Analogy leaked")
            query = read(folder / "questions.json")
            answers = read(folder / "replies.json")
            check(set(answers) == set(query) <= set(card["rows"]), "Wrong source query")
            for k, t in query.items():
                check(t["genre"] == card["rows"][k], "Scope drift")
            projected = read(root(read(folder / "search.json")["packet"]) / "input/job.json")
            check(projected["items"] == from_reports(answers), "Different source bytes")
            msg = displayed(projected, ["show", "1", str(len(answers))])
            queries.update(query)
        elif verb == "submit":
            check(shown == set(range(1, 7)), "Submission before replay")
            msg = (fingerprint(folder / "delivery.json") + "\n").encode()
        else:
            if verb == "show":
                a, b = map(int, action[1:])
                shown.update(range(a, b + 1))
            msg = displayed(form, action)
        check(sha(msg) == e["response"], "Different delivered content")
    check(sum(e["verb"] == ["submit"] for e in events) == 1, "Multiple deliveries")
    check((folder / "replies.json").exists() == bool(queries), "Unlogged source")
    summary = {}
    for k, result in outputs.items():
        summary[k] = dict(
            result,
            calculated=calculations,
            asked=k in queries,
            source_failed=k in queries and (folder / "source-failure.json").exists(),
        )
    return summary


def submitted(seed, home=HOME, blocks=BLOCKS):
    roster = read(home / "projects.json")
    merged = {}
    audits = {}
    check(len(roster) == blocks * len(ARMS), "Incomplete roster")
    for ticket, spec in roster.items():
        path = home / "clients" / ticket
        scope = read(path / "scope.json")
        check(digest(scope)[:16] == ticket, "Changed scope")
        group, arm = spec["group"], spec["arm"]
        genres, presentations = stimuli(seed, group)
        traces = [json.loads(row) for row in (path / "traffic.jsonl").read_bytes().splitlines()]
        phases = [n["stage"] for n in traces]
        check(phases == sorted(phases) and set(phases) == {0, 1}, "Premature disclosure")
        tables = read(home / "tables" / f"{group}.json")
        detail = []
        for v, card in enumerate(scope["passes"]):
            check(
                genres == card["rows"]
                and card["search"] == (arm in SOURCES)
                and bool(card["calculation"]) == (arm in NUMBERS),
                "Wrong treatment",
            )
            events = [e for e in traces if e["stage"] == v]
            summary = verify_stage(card, events, presentations[v], arm, v, tables[v])
            detail.append(
                dict(
                    answer=digest(summary),
                    elapsed_ns=events[-1]["finished"] - events[0]["started"],
                    tool_ns=sum(n["finished"] - n["started"] for n in events),
                )
            )
            for k, t in summary.items():
                item = merged.setdefault(k, dict(group=group, genre=genres[k], arms={}))
                check(item["group"] == group and item["genre"] == genres[k], "Wrong request")
                series = item["arms"].setdefault(arm, [])
                check(len(series) == v, "Stage order")
                series.append(t)
        audits[ticket] = dict(traffic=fingerprint(path / "traffic.jsonl"), stages=detail)
    check(
        len(merged) == blocks * 6 and all(set(r["arms"]) == set(ARMS) for r in merged.values()),
        "Incomplete assignment",
    )
    save(home / "answers.json", merged)
    save(home / "work.json", audits)
    print("Committed two-pass responses", len(merged), digest(merged))
    return merged


def judges(seed, home=HOME, blocks=BLOCKS):
    data = submitted(seed, home, blocks)
    questions = {}
    for group in range(blocks):
        _, passes = stimuli(seed, group)
        for row in passes[-1]:
            questions[row["id"]] = dict(
                scene=row["scene"],
                update=row["rules_update"],
                issue=row["issue"],
                choices=row["moves"],
                setup_or_axes=row["setup_or_axes"],
                tuning=row["switches"],
                mode=row["mode"],
            )
    for person in ("first", "second"):
        side = {}
        for q, case in data.items():
            same = defaultdict(list)
            for arm in ARMS:
                same[case["arms"][arm][1]["playtest"]].append(arm)
            order = roles.ordered(seed, [person, q], same)
            masked = dict(
                question=questions[q], options={chr(65 + i): text for i, text in enumerate(order)}
            )
            side[q] = {digest(masked): dict(public=masked, groups=[same[t] for t in order])}
        jobs = roles.deal(seed, "maker study " + person, side, 16, REVIEW, roles.RANK_FIELDS)
        save(home / (person + "-map.json"), side)
        save(home / (person + ".json"), jobs)
        print(person, len(jobs), digest(jobs))


def read_grades(home=HOME):
    marks = []
    for person in ("first", "second"):
        data = read(home / (person + "-map.json"))
        jobs = read(home / (person + ".json"))
        results = roles.gather(jobs, data)
        side = {}
        for job, links in jobs.items():
            form = read(root(job) / "input/job.json")
            check(
                form["brief"] == REVIEW and len({q for q, _ in links.values()}) == len(links),
                "Question overlap",
            )
            for row in form["items"]:
                k = row["id"]
                q, h = links[k]
                check(row == dict(id=k, **data[q][h]["public"]), "New information in review")
                grade = results[q][h]
                side[q] = {
                    a: {f: int(grade[f][i]) for f in ("test", "legal", "rank")}
                    for i, group in enumerate(data[q][h]["groups"])
                    for a in group
                }
                check(set(side[q]) == set(ARMS), "Missing playtest vote")
        marks.append(side)
        print(person, len(side), digest(side))
    save(home / "grades.json", marks)
    return marks
