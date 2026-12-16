"""Replay a project feedback round trip over MCP on one redistributable, frozen game."""

import argparse
import asyncio
import json
import os
from contextlib import ExitStack
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory

from mcp import Client

from funatlas.config import Settings
from funatlas.encoder_assets import MODEL_REV
from funatlas.flash import Flash, request_digest
from funatlas.studio import design_dialogue as dialog
from funatlas.studio.design_model import DesignModel
from funatlas.studio.discovery import cite
from funatlas.studio.engine import Advice
from funatlas.studio.fieldwork import expanded_pack
from funatlas.studio.indexing import edition_id
from funatlas.studio.revisions import Project
from funatlas.studio.service import open_library

from .field.audit import require
from .field.run import receipts
from .game_player import branch, grant, replay
from .game_review import review_server
from .host import digest
from .isolation import ROOT
from .last_chance import analyze
from .playtest_feedback import measured, validate_recovery, validate_replay
from .v4_dialogue_live import validate_writing

GAME = ROOT / "eval/quick/trial/slot-2/draft/game"
ASSETS = ROOT / "eval/diner/assets"
PUBLIC = ROOT / "eval/v04/feedback"
KEY = "gordian-en11-9"
REQUEST = {
    "question": (
        "For the last serving, would you preview its exact outcome or teach the swap again? "
        "Use the pinned complaint as a comparison. Separate any approved replay from that "
        "complaint and identify what we actually observed in this build, if anything. "
        "What observation would change your recommendation?"
    ),
    "brief": (
        "Five selections to fill two cats' orders. Choose one card for the first cat. "
        "The next card, wrapping around, serves the other cat. Then the two cards exchange "
        "positions. Leftover ingredients are harmless. Keep the order and rules fixed."
    ),
    "pins": [KEY],
    "new_project": True,
}
CHALLENGE = {
    "question": (
        "My priority is a chance to change the outcome in this build. Does your recommendation "
        "come in time to help in this run? Challenge my two options if needed. Use the approved "
        "replay to propose one change and tell me what remains unknown."
    ),
    "pins": [KEY],
}


class Recorder:
    """Retain the evidence sent to the writer, separate from what it actually cited."""

    def __init__(self, cache, meter):
        self.cache = cache
        self.cache.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.meter = meter
        self.writes = []
        self.requests = 0

    def __call__(self, stage, body):
        self.requests += 1
        value = receipts(self.cache, self.meter, stage, body)
        if stage == "answer":
            self.writes.append(body)
        return value


async def invoke(client, name, **kwargs):
    response = await client.call_tool(name, kwargs)
    if response.is_error or not response.structured_content:
        raise ValueError(f"Failed to complete {name}")
    return response.structured_content


async def play(client):
    ready = await invoke(client, "playtest_report")
    require(ready["status"] == "ready", "Unexpected playtest state")
    await invoke(client, "start_playtest", build=ready["build"])
    async with asyncio.timeout(240):
        while True:
            result = await invoke(client, "playtest_report")
            if result["status"] == "complete":
                return result
            require(result["status"] == "running", "The granted playtest failed")
            await asyncio.sleep(0.25)


async def consult(client, recorder, phase, request=REQUEST):
    first = len(recorder.writes)
    result = await invoke(client, "consult_design", **request)
    require(len(recorder.writes) > first, "The consultation omitted the writer")
    return {
        "phase": phase,
        "request": request,
        "writer": recorder.writes[-1],
        "reply": result,
    }


async def winning_suffix(client, playtest):
    if playtest["outcome"] != "lost":
        return None
    async with asyncio.timeout(180):
        while True:
            found = await invoke(client, "find_recovery", build=playtest["build"])
            if found["status"] == "found":
                return await invoke(
                    client,
                    "submit_playtest_step",
                    selection={
                        "evidence": KEY,
                        "move": found["step"],
                        "trace": playtest["traceHash"],
                        "include_recovery": True,
                    },
                )
            if found["status"] in {"exhausted", "budget_limit"}:
                return None
            require(found["status"] == "running", "Recovery check failed")
            await asyncio.sleep(0.25)


