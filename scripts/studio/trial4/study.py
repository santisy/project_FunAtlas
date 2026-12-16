"""Matched Sky Post experiments using real ephemeral Codex sessions and private MCP."""

import argparse
import asyncio
import os
import secrets
import shutil
from contextlib import AsyncExitStack
from pathlib import Path

from funatlas.encoder_assets import MODEL_REV
from funatlas.studio.fieldwork import expanded_pack
from funatlas.studio.indexing import edition_id

from ..arena_host import CONSULTATION, DESIGN_PROFILE, host
from ..arena_run import author, clock, save
from ..arena_site import SLOTS, sha
from ..diner_run import Maker, second_turn
from ..game_player import public_critique
from ..host import digest, verify
from ..isolation import EPOCH, manifest
from ..playtest_client import exercise
from ..revision import verified_run
from .domain import ART, INPUT, PAIRS, checker, compile_route, embedded, page, proof
from .reviewer import FlightReview

PROTOCOL = "sky-post/two-matched-turns/1"
FILES = (
    "events.jsonl",
    "receipt.json",
    "summary.md",
    "output.json",
    "route.js",
    "chart.json",
    "proof.json",
)
REVIEW = ("access.json", "clicks.jsonl", "delivery.json", "report.json")
POLICY = (
    "Two independent makers. Equal per-turn time and cumulative command and output limits. "
    "One maker can consult FunAtlas and read a playthrough of its own draft before revision. "
    "Both finals are sealed before separate automated checks. Human labels are randomized again."
)


class SkyMaker(Maker):
    toolset = Maker.toolset | {"compare_player_views", "inspect_change_context"}
    _startup: str | None = None

    async def check(self, treatment):
        self._startup = "starting" if treatment else None
        return await super().check(treatment)

    async def read(self):
        frame = await super().read()
        if frame.get("method") == "mcpServer/startupStatus/updated":
            event = frame["params"]
            if event["name"] == "funatlas" and self._startup is not None:
                self._startup = event["status"]
        return frame

    async def send(self, method, params, notify=False):
        # Native inventory discovery opens its own connection. Let the real
        # thread finish loading the index first. A successful inventory alone
        # cannot prove that the thread's own client started successfully.
        if method == "mcpServerStatus/list" and self._startup is not None:
            async with asyncio.timeout(60):
                while self._startup == "starting":
                    await self.read()
            verify(self._startup == "ready", "FunAtlas did not start in the maker thread")
        return await super().send(method, params, notify)


def materials(pair):
    verify(pair in PAIRS, "Unknown experiment")
    contents = {
        "index.html": page().encode(),
        "check.cjs": checker(pair).encode(),
        **{f"assets/{name}.png": (INPUT / f"assets/{name}.png").read_bytes() for name in ART},
    }
    if pair == "revision":
        contents["route.js"] = (INPUT / "starter.js").read_bytes()
    return contents


def frames(pair):
    text = (INPUT / f"{pair}.txt").read_text() + "\n" + (INPUT / "contract.txt").read_text()
    return [
        {"type": "text", "text": text, "text_elements": []},
        *({"type": "localImage", "path": f"/game/assets/{name}.png"} for name in ART),
    ]


def prepare(game, pair):
    (game / "assets").mkdir(mode=0o700, parents=True)
    for name, data in materials(pair).items():
        path = game / name
        path.write_bytes(data)
        path.chmod(0o644 if name == "route.js" else 0o444)
        os.utime(path, (EPOCH, EPOCH))
    for folder in (game / "assets", game):
        os.utime(folder, (EPOCH, EPOCH))
    return frames(pair)


def protocol(pair, checks, inputs, files, edition):
    verify(checks[0]["common"] == checks[1]["common"], "Different maker environments")
    verify(checks[0]["thread_sha256"] != checks[1]["thread_sha256"], "Reused thread")
    verify(inputs[0] == inputs[1] == frames(pair), "Different inputs")
    verify(files[0] == files[1], "Different starting materials")
    return {
        "protocol": PROTOCOL,
        "pair": pair,
        "edition": edition,
        "created": clock(),
        "common": checks[0]["common"],
        "materials": files[0],
        "order_randomized": True,
        "input_sha256": digest(inputs[0]),
        "approved_tool": CONSULTATION.strip(),
        "service_profile_sha256": digest(DESIGN_PROFILE),
        "instruction_sha256": digest(inputs[0][0]["text"]),
        "review_sha256": digest(second_turn(INPUT)),
        "policy_sha256": sha(FlightReview.policy.encode()),
        "review_question": FlightReview.question,
        "arms": [{k: v[k] for k in ("tools", "thread_sha256")} for v in checks],
        "policy": POLICY,
    }


def check_output(output, starting, *, keep_draft):
    expected = {r["path"]: r for r in starting}
    files = {r["path"]: r for r in output}
    verify(len(files) == len(output) and set(files) == set(expected) | {"route.js"}, "Wrong files")
    for name, row in expected.items():
        if name != "route.js" or keep_draft:
            verify(files[name] == row, f"Shared file changed, {name}")


