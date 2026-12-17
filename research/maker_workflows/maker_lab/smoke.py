"""Drive the installed maker relay twice on an explicitly retired roster, with no experiment scores."""

import asyncio
import os
import subprocess

from research.maker_workflows.architecture.common import check, read
from research.maker_workflows.architecture.envelopes import collect
from research.maker_workflows.architecture.packet import root

from .games import TURNS, board
from .layout import ARMS, NUMBERS, SOURCES, one_client, snapshots, stimuli
from .relay import HOME, LAB


def show(ticket, *args, data="", ok=True):
    proc = subprocess.run(
        ["research/maker_workflows/maker_lab/desk", ticket, *args],
        input=data,
        capture_output=True,
        text=True,
        timeout=150,
        check=False,
    )
    check(
        (proc.returncode == 0) == ok, "Unexpected command result " + str(args) + proc.stderr[:220]
    )
    return proc.stdout


def run():
    stamp = os.urandom(12).hex()
    place = LAB / "retired" / stamp
    asyncio.run(snapshots("pilot", [0], place))
    groups, stages = stimuli("pilot", 0)
    keys = list(groups)
    for arm in ARMS:
        ticket = one_client(stamp, 0, arm, groups, stages, read(place / "0.json"), HOME)
        scope = read(HOME / "clients" / ticket / "scope.json")
        save_label = place / (arm + ".txt")
        save_label.write_text(ticket)
        for v in TURNS:
            spec = scope["passes"][v]
            has_report = arm in SOURCES and v == 0
            next_ticket = spec["writer"]
            check("Optional command" in show(ticket, "brief") or arm == "U", "Wrong instructions")
            show(ticket, "submit", data="", ok=False)
            for a in ("1", "3", "5"):
                show(ticket, "show", a, str(int(a) + 1))
            show(ticket, "calculate", ok=arm in NUMBERS)
            if has_report:
                title = keys[0]
                request = board("pilot", groups[title], 0).system.concern
                line = title + "|" + request
                saved = show(ticket, "search", data=line)
                check(saved == show(ticket, "search", data=line), "Unstable cached response")
                show(ticket, "search", data=line + "?", ok=False)
                check(not (root(next_ticket) / "source-failure.json").exists(), "Search failed")
                check(len(read(root(next_ticket) / "replies.json")[title]["reports"]) == 8, "Empty")
            elif arm not in SOURCES:
                show(ticket, "search", data=keys[0] + "|Where are the obstacles?", ok=False)
            response = "Ask testers to play two builds and log action choices, reversal and time to first action. Repetition could increase under pressure."
            text = "\n".join(
                f"{k}|A|{response}|" + ("a" if has_report and k == keys[0] else "-") for k in keys
            )
            show(ticket, "submit", data=text.replace("|-", "|c"), ok=False)
            show(ticket, "submit", data=text)
            check(len(collect(next_ticket)) == 6, "Missing records")
        show(ticket, "brief", ok=False)
        print("Passed rehearsal", arm, flush=True)


if __name__ == "__main__":
    run()
