"""Verify a pause and continuation without opening any question, response or grade."""

import json
from pathlib import Path

from research.maker_workflows.architecture.common import (
    check,
    digest,
    fingerprint,
    read,
    save,
    save_bytes,
    sha,
)
from research.maker_workflows.architecture.packet import root
from research.maker_workflows.architecture.requests import HOME

OUT = Path(".cache/work/technical_record")
STOP = "2026-12-17T11:32:46Z"
RESUME = "2026-12-17T12:02:14Z"
INTERRUPTED = {
    "9baa626783e7eb59": "bd51010fb6a325a5e034f00f19e39121fc8aaf0427782a1c0ab79d8e1a4de713",
    "a059b97b07321551": "bd9842b9f0f8db8fd87e2e48073b09ebf6f2902bed91aca2e2053e6ef2938f6f",
}


def report():
    roster = read(HOME / "writers.json")
    check(len(roster) == 151 and sum(map(len, roster.values())) == 3947, "Schedule changed")
    closed = dict(list(roster.items())[:90])
    check(sum(map(len, closed.values())) == 2393, "Status differs from the pause report")
    check(set(list(roster)[90:92]) == set(INTERRUPTED), "Different displaced assignments")
    preserved = {key: fingerprint(root(key) / "delivery.json") for key in closed}
    save(OUT / "pre-pause.json", preserved)
    records = {}
    for ticket, expected in INTERRUPTED.items():
        folder = root(ticket)
        events = (folder / "events.log").read_bytes().splitlines(keepends=True)
        prefix = b"".join(events[:6])
        check(sha(prefix) == expected, "Changed pre-pause reads")
        save_bytes(OUT / "pause" / (ticket + ".log"), prefix)
        check(
            [json.loads(e)["verb"][0] for e in events[:6]] == ["brief"] + 5 * ["show"],
            "Unexpected pre-pause activity",
        )
        records[ticket] = dict(
            rows=len(roster[ticket]), prefix=expected, input=fingerprint(folder / "input/job.json")
        )
    marker = dict(
        paused=STOP,
        resumed=RESUME,
        trigger="user requested interim report",
        old_batches=len(closed),
        old_rows=sum(map(len, closed.values())),
        retained=digest(preserved),
        restarted=records,
        accepted_before_restart=0,
        roster=fingerprint(HOME / "writers.json"),
        request_manifest=fingerprint(HOME / "requests.json"),
        unit_run="action-01 interrupted at 1210 passed, incomplete, excluded",
    )
    save(OUT / "pause.json", marker)
    print("Pause lineage", digest(marker), marker["old_rows"], "retained")


if __name__ == "__main__":
    report()
