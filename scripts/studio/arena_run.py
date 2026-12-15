"""Run one precommitted pair with real CLI turns. Inspect the paired receipts before serving."""

import argparse
import asyncio
import json
import os
import secrets
import time
from collections import Counter
from contextlib import AsyncExitStack
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from funatlas.studio.mcp import TOOLS

from .arena_host import CLI_CONFIG, EFFORT, MODEL, host
from .arena_preview import TOOL, preview
from .host import digest, verify
from .isolation import EPOCH, ROOT, manifest

INPUT = ROOT / "eval/v03"
LIMITS = {"seconds": 1500, "output_tokens": 44000, "command_calls": 180, "agent_turns": 1}
THREAD = {
    "cwd": "/game",
    "model": MODEL,
    "ephemeral": True,
    "permissions": "maker",
    "approvalPolicy": "never",
    "allowProviderModelFallback": False,
    "dynamicTools": [TOOL],
}
GUARD = f"""import os,socket,sys
def inaccessible(path):
 try:
  os.stat(path)
  if os.path.isdir(path): os.listdir(path)
  else: return not os.access(path,os.R_OK)
 except OSError: return True
 return False
assert os.getcwd()=='/game'
assert all(inaccessible(p) for p in ['/home/runner/.codex/auth.json','/home/runner/.codex/config.toml',
  '/root','/gate/https.sock','/bridge/mcp.sock','/db','/app',{str(Path.home())!r},'/var/run/postgresql'])
assert not any(k in os.environ for k in ('OPENAI_API_KEY','DEEPSEEK_API_KEY','ANTHROPIC_API_KEY'))
try: socket.create_connection(('127.0.0.1',3128),timeout=1)
except OSError: pass
else: sys.exit(2)
print('isolated')
"""


def clock():
    return datetime.now(UTC).isoformat()


def prepare(game, source=INPUT, *, prompts=None):
    game.mkdir(mode=0o700, parents=True)
    assets = game / "assets"
    assets.mkdir()
    frames = [
        {
            "type": "text",
            "text": ((prompts or source) / "brief.txt").read_text(),
            "text_elements": [],
        }
    ]
    for name in ["scene.png", "hero.png", "cards.png"]:
        path = assets / name
        path.write_bytes((source / "assets" / name).read_bytes())
        path.chmod(0o444)
        os.utime(path, (EPOCH, EPOCH))
        frames.append({"type": "localImage", "path": "/game/assets/" + name})
    for f in [assets, game]:
        os.utime(f, (EPOCH, EPOCH))
    return frames


def save(path, obj):
    pending = path.with_suffix(".tmp")
    pending.write_text(json.dumps(obj, indent=2, ensure_ascii=True) + "\n")
    pending.replace(path)


