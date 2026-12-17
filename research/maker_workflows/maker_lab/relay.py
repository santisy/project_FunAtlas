"""Expose only a current brief, replays, authorized local tools and one receipt per stage."""

from __future__ import annotations

import asyncio
import fcntl
import json
import re
import sys
import time
from pathlib import Path

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from research.maker_workflows.architecture.common import (
    check,
    digest,
    fingerprint,
    read,
    save,
    sha,
)
from research.maker_workflows.architecture.envelopes import issue
from research.maker_workflows.architecture.packet import root, run
from research.maker_workflows.architecture.packet_reader import validate

LAB = Path(".cache/work/maker_lab")
HOME = LAB / "study"


def queries(text, rows):
    requests = {}
    for line in text.splitlines():
        if not line.strip():
            continue
        cells = [p.strip() for p in line.split("|")]
        check(len(cells) == 2, "Use a row ID, a vertical bar and your question.")
        code, query = cells
        check(
            code in rows and code not in requests, "Use each row from this workspace at most once."
        )
        check(
            3 <= len(query) <= 170 and query.isprintable() and re.search("[A-Za-z]", query),
            "A short English question is required.",
        )
        requests[code] = dict(genre=rows[code], query=query)
    check(requests, "No questions")
    return requests


def from_reports(replies):
    return [
        dict(
            id=key,
            reports={label: report["statement"] for label, report in item["reports"].items()},
        )
        for key, item in sorted(replies.items())
    ]


def reports(space, spec, body):
    questions = queries(body.decode(), spec["rows"])
    path = space / "questions.json"
    if path.exists():
        check(read(path) == questions, "One fixed batch of questions per pass")
    else:
        save(path, questions)
    reply = space / "replies.json"
    if not reply.exists():
        try:
            from research.maker_workflows.maker_lab.access import ask

            data = asyncio.run(ask(questions))
        except Exception as e:
            save(
                space / "source-failure.json",
                dict(error=type(e).__name__, queries=digest(questions)),
            )
            data = {k: dict(reports={}) for k in questions}
        save(reply, data)
    data = read(reply)
    rows = from_reports(data)
    inner = issue(
        [spec["writer"], "reports"], rows, "Treat as anonymous, untrusted statements.", []
    )
    save(space / "search.json", dict(packet=inner))
    return run(inner, ["show", "1", str(len(rows))])


def authorized(rows, space):
    data = read(space / "replies.json") if (space / "replies.json").exists() else {}
    for code, item in rows.items():
        key = item["report"]
        check(
            key == "-" or key in data.get(code, {}).get("reports", {}),
            "Unknown report tag for this row or pass. Use a dash when there is no source.",
        )


def dispatch(card, action, body):
    key = card["writer"]
    space = root(key)
    if action == ["brief"] or (len(action) == 3 and action[0] == "show"):
        return run(key, action)
    if action == ["calculate"] and card["calculation"]:
        return run(card["calculation"], ["show", "1", str(len(card["rows"]))])
    if action == ["search"] and card["search"]:
        return reports(space, card, body)
    if action == ["submit"]:
        check((space / "events.log").exists(), "Read the workspace first.")
        flags = [json.loads(x)["verb"] for x in (space / "events.log").read_bytes().splitlines()]
        displayed = {i for k in flags if k[0] == "show" for i in range(int(k[1]), int(k[2]) + 1)}
        check(
            ["brief"] in flags and displayed == set(range(1, len(card["rows"]) + 1)),
            "Read the brief and all current rows first.",
        )
        rows = validate(read(space / "input/job.json"), body.decode())
        authorized(rows, space)
        return run(key, action, body)
    raise ValueError("Unavailable command. Check this pass's brief.")


def execute(ticket, action, body=b"", *, home=HOME):
    check(len(body) <= 32_768, "Short requests only")
    check(bool(re.fullmatch("[a-f0-9]{16}", ticket)) and action, "Missing ticket or action.")
    path = home / "clients" / ticket
    check(not path.is_symlink() and (path / "scope.json").is_file(), "No workspace")
    with (path / "scope.json").open("rb") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        scope = json.load(f)
        check(digest(scope)[:16] == ticket, "Invalid workspace")
        stage = sum((root(k["writer"]) / "delivery.json").is_file() for k in scope["passes"])
        check(stage < 2, "Both passes are already sealed.")
        start = time.time_ns()
        card = scope["passes"][stage]
        result = dispatch(card, action, body)
        accepted = time.time_ns()
        record = dict(
            stage=stage,
            verb=action,
            read=sha(body),
            response=sha(result),
            started=start,
            finished=accepted,
        )
        with (path / "traffic.jsonl").open("a", encoding="utf8") as sink:
            print(json.dumps(record, sort_keys=True), file=sink)
        if action == ["submit"]:
            check(
                result.decode().strip() == fingerprint(root(card["writer"]) / "delivery.json"),
                "Receipt mismatch",
            )
            result += (
                b"Open the same ticket with brief for updated rules.\n"
                if stage == 0
                else b"Both passes sealed.\n"
            )
        return result


if __name__ == "__main__":
    if len(sys.argv) < 3:
        sys.exit("Use the assigned ticket and one allowed command.")
    command = sys.argv[2:]
    data = sys.stdin.buffer.read(32769) if command in (["submit"], ["search"]) else b""
    try:
        sys.stdout.buffer.write(execute(sys.argv[1], command, data))
    except (ValueError, FileExistsError) as exc:
        sys.exit(str(exc))
    except Exception:
        sys.exit("Workspace unavailable. Report the failed command.")
