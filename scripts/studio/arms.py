"""Two fresh Codex app-server contexts for a transport and material-parity test. No model turn."""

import argparse
import asyncio
import json
import os
import secrets
import tempfile
import tomllib
from contextlib import nullcontext
from hashlib import sha256
from pathlib import Path

from funatlas.config import Settings
from funatlas.studio.mcp import TOOLS

from .bridge import bridge
from .host import connect, digest, native_cli, verify
from .isolation import BASE_ENV, EPOCH, FIXTURE, binary, inside, isolate, manifest, materialize

BRIEF = FIXTURE.parent / "brief.txt"
IMAGES = ["style-desktop.png", "style-phone.png"]
BASE = """check_for_update_on_startup = false
sandbox_mode = "workspace-write"
approval_policy = "never"
web_search = "disabled"

[analytics]
enabled = false
"""
SERVER_PROFILE = """
[mcp_servers.funatlas]
command = "/usr/bin/socat"
args = ["STDIO", "UNIX-CONNECT:/bridge/mcp.sock"]
startup_timeout_sec = 45
tool_timeout_sec = {timeout}
"""
TREATMENT = SERVER_PROFILE.format(timeout=30)
HOME = "/home/runner"
ENV = {"CODEX_HOME": HOME + "/.codex"}
PROBE = """
const fs=require("node:fs"), crypto=require("node:crypto");
const sha = name=>crypto.createHash("sha256").update(fs.readFileSync(name)).digest("hex");
const forbidden=["/db","/run/postgresql","/app","/var/lib/postgresql","/pkgs","/cache","/workspace","/root",
  "/game/.git","/game/AGENTS.md","/home/runner/.ssh","/home/runner/.config","/etc/codex","/home/runner/.codex/auth.json"];
const before=fs.readdirSync("/home/runner/.codex");
const out={
  cwd:process.cwd(),home:fs.readdirSync("/home"),before,environment:process.env,
  blocked:forbidden.every(p=>!fs.existsSync(p)),bridge:fs.existsSync("/bridge/mcp.sock"),
  interfaces:fs.readFileSync("/proc/net/dev","utf8").trimEnd().split("\\n").slice(2).map(s=>s.split(":")[0].trim()),
  game:fs.readdirSync(".").sort().map(name=>[name,sha(name)]),
  node:process.version
};
fs.writeFileSync("/game/.writable","", {flag:"wx"});
fs.unlinkSync("/game/.writable");
console.log(JSON.stringify(out));
"""


def initial_input(game):
    """Prepared for a future turn/start. Neither host receives an inference request in this test."""
    frames = [{"type": "text", "text": BRIEF.read_text(), "text_elements": []}]
    images = []
    for name in IMAGES:
        data = (game / name).read_bytes()
        verify(data.startswith(b"\x89PNG\r\n\x1a\n"), "PNG reference expected")
        frames.append({"type": "localImage", "path": "/game/" + name})
        images.append({"name": name, "bytes": len(data), "sha256": sha256(data).hexdigest()})
    return frames, images


def prepare(root, socket=None):
    game = root / "game"
    files = materialize(FIXTURE, game)
    frames, images = initial_input(game)
    home = root / "empty"
    config = home / ".codex/config.toml"
    config.parent.mkdir(mode=0o700, parents=True)
    config.write_text(BASE + (TREATMENT if socket else ""))
    config.chmod(0o600)
    os.utime(config, (EPOCH, EPOCH))
    options = tomllib.loads(config.read_text())
    servers = options.pop("mcp_servers", {})
    verify(set(servers) == ({"funatlas"} if socket else set()), "Invalid server set")
    verify(options == tomllib.loads(BASE), "Non-MCP configuration difference")
    mounts = [(native_cli(), "/opt/bin/codex"), (binary("node"), "/opt/bin/node")]
    if socket:
        mounts.append((socket, "/bridge/mcp.sock"))
    prefix = isolate(mounts, [(game, "/game"), (home, HOME)], env=ENV)
    probe = json.loads(inside(prefix, "node", "-e", PROBE).stdout)
    verify(probe.pop("bridge") == bool(socket), "Incorrect transport access")
    verify(probe["before"] == ["config.toml"] and probe["home"] == ["runner"], "Home is not fresh")
    verify(probe["interfaces"] == ["lo"] and probe["blocked"], "Unexpected mount or network access")
    verify(probe["environment"] == (BASE_ENV | ENV | {"PWD": "/game"}), "Unexpected environment")
    verify(probe["game"] == [[r["path"], r["sha256"]] for r in files], "Host files disagree")
    os.utime(game, (EPOCH, EPOCH))
    material = {
        "files": files,
        "probe": {k: v for k, v in probe.items() if k != "game"},
        "prompt_sha256": sha256(BRIEF.read_bytes()).hexdigest(),
        "references": images,
        "prepared_input_sha256": digest(frames),
        "common_config_sha256": digest(options),
    }
    return prefix, material


