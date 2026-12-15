"""Drive an installed Codex CLI through its app-server protocol. Never request model inference."""

import asyncio
import json
from contextlib import asynccontextmanager
from hashlib import sha256

from .bridge import close
from .isolation import binary

ALLOWED = {
    "initialize",
    "initialized",
    "thread/start",
    "mcpServerStatus/list",
    "mcpServer/tool/call",
    "skills/list",
    "thread/list",
}
THREAD = {
    "cwd": "/game",
    "ephemeral": True,
    "sandbox": "workspace-write",
    "approvalPolicy": "never",
}


def digest(value):
    return sha256(
        json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()
    ).hexdigest()


def native_cli():
    cli = binary("codex")
    with cli.open("rb") as file:
        if file.read(4) == b"\x7fELF":
            return cli
    platforms = list(cli.parents[1].glob("node_modules/@openai/codex-linux-*/vendor/*/bin/codex"))
    if len(platforms) != 1:
        raise RuntimeError("Expected one installed Linux Codex CLI binary.")
    return platforms[0].resolve()


def verify(ok, reason):
    if not ok:
        raise ValueError(reason)


class AppServer:
    def __init__(self, proc):
        self.client = proc
        self.history = []

    async def send(self, method, params, *, notify=False):
        verify(method in ALLOWED, "Disallowed probe method")
        self.history.append(method)
        seq = len(self.history)
        frame = {"jsonrpc": "2.0", "method": method, "params": params}
        if not notify:
            frame["id"] = seq
        self.client.stdin.write((json.dumps(frame) + "\n").encode())
        await self.client.stdin.drain()
        if notify:
            return None
        async with asyncio.timeout(70):
            while True:
                line = await self.client.stdout.readline()
                verify(line, "CLI exited before " + method)
                item = json.loads(line)
                if "id" not in item:
                    continue
                verify(item["id"] == seq and "method" not in item, "Unexpected client-side request")
                if "error" in item:
                    raise ValueError(f"CLI rejected {method} (code {item['error'].get('code')})")
                return item["result"]

    async def start(self):
        await self.send(
            "initialize",
            {
                "clientInfo": {
                    "name": "research_probe",
                    "title": "Research probe",
                    "version": "0.2.0",
                },
                "capabilities": {"experimentalApi": True},
            },
        )
        await self.send("initialized", {}, notify=True)
        past = await self.send("thread/list", {"limit": 2})
        verify(not past["data"], "Unexpected preexisting thread")
        result = await self.send("thread/start", THREAD)
        data = result["thread"]
        self.key = data["id"]
        verify(
            data["ephemeral"] and data["cwd"] == "/game" and not data["turns"],
            "Expected empty, ephemeral thread",
        )
        verify(not result.get("instructionSources"), "External instruction source")
        contents = await self.send("skills/list", {"cwds": ["/game"], "forceReload": True})
        entries = contents["data"]
        verify(len(entries) == 1 and not entries[0]["errors"], "Unexpected skill directory")
        skills = entries[0]["skills"]
        verify(all(s.get("scope") == "system" for s in skills), "Extra skills")
        baseline = {
            k: result.get(k)
            for k in (
                "model",
                "modelProvider",
                "reasoningEffort",
                "serviceTier",
                "sandbox",
                "approvalPolicy",
                "cwd",
                "multiAgentMode",
                "instructionSources",
            )
        }
        return {
            "cli": data["cliVersion"],
            "ephemeral": True,
            "prior_threads": 0,
            "prior_turns": 0,
            "instruction_sources": 0,
            "bundled_skills": sorted(s["name"] for s in skills),
            "thread_request_sha256": digest(THREAD),
            "settings_sha256": digest(baseline),
        }

    async def inventory(self):
        page = await self.send("mcpServerStatus/list", {"threadId": self.key, "limit": 64})
        verify(not page.get("nextCursor"), "Uninspected MCP server inventory")
        return page["data"]

    async def call(self, name, arguments):
        params = {"threadId": self.key, "server": "funatlas", "tool": name, "arguments": arguments}
        value = await self.send("mcpServer/tool/call", params)
        verify(
            not value.get("isError") and value.get("structuredContent"), "Failed MCP call " + name
        )
        return value["structuredContent"]


@asynccontextmanager
async def connect(prefix):
    proc = await asyncio.create_subprocess_exec(
        *prefix,
        "codex",
        "app-server",
        "--stdio",
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL,
        cwd="/",
        env={},
        limit=4 * 1024 * 1024,
    )
    try:
        yield AppServer(proc)
    finally:
        await close(proc)
