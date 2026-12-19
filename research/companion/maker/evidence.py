"""Reconstruct both games from the common shell. Verify prompt, tool, response and route records."""

from __future__ import annotations

import argparse
import json
import tempfile
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from itertools import product
from pathlib import Path
from typing import Any

from funatlas.studio.reader import no_duplicates
from funatlas.studio.revisions import code
from scripts.companion.browser import Grant, Options
from scripts.companion.report import compare, measure
from scripts.studio.host import digest, verify
from scripts.studio.isolation import materialize

from ..conditional import unpack
from ..meter import WORK, read, save
from ..run import store_gzip
from .experiment import HERE, PHASES, RULES, SLOTS, files, inputs, runtime_check
from .transport import LIMITS, NAMES

ARCHIVE = HERE / "sessions.json.gz"
SUMMARY = HERE / "results.json"
CHOICES = ("poppy", "daisy", "bell")
ALL = set(product(CHOICES, repeat=3))


def collect(private):
    """Keep public responses, decisions and terminal messages. No command bodies or private files."""
    packet = {"start": read(private / "protocol.json"), "slots": {}}
    for slot in SLOTS:
        root = private / slot
        phases = {}
        for phase in PHASES:
            folder = root / phase
            phases[phase] = dict(
                evidence=read(folder / "evidence.json"),
                receipt=read(folder / "receipt.json"),
                events=[
                    json.loads(r, object_pairs_hook=no_duplicates)
                    for r in (folder / "events.jsonl").read_text().splitlines()
                ],
                message=(folder / "summary.md").read_text().removesuffix("\n"),
                rules=(folder / "game" / RULES).read_text(),
                browser=read(folder / "exhaustive.json"),
            )
        responses = [read(p) for p in sorted((root / "responses").glob("*.json"))]
        packet["slots"][slot] = dict(phases=phases, responses=responses)
    return packet


def build(dest: Path, record: dict[str, Any]) -> None:
    materialize(HERE / "game", dest)
    (dest / RULES).write_text(record["rules"])
    verify(files(dest) == record["evidence"]["files"], "The saved game cannot be reconstructed.")


def runtime(record):
    with tempfile.TemporaryDirectory() as tmp:
        game = Path(tmp) / "game"
        build(game, record)
        return Grant(game).identity()


def check_report(r):
    verify(
        r["report"] == code({k: v for k, v in r.items() if k not in ("report", "retest")}),
        "The browser report changed.",
    )
    actions = {tuple(row["actions"]): row["phase"] for row in r["routes"]}
    verify(
        len(actions)
        == len(r["routes"])
        == r["verified_routes"]
        == r["protocol"]["settings"]["starts"]
        and set(actions) <= ALL,
        "Unexpected route set.",
    )
    verify(
        r["browser_starts"] == 2 * len(actions)
        and r["won"] == sum(v == "won" for v in actions.values())
        and r["lost"] == sum(v == "lost" for v in actions.values()),
        "Unexpected replay totals.",
    )
    return actions


def verify_phase(data, start, index, phase):
    entry = data["phases"][phase]
    event = entry["events"]
    info, e = entry["receipt"], entry["evidence"]
    check = start["checks"][index]
    verify(
        all(info[k] == v for k, v in check.items()) and info["status"] == "completed",
        "Maker configuration changed.",
    )
    counts = Counter(row["kind"] for row in event)
    verify(
        dict(counts) == info["calls"] and counts["userMessage"] == PHASES.index(phase) + 1,
        "Turn count differs.",
    )
    verify(
        info["seconds"] <= LIMITS["seconds"]
        and info["usage"]["outputTokens"] <= LIMITS["output_tokens"]
        and counts["commandExecution"] <= LIMITS["command_calls"],
        "Maker budget exceeded.",
    )
    verify(
        e["submitted"]
        == info["input_sha256"]
        == start["author_inputs"][phase]
        == digest(inputs(phase)),
        "The submitted brief changed.",
    )
    seen = [t["content_sha256"] for t in event if t["kind"] == "userMessage"]
    verify(
        e["reported"] == info["reported_input_sha256"] == seen[-1], "The reported input changed."
    )
    verify(
        event[-1].get("message_sha256") == digest(entry["message"]),
        "Last message does not match the event.",
    )
    verify(
        e["phase"] == phase
        and e["files"] == {**start["base"], RULES: sha256(entry["rules"].encode()).hexdigest()},
        "Shared asset changed.",
    )
    browser = entry["browser"]
    paths = check_report(browser)
    verify(
        browser["runtime"] == runtime(entry)
        and set(paths) == ALL
        and browser["positions"] == 40
        and browser["open_branches"] == 0
        and browser["status"] == "complete",
        "Incomplete replay.",
    )
    verify(
        e["public_tests"] == dict(prefixes=40, won=browser["won"], lost=browser["lost"]),
        "Public test disagrees with browser.",
    )
    return dict(
        rules=e["files"][RULES],
        runtime=browser["runtime"],
        seconds=info["seconds"],
        cumulative_output_tokens=info["usage"]["outputTokens"],
        public_tests=e["public_tests"],
        report=browser["report"],
        browser_starts=browser["browser_starts"],
        issues=browser["issue_counts"],
        first_visited_wins={
            id: sum(path[0] == id and state == "won" for path, state in paths.items())
            for id in CHOICES
        },
        losing_prefixes=[
            list(prefix)
            for prefix in product(CHOICES, repeat=2)
            if all(paths[(*prefix, id)] == "lost" for id in CHOICES)
        ],
    )


def calls(slot):
    return [e for e in slot["phases"]["final"]["events"] if e.get("category") == "funatlas"]