async def exercise(host):
    calls = []

    async def ask(name, **arguments):
        item = await host.call(name, arguments)
        calls.append(
            {
                "tool": name,
                "argument_sha256": digest(arguments),
                "reply_sha256": digest(item),
                "reply_bytes": len(json.dumps(item, ensure_ascii=False).encode()),
            }
        )
        return item

    games = await ask("browse_games", filters={"depth": "focus", "limit": 2})
    edition = games["edition"]
    verify(games["total"] == games["coverage"]["focus"] >= 32, "Focus coverage")
    chosen = await ask(
        "consult_design",
        question={"query": "Should we increase hand size when the first turn is unplayable?"},
    )
    plan = chosen["plan"]
    verify(
        chosen["edition"] == edition
        and plan["study"] == "opening"
        and plan["support"]
        and plan["counter"],
        "Incomplete plan",
    )
    refs = [plan["support"][0]["key"], plan["counter"][0]["key"]]
    notes = await ask("inspect_evidence", edition=edition, keys=refs)
    verify(
        [r["key"] for r in notes["records"]] == refs
        and all("digest" in r for r in notes["records"]),
        "Evidence mismatch",
    )
    again = await ask(
        "consult_design",
        question={
            "query": "What would count as a change in player experience?",
            "edition": edition,
            "study": plan["study"],
            "view": "experience",
            "objection": "measurement",
        },
    )
    verify(
        again["plan"]["study"] == plan["study"]
        and again["plan"]["concern"] == "measurement"
        and again["plan"]["next_check"] != plan["next_check"]
        and not again["reminders"],
        "Objection lost",
    )
    example = await ask(
        "find_examples", filters={"query": "Synthetic Stone", "kind": "change", "operator": "cap"}
    )
    verify(any(r["key"] == "vault-patch03-f" for r in example["results"]), "Missing release change")
    draw = {"deck": 12, "hand": 4, "a": 2, "b": 2, "cost_a": 2, "energy": 2}
    result = await ask("compare_openings", before=draw, after={**draw, "hand": 5})
    verify(
        result["availability_delta_pp"] > 0 and result["playable_delta_pp"] == 0,
        "Bad pair calculation",
    )
    path = await ask(
        "trace_turn",
        turn={
            "energy": 2,
            "capacity": 3,
            "hand": [
                {"id": "scout", "cost": 1},
                {"id": "charge", "cost": 1, "gain": 2, "grants": ["ready"]},
                {"id": "signal", "cost": 3, "requires": ["ready"]},
            ],
            "goal": ["signal"],
            "observed": ["scout", "charge", "signal"],
        },
    )
    verify(
        path["viable_first"] == ["charge"]
        and path["first_lost_opportunity"] == 1
        and path["first_invalid"]["step"] == 3,
        "Turn replay did not separate valid and invalid plays",
    )
    offer = await ask(
        "analyze_refresh",
        shop={"pool": 4, "slots": 3, "minimum_new": 1, "cash": 5, "fee": 2, "buy_price": 4},
    )
    verify(
        offer["guaranteed_target_if_refreshed"] and offer["probability_can_buy_target"] == 0,
        "Bad refresh calculation",
    )
    data = await ask(
        "bound_observation",
        data={"exposed": 50, "success_exposed": 30, "unexposed": 50, "success_unexposed": 20},
    )
    verify(
        data["minimum"]["effect_pp"] == -40 and data["maximum"]["effect_pp"] == 60,
        "Counterfactual ranges",
    )
    verify({c["tool"] for c in calls} == TOOLS, "Transport coverage")
    return {"edition": edition, "calls": calls, "evidence": refs, "study": plan["study"]}


async def one(root, socket):
    prefix, material = prepare(root, socket)
    async with connect(prefix) as host:
        baseline = await host.start()
        servers = await host.inventory()
        verify(
            [s["name"] for s in servers] == (["funatlas"] if socket else []),
            "Unexpected MCP inventory",
        )
        available = servers[0]["tools"] if servers else {}
        verify(set(available) == (TOOLS if socket else set()), "Unexpected advertised tools")
        for item in available.values():
            hints = item["annotations"]
            verify(
                hints.get("readOnlyHint") is True and hints.get("openWorldHint") is False,
                "Open or writable tool",
            )
        smoke = await exercise(host) if socket else {}
        verify("turn/start" not in host.history, "Model probe prohibited")
    verify(manifest(root / "game") == material["files"], "Probe changed the starter")
    return {
        "common": material | {"host": baseline},
        "servers": [r["name"] for r in servers],
        "tools": sorted(available),
        "requests": host.history,
        **smoke,
    }


async def paired():
    order = ["control", "treatment"]
    secrets.SystemRandom().shuffle(order)
    data = {}
    with tempfile.TemporaryDirectory(dir="/tmp") as tmp:
        for arm in order:
            root = Path(tmp) / secrets.token_hex(12)
            root.mkdir(mode=0o700)
            async with bridge(Settings()) if arm == "treatment" else nullcontext() as socket:
                data[arm] = await one(root, socket)
    control = data["control"].pop("common")
    candidate = data["treatment"].pop("common")
    verify(candidate == control, "Inputs, environment or host settings diverged")
    return {
        "protocol": "codex-transport/1",
        "mode": "CLI transport and material check only",
        "order": order,
        "prepared_input_equal": True,
        "model_turns": 0,
        "game_patches": 0,
        "common": control,
        **data,
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    if args.out.exists():
        p.error("Choose a new receipt path")
    output = asyncio.run(paired())
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("x") as stream:
        stream.write(json.dumps(output, indent=2) + "\n")
    print(
        json.dumps(
            {
                "prepared_input_equal": True,
                "model_turns": 0,
                "order": output["order"],
                "control": output["control"]["tools"],
                "treatment": output["treatment"]["tools"],
            }
        )
    )