async def run(lib, recorder, destination, projects):
    project = Project(lib, "serving-study", projects)
    other = Project(lib, "separate-study", projects)
    maker = replace(lib, reviews=project, registered_dialogue=True)
    with review_server(maker, recorder, GAME, destination, assets=ASSETS, limit=5) as server:
        async with Client(server) as client:
            playtest = await play(client)
            move = (playtest.get("branch") or {"step": playtest["clicks"]})["step"]
            selection = {"evidence": KEY, "move": move, "trace": playtest["traceHash"]}
            submitted = await invoke(client, "submit_playtest_step", selection=selection)
            receipt = submitted["receipt"]
            key = receipt["id"]
            require(
                submitted == await invoke(client, "submit_playtest_step", selection=selection)
                and project().revision is None
                and len(project.entries()) == 1,
                "A pending or repeated observation changed the project",
            )
            results = [await consult(client, recorder, "pending")]
            project.decide(key, receipt["step"], "attach", share=True)
            attached = await invoke(client, "feedback_status", id=key)
            require(project().shared(KEY) and not other().shared(KEY), "Project boundary failure")
            results.append(await consult(client, recorder, "shared"))
            recovered = await winning_suffix(client, playtest)
            extra = []
            challenge = None
            if recovered:
                recovery_id = recovered["receipt"]["id"]
                project.decide(recovery_id, 1, "attach", share=True)
                active = await invoke(client, "feedback_status", id=recovery_id)
                results.append(await consult(client, recorder, "recovery"))
                challenge = await consult(client, recorder, "challenge", CHALLENGE)
                project.decide(recovery_id, active["step"], "withdraw")
                extra = [
                    recovered["receipt"],
                    active,
                    await invoke(client, "feedback_status", id=recovery_id),
                ]
            project.decide(key, attached["step"], "withdraw")
            withdrawn = await invoke(client, "feedback_status", id=key)
            results.append(await consult(client, recorder, "withdrawn"))
            scope = await invoke(
                client,
                "submit_feedback",
                evidence=KEY,
                category="scope",
                observation="The reference describes an interaction in a different game.",
            )
            project.decide(scope["id"], scope["step"], "exclude")
            # A rejected pin must never reach the planner or writer.
            before = recorder.requests
            rejected = await client.call_tool("consult_design", REQUEST)
            require(
                rejected.is_error
                and recorder.requests == before
                and "Remove that pin" in rejected.content[0].text
                and project().excluded == [KEY]
                and not other().excluded,
                "Project suppression failed",
            )
            excluded = await invoke(client, "feedback_status", id=scope["id"])
            project.decide(scope["id"], excluded["step"], "withdraw")
            require(not project().excluded and not other().revision, "Scope did not reset")
    result = {
        "edition": lib.edition,
        "dataset": lib.pack.revision,
        "nomination": submitted,
        "recovery": recovered,
        "challenge": challenge,
        "recovery_receipts": extra,
        "receipts": [
            receipt,
            attached,
            withdrawn,
            scope,
            excluded,
            project.status(scope["id"]).model_dump(),
        ],
        "consultations": results,
        "other_project_unchanged": not other().revision,
        "excluded_pin_blocked": rejected.is_error,
    }
    (destination / "study.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    return verify(lib.pack, destination, lib.edition)


def final_writer(turn):
    """Bind a captured writer even if additional feasibility checks follow it."""
    reply = turn["reply"]
    last = next((r for r in reversed(reply["receipts"]) if r["stage"] == "answer"), None)
    require(
        last and last["input_sha256"] == request_digest(turn["writer"]),
        "No matching final writer receipt",
    )
    return json.loads(turn["writer"]["messages"][1]["content"])


def checked_writer(turn, pack):
    """Check every attempted draft and feasibility review, even on a correction."""
    reply = turn["reply"]
    advice = Advice.model_validate(reply)
    message = final_writer(turn)
    original = {k: v for k, v in message.items() if k != "rejected_condition"}
    decision = dialog.Decision.model_validate(
        advice.model_dump(include=set(dialog.Decision.model_fields)), context=original
    )
    withheld = validate_writing(reply["receipts"], original, decision)
    require(not withheld, "The feasibility check withheld this recommendation")
    require(
        all(source == cite(pack, source.key) for source in advice.sources)
        and [ref.key for ref in advice.references] == [s.key for s in advice.sources]
        and all(
            ref.key in advice.retrieved and ref.excerpt == cite(pack, ref.key).statement
            for ref in advice.references
        ),
        "The writer cited evidence outside the supplied records",
    )
    return message


def verify(pack, directory: Path, edition: str):
    """Check public artifacts without an API key, a browser, or any project database."""
    study = json.loads((directory / "study.json").read_bytes())
    report = json.loads((directory / "report.json").read_bytes())
    with TemporaryDirectory() as temp:
        files = grant(GAME, Path(temp) / "game", ASSETS)
    checksum = validate_replay(directory, report, files)
    item = study["nomination"]
    move = item["replay"]["move"]
    runtime = digest(files)
    require(
        study["dataset"] == pack.revision
        and study["edition"] == edition
        and item["report_sha256"] == checksum
        and report["seed"] == 733
        and item["replay"] == {"move": move, "runtime": runtime, "trace": report["traceHash"]}
        and item["receipt"]["evidence"] == KEY
        and item["observation"] == measured(report, move, runtime)
        and study["other_project_unchanged"] is True
        and study["excluded_pin_blocked"] is True,
        "Changed feedback study or game grant",
    )
    receipts = study["receipts"]
    require(
        [r["status"] for r in receipts]
        == ["pending", "attach", "withdraw", "pending", "exclude", "withdraw"]
        and [r["step"] for r in receipts] == [1, 2, 3, 1, 2, 3]
        and [r["shared"] for r in receipts] == [False, True, False, False, False, False]
        and receipts[0] == item["receipt"]
        and all(r["evidence"] == KEY for r in receipts)
        and len({r["id"] for r in receipts}) == 2
        and all(r["id"] == receipts[3 * (i // 3)]["id"] for i, r in enumerate(receipts)),
        "Incorrect feedback event sequence",
    )
    hashes = []
    contexts = []
    phases = ["pending", "shared", "withdrawn"]
    recovered = study["recovery"]
    if recovered:
        phases.insert(2, "recovery")
        result = json.loads((directory / "recovery.json").read_bytes())
        k = recovered["replay"]["move"]
        sha = validate_recovery(directory, report, result, k)
        events = study["recovery_receipts"]
        followup = study["challenge"]
        prompt = checked_writer(followup, pack)
        previous = study["consultations"][2]["reply"]["answer"]
        records = prompt["evidence"]
        require(
            followup["request"] == CHALLENGE
            and prompt["ask"] == CHALLENGE["question"]
            and prompt["turn"] == followup["reply"]["turn"] == 2
            and followup["reply"]["edition"] == edition
            and followup["reply"]["revision"]
            and prompt["previous_suggestion"]
            and previous.startswith(prompt["previous_suggestion"])
            and records[0]["key"] == KEY
            and [r["text"] for r in records[0]["project_notes"]]
            == [item["observation"], recovered["observation"]]
            and [r["key"] for r in records] == followup["reply"]["retrieved"]
            and all(r["statement"] == cite(pack, r["key"]).statement for r in records),
            "Unbound follow-up question",
        )
        require(
            recovered["report_sha256"] == checksum
            and recovered["replay"]
            == {"move": k, "runtime": runtime, "trace": report["traceHash"], "recovery": sha}
            and recovered["observation"] == measured(report, k, runtime, result)
            and events[0] == recovered["receipt"]
            and events[0]["id"] not in {r["id"] for r in receipts}
            and all(r["evidence"] == KEY and r["id"] == events[0]["id"] for r in events)
            and [r["status"] for r in events] == ["pending", "attach", "withdraw"]
            and [r["step"] for r in events] == [1, 2, 3]
            and [r["shared"] for r in events] == [False, True, False],
            "Invalid recovery nomination",
        )
    elif study["recovery_receipts"] or study["challenge"]:
        raise ValueError("Unexpected recovery")
    for phase, turn in zip(phases, study["consultations"], strict=True):
        reply = turn["reply"]
        body = turn["writer"]
        message = checked_writer(turn, pack)
        rows = message["evidence"]
        shared = [note for r in rows for note in r.get("project_notes", [])]
        expected = (
            [{"id": item["receipt"]["id"], "text": item["observation"]}]
            if phase in {"shared", "recovery"}
            else []
        )
        if phase == "recovery":
            expected.append({"id": recovered["receipt"]["id"], "text": recovered["observation"]})
        require(
            turn["phase"] == phase
            and turn["request"] == REQUEST
            and reply["edition"] == edition
            and reply["turn"] == message["turn"] == 1
            and message["ask"] == REQUEST["question"]
            and message["game"] == REQUEST["brief"]
            and message["pins"] == REQUEST["pins"]
            and not message["previous_suggestion"]
            and rows[0]["key"] == KEY
            and shared == rows[0].get("project_notes", []) == expected
            and (item["observation"] in body["messages"][1]["content"]) == bool(expected)
            and [row["key"] for row in rows] == reply["retrieved"]
            and all(row["statement"] == cite(pack, row["key"]).statement for row in rows)
            and reply["receipts"][-1]["stage"] == "answer",
            "The writer did not receive the expected project state",
        )
        hashes.append(request_digest(body))
        for row in rows:
            row.pop("project_notes", None)
        contexts.append(message)
    require(
        all(x == contexts[0] for x in contexts)
        and hashes[0] == hashes[-1]
        and len(set(hashes)) == len(phases) - 1,
        "A second variable changed in the evidence supplied to the writer",
    )
    return {
        "moves": report["replayed"],
        "outcome": report["outcome"],
        "move": move,
        "writer_inputs": hashes,
    }


def verify_public():
    pack = expanded_pack()
    return verify(pack, PUBLIC, edition_id(pack, MODEL_REV))


def replay_public(directory: Path = PUBLIC):
    """Reproduce the archived controls and search in fresh browsers without a model."""
    report = json.loads((directory / "report.json").read_bytes())
    trace = [json.loads(line) for line in (directory / "clicks.jsonl").read_bytes().splitlines()]
    with TemporaryDirectory() as temp:
        game = Path(temp) / "game"
        validate_replay(directory, report, grant(GAME, game, ASSETS))
        final = replay(game, report["seed"], trace)
        require(
            final.phase == report["outcome"]
            and final.digest == report["terminal"]
            and branch(game, report["seed"], trace, final) == report["branch"],
            "The archived outcome or final alternative changed",
        )
        result = {"clicks": len(trace), "outcome": final.phase}
        if (directory / "recovery.json").is_file():
            alternative = analyze(game, report, budget=500)
            require(alternative["status"] == "found", "Could not reproduce the recovered path")
            validate_recovery(directory, report, alternative, alternative["step"])
            result.update(diverged=alternative["step"], checked=alternative["checked"])
        return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--private", type=Path, help="Use a private destination for a separate run")
    p.add_argument(
        "--live", action="store_true", help="Permit verified game text and prompts to reach Flash"
    )
    p.add_argument(
        "--replay", action="store_true", help="Also click the published paths in fresh browsers"
    )
    args = p.parse_args()
    os.umask(0o077)
    if not args.private:
        if args.live:
            p.error("Provide a fresh --private directory for a live execution.")
        print(verify_public())
        if args.replay:
            print(replay_public())
        return
    if args.replay:
        p.error("Use --replay on the published study without --private or --live.")
    args.private.mkdir(mode=0o700, parents=True, exist_ok=True)
    with ExitStack() as stack:
        lib = stack.enter_context(open_library(Settings(), expanded=True))
        meter = DesignModel(stack.enter_context(Flash())) if args.live else None
        recorder = Recorder(args.private / "receipts", meter)
        projects = Path(stack.enter_context(TemporaryDirectory(dir=args.private)))
        output = args.private / "result"
        print(asyncio.run(run(lib, recorder, output, projects)))


if __name__ == "__main__":
    main()