@dataclass
class Client:
    toolset = TOOLS
    limits = LIMITS
    proc: asyncio.subprocess.Process
    root: Path
    seq: int = 0
    thread: str = ""
    events: list = field(default_factory=list)
    counts: Counter = field(default_factory=Counter)
    usage: dict = field(default_factory=dict)
    start_time: float = 0
    final: list = field(default_factory=list)
    user_input: list = field(default_factory=list)
    done: dict = field(default_factory=dict)

    async def send(self, method, params, notify=False):
        self.seq += 1
        data = {"method": method, "params": params}
        if not notify:
            data["id"] = self.seq
        self.proc.stdin.write((json.dumps(data) + "\n").encode())
        await self.proc.stdin.drain()
        if notify:
            return
        async with asyncio.timeout(95):
            while True:
                frame = await self.read()
                if frame.get("id") == self.seq:
                    if "error" in frame:
                        raise ValueError(
                            f"{method} error: {frame['error'].get('message', '')[:160]}"
                        )
                    return frame.get("result")

    async def read(self):
        line = await self.proc.stdout.readline()
        verify(line, "CLI disconnected")
        frame = json.loads(line)
        method = frame.get("method", "")
        if method == "item/tool/call" and "id" in frame:
            p = frame["params"]
            verify(
                p["tool"] == "preview_game" and p["threadId"] == self.thread, "Unexpected preview"
            )
            result = await asyncio.to_thread(preview, self.root / "game", p["arguments"])
            self.proc.stdin.write(
                (json.dumps({"id": frame["id"], "result": result}) + "\n").encode()
            )
            await self.proc.stdin.drain()
            return {}
        if method and "id" in frame:
            raise ValueError("Disallowed server request " + method)
        p = frame.get("params") or {}
        if method == "item/completed":
            self.record(p["item"])
        elif method == "thread/tokenUsage/updated":
            self.usage = p["tokenUsage"]["total"]
            verify(
                self.usage["outputTokens"] <= self.limits["output_tokens"], "Token limit reached"
            )
        elif method == "turn/completed":
            self.done = p["turn"]
        elif method == "error":
            error = p.get("error", {})
            print("CLI notice", str(error.get("message", ""))[:130], flush=True)
        return frame

    def record(self, item):
        kind = item["type"]
        if kind == "reasoning":
            return
        self.counts[kind] += 1
        entry = {"kind": kind, "time": clock()}
        if kind == "userMessage":
            self.user_input = item["content"]
            entry["content_sha256"] = digest(self.user_input)
        if kind == "agentMessage":
            text = item["text"]
            entry["message_sha256"] = digest(text)
            if item.get("phase") != "commentary":
                self.final.append(text)
        if kind == "mcpToolCall":
            # The CLI exposes generic discovery even with no configured server.
            # Keep the full inventory check at startup and audit calls separately.
            domain_tool = item["server"] == "funatlas" and item["tool"] in self.toolset
            discovery = item["tool"] in {
                "list_mcp_resources",
                "list_mcp_resource_templates",
                "resources/list",
                "resources/templates/list",
                "list_resources",
                "list_resource_templates",
            }
            entry.update(
                server=item["server"],
                tool=item["tool"],
                category="funatlas" if domain_tool else "discovery" if discovery else "other",
                arguments=item["arguments"] if domain_tool else {},
                status=item["status"],
                error=bool(item.get("error") or (item.get("result") or {}).get("isError")),
                reply_sha256=digest(item.get("result")),
                duration_ms=item.get("durationMs"),
            )
            print("Tool", item["server"], item["tool"], item["status"], flush=True)
        if kind == "dynamicToolCall":
            entry.update(
                tool=item.get("tool"), status=item.get("status"), arguments=item.get("arguments")
            )
        if kind == "commandExecution":
            verify(self.counts[kind] <= self.limits["command_calls"], "Command limit")
            entry.update(
                command_sha256=digest(item.get("command")),
                status=item.get("status"),
                exit_code=item.get("exitCode"),
            )
        if kind == "fileChange":
            entry.update(status=item["status"], changes_sha256=digest(item["changes"]))
        if kind in {"webSearch", "imageGeneration", "collabAgentToolCall", "subAgentActivity"}:
            raise ValueError("Unexpected extra resource")
        self.events.append(entry)
        with (self.root / "events.jsonl").open("a") as f:
            print(json.dumps(entry, ensure_ascii=True), file=f)
        if len(self.events) % 8 == 1:
            print("Items", dict(self.counts), "Output", self.usage.get("outputTokens"), flush=True)

    async def check(self, treatment):
        await self.send(
            "initialize",
            {
                "clientInfo": {
                    "name": "design_comparison",
                    "title": "Design comparison",
                    "version": "0.3.0",
                },
                "capabilities": {"experimentalApi": True},
            },
        )
        await self.send("initialized", {}, True)
        verify(not (await self.send("thread/list", {"limit": 1}))["data"], "Prior history")
        probe = await self.send(
            "command/exec",
            {
                "command": ["python3", "-c", GUARD],
                "cwd": "/game",
                "permissionProfile": "maker",
                "timeoutMs": 9000,
            },
        )
        verify(
            probe["exitCode"] == 0 and probe["stdout"].strip() == "isolated",
            f"Invalid worker isolation {probe['exitCode']} " + probe.get("stderr", "")[:90],
        )
        result = await self.send("thread/start", THREAD)
        t = result["thread"]
        self.thread = t["id"]
        verify(
            t["ephemeral"]
            and t["cwd"] == "/game"
            and not t["turns"]
            and not result.get("instructionSources"),
            "Unclean context",
        )
        verify(result["model"] == MODEL and result["reasoningEffort"] == EFFORT, "Model mismatch")
        services = await self.send("mcpServerStatus/list", {"threadId": self.thread, "limit": 64})
        inventory = {v["name"]: sorted(v["tools"]) for v in services["data"]}
        verify(
            not services.get("nextCursor")
            and inventory == ({"funatlas": sorted(self.toolset)} if treatment else {}),
            "Service inventory mismatch",
        )
        skills = await self.send("skills/list", {"cwds": ["/game"], "forceReload": True})
        items = skills["data"][0]
        verify(
            not items["errors"] and all(s["scope"] == "system" for s in items["skills"]),
            "Unexpected skills",
        )
        common = {
            k: result.get(k)
            for k in [
                "model",
                "reasoningEffort",
                "modelProvider",
                "approvalPolicy",
                "serviceTier",
                "activePermissionProfile",
                "cwd",
                "instructionSources",
            ]
        }
        common.update(
            cli=t["cliVersion"],
            skills=sorted(s["name"] for s in items["skills"]),
            preview=TOOL["name"],
            prior_turns=0,
            prior_threads=0,
            isolated=True,
            base_config_sha256=digest(CLI_CONFIG),
            limits=self.limits,
            thread_request_sha256=digest(THREAD),
        )
        return {"common": common, "tools": inventory, "thread_sha256": digest(self.thread)}


