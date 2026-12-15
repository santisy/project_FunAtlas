"""Validate the refreshed treatment against the archived control, without rewriting the pilot."""

import argparse
import json
from pathlib import Path

from funatlas.studio.engine import Advice

from .arena_exchange import PILOT, activity, review
from .arena_feedback import metadata, pair_id
from .arena_pilot import _verified
from .arena_site import FILES, build_record, calls, read, render, sha, verified_assets
from .host import digest, verify
from .isolation import ROOT

TRIAL = ROOT / "eval/v02/wispwood"
RECORDS = ROOT / "docs/v02/results/wispwood"


def lines(path: Path):
    return [json.loads(line) for line in path.read_bytes().splitlines()]


def verify_trial(trial: Path, old_side):
    prior = read(PILOT / "protocol.json")
    protocol = read(trial / "protocol.json")
    folder = trial / "slot-2"
    receipt = read(folder / "receipt.json")
    events = lines(folder / "events.jsonl")
    common = prior["common"]
    verify(protocol["previous"] == digest(prior), "Different control protocol")
    for key in ("input_sha256", "instruction_sha256", "common", "assets"):
        verify(protocol[key] == prior[key], "Unmatched starting materials or settings")
    verify(
        protocol["arms"][0] == prior["arms"][0] and protocol["reused"] == "slot-1",
        "Wrong control arm",
    )
    verify(not protocol["order_randomized"], "The refreshed pair uses a fixed mapping")
    verify(
        receipt["status"] == "completed" and receipt["common"] == common, "Incomplete maker turn"
    )
    verify(
        receipt["thread_sha256"] not in [a["thread_sha256"] for a in prior["arms"]],
        "Reused session",
    )
    verify(receipt["tools"] == prior["arms"][1]["tools"], "Unexpected tools")
    verify(
        common["isolated"] and common["prior_turns"] == common["prior_threads"] == 0,
        "History present",
    )
    verify(receipt["input_sha256"] == prior["input_sha256"], "Input changed")
    for key in ("thread_sha256", "tools"):
        verify(protocol["arms"][1][key] == receipt[key], "Mismatched logged context")
    limits = common["limits"]
    verify(receipt["seconds"] <= limits["seconds"], "Time budget")
    verify(receipt["usage"]["outputTokens"] <= limits["output_tokens"], "Token budget")
    verify(receipt["calls"]["userMessage"] == limits["agent_turns"] == 1, "Unexpected user turns")
    verify(receipt["calls"].get("commandExecution", 0) <= limits["command_calls"], "Command budget")
    verify(
        sum(e["kind"] == "mcpToolCall" for e in events) == receipt["calls"]["mcpToolCall"],
        "Missing exchanges",
    )
    messages = [e for e in events if e["kind"] == "userMessage"]
    verify(
        len(messages) == 1
        and messages[0]["content_sha256"]
        == receipt["reported_input_sha256"]
        == old_side["messageHash"],
        "Unequal user messages",
    )
    outputs = {f["path"]: f for f in read(folder / "output.json")}
    verify(all(outputs[row["path"]] == row for row in prior["assets"]), "Reference assets changed")
    for name in FILES:
        verify(
            sha((folder / "game" / name).read_bytes()) == outputs[name]["sha256"],
            "Maker output changed",
        )
    final = (folder / "summary.md").read_text().strip()
    verify(
        any(e.get("message_sha256") == digest(final) for e in events), "Unrecorded final summary"
    )
    return events, final


def exchanges(folder: Path, events):
    rows = []
    records = [e for e in events if e["kind"] == "mcpToolCall" and e["server"] == "funatlas"]
    files = sorted((folder / "responses").glob("*.json"))
    for index, (event, path) in enumerate(zip(records, files, strict=True), 1):
        reply = read(path)
        verify(
            path.stem == f"{index:03}" and digest(reply) == event["reply_sha256"], "Response drift"
        )
        success = event["status"] == "completed" and not event["error"]
        if success and event["tool"] == "consult_design":
            Advice.model_validate(reply["structuredContent"])
        rows.append(
            dict(
                time=event["time"],
                tool=event["tool"],
                duration_ms=event["duration_ms"],
                success=success,
                arguments=event["arguments"],
                args_sha256=digest(event["arguments"]),
                reply=reply,
                reply_sha256=digest(reply),
            )
        )
    return rows