def snapshot(client, phase, contract):
    root = client.root
    target = root / phase
    (target / "sealed").mkdir(parents=True)
    output = manifest(root / "game")
    check_output(output, contract["materials"], keep_draft=phase == "draft")
    for name in ("receipt.json", "summary.md", "events.jsonl"):
        shutil.copyfile(root / name, target / name)
    save(target / "output.json", output)
    source = target / "route.js"
    shutil.copyfile(root / "game" / "route.js", source)
    row = next(r for r in output if r["path"] == "route.js")
    verify(sha(source.read_bytes()) == row["sha256"], "Route changed during capture")
    chart = compile_route(source, pair=contract["pair"])
    (target / "chart.json").write_text(embedded(chart) + "\n")
    result = proof(chart)
    runtime = page(chart)
    (target / "sealed/index.html").write_text(runtime)
    result["build"] = sha(runtime.encode())
    save(target / "proof.json", result)
    print(root.name, phase, result["build"], flush=True)
    client.done.clear()
    client.final.clear()
    client.user_input.clear()


def handoff(report):
    """Supply measured alternatives separately from a model's proposed interpretation."""
    critique = public_critique(report)
    return {
        "status": "complete",
        "build": report["files"]["index.html"],
        "seed": report["seed"],
        "outcome": report["outcome"],
        "clicks": report["clicks"],
        "replayed": report["replayed"],
        "traceHash": report["traceHash"],
        "observations": report["reviewInput"],
        "decision": report["decision"],
        "feedback": {
            "status": critique.get("status", "hypothesis"),
            **{
                k: critique[k]
                for k in ("answer", "mechanism", "experiment", "references", "sources", "question")
            },
            "contrast": critique.get("contrast"),
        },
        "actions": [
            {key: row[key] for key in ("step", "action", "label", "result")}
            for row in report["moves"]
        ],
    }


async def play(folder):
    game = folder / "sealed"
    out = folder / "player"
    delivery = await exercise(game, out, INPUT / "assets", sky=True)
    report = verified_run(out, sha((game / "index.html").read_bytes()))
    verify(
        report["outcome"] in {"won", "lost"}
        and delivery["returned_moves"] == report["clicks"] == 6,
        "Incomplete flight",
    )
    return report


async def build(pair: str, out: Path, *, live=False):
    """Run both drafts, then both revisions. Never start a replacement maker on failure."""
    os.umask(0o077)
    verify(os.getenv("FUNATLAS_EDITION") == "v04", "Explicitly select the v04 library")
    edition = edition_id(expanded_pack(), MODEL_REV)
    out.mkdir(parents=True, exist_ok=False)
    order = [True, False]
    secrets.SystemRandom().shuffle(order)
    workers = []
    async with AsyncExitStack() as stack:
        for name, enabled in zip(SLOTS, order, strict=True):
            root = out / name
            game = root / "game"
            inputs = prepare(game, pair)
            proc, requests = await stack.enter_async_context(
                host(game, enabled, design=True, handoff=root / "handoff.json" if enabled else None)
            )
            workers.append((SkyMaker(proc, root), inputs, enabled, requests))
        checks = await asyncio.gather(*(c.check(enabled) for c, _, enabled, _ in workers))
        contract = protocol(
            pair,
            checks,
            [w[1] for w in workers],
            [manifest(w[0].root / "game") for w in workers],
            edition,
        )
        save(out / "protocol.json", contract)
        print(pair, "Verified matched, isolated contexts", flush=True)
        if not live:
            return

        async def turn(i, phase, barrier):
            client, inputs, _, requests = workers[i]
            prompt = inputs if phase == "draft" else second_turn(INPUT)
            done = await author(client, prompt, checks[i], requests, barrier)
            verify(done, "Authoring did not finish")
            await asyncio.to_thread(snapshot, client, phase, contract)

        for phase in ("draft", "final"):
            barrier = asyncio.Barrier(2)
            outcomes = await asyncio.gather(
                *(turn(i, phase, barrier) for i in range(2)), return_exceptions=True
            )
            for outcome in outcomes:
                if isinstance(outcome, BaseException):
                    raise outcome
            if phase == "draft":
                root = workers[order.index(True)][0].root
                save(root / "handoff.json", handoff(await play(root / phase)))

    # Both ephemeral maker sessions have ended before any final result is produced.
    for slot in SLOTS:
        await play(out / slot / "final")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pair", choices=PAIRS, required=True)
    parser.add_argument("--out", required=True, type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true", help="Probe isolation only, no maker turn")
    mode.add_argument("--live", action="store_true", help="Run metered maker and reviewer turns")
    args = parser.parse_args()
    asyncio.run(build(args.pair, args.out.resolve(), live=args.live))