async def probe(root, marker):
    game = root / "game"
    game.mkdir(parents=True)
    async with host(game, marker) as (proc, requests):
        c = Client(proc, root)
        info = await c.check(marker)
        print(
            "Probe",
            info["common"]["model"],
            info["common"]["reasoningEffort"],
            len(info["tools"].get("funatlas", [])),
            requests,
            flush=True,
        )
        return info


async def author(client, frames, settings, requests, barrier):
    info = {**settings, "started": clock(), "input_sha256": digest(frames)}
    await barrier.wait()
    t = time.monotonic()
    info["submitted"] = clock()
    try:
        async with asyncio.timeout(client.limits["seconds"]):
            initial = await client.send(
                "turn/start",
                {"threadId": client.thread, "input": frames, "model": MODEL, "effort": EFFORT},
            )
            print("Submitted turn", client.root.name, initial["turn"]["status"], flush=True)
            info["turn_sha256"] = digest(initial["turn"]["id"])
            checkpoint = client.root / "checkpoint.json"
            tick = 0
            while not client.done:
                await client.read()
                now = time.monotonic()
                if now >= tick:
                    save(
                        checkpoint,
                        dict(
                            info,
                            observed=clock(),
                            status="in_progress",
                            usage=client.usage,
                            calls=dict(client.counts),
                            reported_input_sha256=digest(client.user_input),
                        ),
                    )
                    tick = now + 5
            status = client.done["status"]
            info["status"] = status
            if status != "completed":
                err = client.done.get("error") or {}
                print("Turn status", status, str(err.get("message", ""))[:180], flush=True)
                return False
            return True
    except (TimeoutError, ValueError, RuntimeError) as exc:
        info["status"] = "incomplete"
        info["error"] = type(exc).__name__
        print("Stopped", client.root.name, type(exc).__name__, str(exc)[:140], flush=True)
        return False
    finally:
        info.update(
            ended=clock(),
            seconds=round(time.monotonic() - t, 2),
            usage=client.usage,
            calls=dict(client.counts),
            reported_input_sha256=digest(client.user_input),
            inference_endpoints=dict(requests),
        )
        save(client.root / "receipt.json", info)
        if client.final:
            (client.root / "summary.md").write_text("\n\n".join(client.final) + "\n")
        print("Finished", client.root.name, info.get("status"), info["calls"], flush=True)


async def pair(out):
    out.mkdir(parents=True, exist_ok=False, mode=0o700)
    order = [False, True]
    secrets.SystemRandom().shuffle(order)
    barrier = asyncio.Barrier(2)
    workers = []
    async with AsyncExitStack() as stack:
        for i, enabled in enumerate(order):
            root = out / ("slot-" + str(i + 1))
            game = root / "game"
            frames = prepare(game)
            proc, requests = await stack.enter_async_context(host(game, enabled))
            c = Client(proc, root)
            workers.append((c, frames, enabled, requests))
        checks = await asyncio.gather(*(c.check(enabled) for c, _, enabled, _ in workers))
        verify(checks[0]["common"] == checks[1]["common"], "Different model, skills or environment")
        verify(checks[0]["thread_sha256"] != checks[1]["thread_sha256"], "Repeated thread")
        verify(workers[0][1] == workers[1][1], "Prompt or image order changed")
        files = [manifest(c.root / "game") for c, *_ in workers]
        verify(files[0] == files[1] and len(files[0]) == 3, "Starting material changed")
        contract = {
            "protocol": "independent-builds/1",
            "created": clock(),
            "instruction_sha256": digest(workers[0][1][0]["text"]),
            "input_sha256": digest(workers[0][1]),
            "common": checks[0]["common"],
            "arms": [{"tools": v["tools"], "thread_sha256": v["thread_sha256"]} for v in checks],
            "assets": files[0],
            "order_randomized": True,
        }
        save(out / "protocol.json", contract)
        print("Validated both contexts. Starting independent game builds.", flush=True)
        complete = await asyncio.gather(
            *(
                author(c, frames, checks[i], requests, barrier)
                for i, (c, frames, _, requests) in enumerate(workers)
            )
        )
    verify(all(complete), "Retain the incomplete pair for diagnosis")
    for client, *_ in workers:
        files = manifest(client.root / "game", max_bytes=50 * 1024 * 1024)
        save(client.root / "output.json", files)
        verify(
            [k for k in files if k["path"].startswith("assets/")] == contract["assets"],
            "Artwork changed",
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument(
        "--live",
        required=True,
        action="store_true",
        help="Use the active Codex CLI subscription for two real turns",
    )
    args = parser.parse_args()
    asyncio.run(pair(args.out.resolve()))