def verified_run(folder: Path, game_sha: str):
    report = read(folder / "report.json")
    steps = lines(folder / "clicks.jsonl")
    access = read(folder / "access.json")
    verify(
        report["files"] == access["files"] and report["files"]["index.html"] == game_sha,
        "Playthrough used different build",
    )
    verify(report["seed"] == access["seed"] == 733, "Different start")
    verify(report["traceHash"] == digest(steps), "Trace hash mismatch")
    verify(len(steps) == report["clicks"] == report["replayed"] and steps, "No verified replay")
    previous = steps[0]["before"]
    for i, (step, move) in enumerate(zip(steps, report["moves"], strict=True), 1):
        verify(step["step"] == i and step["before"] == previous, "Broken step order")
        verify(all(step[k] == v for k, v in move.items()), "Run summary drift")
        verify(
            move["label"] in step["labels"] and move["before"] != move["after"], "Unverified click"
        )
        previous = step["after"]
    verify(report["terminal"] == previous, "Terminal state mismatch")
    if fork := report.get("branch"):
        step = steps[fork["step"] - 1]
        expected, alt = fork["observed"], fork["alternative"]
        verify(
            fork["before"] == step["before"] and expected["after"] == step["after"],
            "Mismatched branch",
        )
        verify(
            expected["action"] == step["action"] and alt["action"] != step["action"],
            "Repeated action",
        )
        verify(alt["label"] in step["labels"], "Unrecorded alternative")
    Advice.model_validate(report["critique"])
    return report


def qa(folder: Path, build):
    outcome = read(folder / "verification.json")
    verify(not outcome["errors"] and not outcome["node_exit"], "Browser or rules errors")
    verify(outcome["files"]["index.html"] == build["sha256"], "Stale acceptance test")
    verify(len(outcome["viewports"]) >= 6 and outcome["walks"]["seeds"] >= 128, "Unfinished checks")
    required = {(i, o) for i in ["mouse", "touch", "keyboard"] for o in ["win", "loss"]}
    verify({(r["input"], r["outcome"]) for r in outcome["routes"]} == required, "Missing route")
    controls = read(folder / "controls.json")
    verify(not controls["problems"] and controls["scenarios"], "Unfinished UI checks")
    data = {k: outcome[k] for k in ("routes", "walks")}
    data["controls"] = controls["scenarios"]
    if (folder / "openings.json").exists():
        opening = read(folder / "openings.json")
        data["opening"] = {k: opening[k] for k in ("seed", "sequences", "outcomePairs", "frontier")}
    return data


def pair(*, online=False, trial=TRIAL, records=RECORDS):
    _, _, builds = _verified()
    archive = review(PILOT, metadata(builds), online=online)
    control = archive["sides"][0]
    folder = trial / "slot-2"
    events, summary = verify_trial(trial, control)
    art = verified_assets(read(trial / "protocol.json"))
    successes = calls(events, True)
    builds[1] = build_record(folder / "game", successes)
    rows = exchanges(folder, events)
    verify([r["tool"] for r in rows if r["success"]] == successes, "Wrong successful calls")
    initial = next(e for e in events if e["kind"] == "userMessage")
    previews = [
        {k: e[k] for k in ("time", "arguments", "status")}
        for e in events
        if e["kind"] == "dynamicToolCall" and e["tool"] == "preview_game"
    ]
    control.update(qa(records / "slot-1", builds[0]))
    run = verified_run(records / "player", builds[1]["sha256"])
    description = read(records / "description.json")
    verify(description["sha256"] == builds[1]["sha256"], "Wrong game description")
    side = {
        "name": description["name"],
        "mechanic": description["mechanic"],
        "deck": description["deck"],
        "authorSummary": summary,
        "discovery": activity(events),
        "completion": "completed",
        "commandCount": sum(e["kind"] == "commandExecution" for e in events),
        "messageHash": initial["content_sha256"],
        "started": initial["time"],
        "calls": rows,
        "previews": previews,
        "playthrough": run,
        **qa(records / "slot-2", builds[1]),
    }
    data = metadata(builds)
    pid = pair_id(data)
    archive.update(
        pilot=False,
        revision=True,
        studio=online,
        original=data,
        originalId=pid,
        fixedAssignment=1,
        sides=[control, side],
    )
    return render(art, builds, review=archive), {pid: data}


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", required=True, type=Path)
    args = cli.parse_args()
    html, catalog = pair()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(html)
    print(args.out.name, sha(args.out.read_bytes()), list(catalog))