def transcripts(slot, enabled):
    events = slot["phases"]["final"]["events"]
    draft = slot["phases"]["draft"]["events"]
    verify(events[: len(draft)] == draft, "The draft is missing from the final transcript.")
    tools = calls(slot)
    verify(
        bool(tools) == enabled and len(tools) == len(slot["responses"]),
        "Unmatched exchange records.",
    )
    verify(
        all(
            e.get("category") in {"funatlas", "discovery"}
            for e in events
            if e["kind"] == "mcpToolCall"
        ),
        "Unknown MCP call.",
    )
    verify(
        all(e.get("tool") == "preview_game" for e in events if e["kind"] == "dynamicToolCall"),
        "Unknown preview.",
    )
    tests: list[dict[str, Any]] = []
    for call, reply in zip(tools, slot["responses"], strict=True):
        verify(
            call["server"] == "funatlas"
            and call["tool"] in NAMES
            and digest(reply) == call["reply_sha256"],
            "Incorrect response digest.",
        )
        data = reply["structuredContent"]
        verify(
            json.loads(reply["content"][0]["text"], object_pairs_hook=no_duplicates) == data,
            "Text and structured response disagree.",
        )
        if call["tool"] == "playtest_game":
            r = data["observed"]
            paths = check_report(r)
            target = slot["phases"][PHASES[len(tests)]]["browser"]
            verify(
                r["runtime"] == target["runtime"]
                and all(check_report(target)[p] == v for p, v in paths.items()),
                "In-session replay did not reproduce.",
            )
            if tests:
                verify(
                    call["arguments"]["compare_to"] == tests[0]["report"]
                    and r["retest"] == compare(tests[0], r),
                    "In-session retest was not matched.",
                )
            tests.append(r)
    verify(len(tests) == (2 if enabled else 0), "Incomplete specialist trial.")
    return dict(
        calls=dict(Counter(t["tool"] for t in tools)),
        specialist_failures=sum(bool(t.get("error") or t["status"] != "completed") for t in tools),
        command_exits=[
            e["exit_code"]
            for e in events
            if e["kind"] == "commandExecution" and e["exit_code"] != 0
        ],
        other_failed=[
            e["kind"]
            for e in events
            if e["kind"] != "commandExecution" and e.get("status", "completed") != "completed"
        ],
        previews=sum(e["kind"] == "dynamicToolCall" for e in events),
        discovery=sum(e.get("category") == "discovery" for e in events),
        trial_reports=[r["report"] for r in tests],
    )


def verify_pair(packet):
    start = packet["start"]
    common = start["checks"][0]["common"]
    verify(
        common == start["checks"][1]["common"]
        and common["isolated"]
        and common["prior_turns"] == common["prior_threads"] == 0
        and common["limits"] == LIMITS,
        "Unequal or reused sessions.",
    )
    verify(
        start["checks"][0]["thread_sha256"] != start["checks"][1]["thread_sha256"]
        and files(HERE / "game") == start["base"],
        "Nonindependent sessions or changed starter.",
    )
    verify(
        set(packet["slots"]) == set(SLOTS) == set(start["access"])
        and sorted(start["access"].values()) == [False, True],
        "Missing control or intervention.",
    )
    results = {}
    for i, name in enumerate(SLOTS):
        slot = packet["slots"][name]
        enabled = start["access"][name]
        expected = {"funatlas": sorted(NAMES)} if enabled else {}
        verify(start["checks"][i]["tools"] == expected, "Unexpected tool profile.")
        metrics = {p: verify_phase(slot, start, i, p) for p in PHASES}
        before, after = (slot["phases"][p]["browser"] for p in PHASES)
        diff = compare(before, after)
        verify(diff == after["retest"], "Mismatched retest.")
        results[name] = dict(
            enabled=enabled,
            **metrics,
            **transcripts(slot, enabled),
            comparisons=dict(Counter(r["comparison"] for r in diff["routes"])),
        )
    for phase in PHASES:
        verify(
            len({s["phases"][phase]["evidence"]["reported"] for s in packet["slots"].values()})
            == 1,
            "Different reported prompts.",
        )
    return dict(digest=digest(packet), model=common["model"], cli=common["cli"], slots=results)


def replay_slot(slot):
    previous = None
    for phase in PHASES:
        row = slot["phases"][phase]
        with tempfile.TemporaryDirectory() as tmp:
            game = Path(tmp) / "game"
            build(game, row)
            verify(
                runtime_check(game) == row["evidence"]["public_tests"], "Public contract changed."
            )
            settings = Options.model_validate(row["browser"]["protocol"]["settings"])
            grant = Grant(game, settings=settings)
            actual = measure(grant, grant.identity(), previous=previous)
            verify(actual == row["browser"], "Check browser version, state, controls and outcomes.")
            previous = actual


def load() -> dict[str, Any]:
    packet = unpack(ARCHIVE)
    verify(verify_pair(packet) == read(SUMMARY), "Maker results changed.")
    return packet


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--collect", action="store_true", help="Import an already finished paired session."
    )
    p.add_argument("--browser", action="store_true", help="Re-run 216 offline browser starts.")
    args = p.parse_args()
    if args.collect:
        packet = collect(WORK / "honey")
        metrics = verify_pair(packet)
        store_gzip(ARCHIVE, packet)
        save(SUMMARY, metrics)
    packet = load()
    if args.browser:
        with ThreadPoolExecutor(max_workers=2) as pool:
            list(pool.map(replay_slot, packet["slots"].values()))
    print("Verified both prompts, shared files, four game builds, exchanges and route records.")


if __name__ == "__main__":
    main()
