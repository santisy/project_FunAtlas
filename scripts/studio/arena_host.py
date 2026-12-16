"""Disposable native Codex hosts for two independent game builds.

Only the trusted CLI process can use the existing read-only login. The development
profile grants access to the game, fixed system tools, and private scratch space.
The outside transport only relays encrypted traffic to the model provider.
"""

import asyncio
import os
import re
import tempfile
from contextlib import asynccontextmanager, nullcontext
from pathlib import Path

from funatlas.config import Settings

from .arms import SERVER_PROFILE, TREATMENT
from .bridge import bridge, close, copy
from .host import native_cli, verify
from .isolation import EPOCH, binary, isolate

MODEL = "gpt-6.3-astra"
EFFORT = "high"
HOME = "/home/runner"
LOGIN = Path.home() / ".codex/auth.json"
CHROMIUM = Path.home() / ".cache/ms-playwright"
PLAYWRIGHT = Path("eval/v02/node_modules").resolve()
CLI_CONFIG = f"""model = "{MODEL}"
model_reasoning_effort = "{EFFORT}"
default_permissions = "maker"
approval_policy = "never"
web_search = "disabled"
check_for_update_on_startup = false
cli_auth_credentials_store = "file"
[analytics]
enabled = false
[features]
apps = false
image_generation = false
shell_snapshot = false
[permissions.maker.filesystem]
":minimal" = "read"
"/usr" = "read"
"/opt/bin" = "read"
"/etc/fonts" = "read"
"/qa" = "read"
"/browsers" = "read"
"/tmp" = "write"
"/home/runner/.codex" = "deny"
"/bridge" = "deny"
"/gate" = "deny"
[permissions.maker.filesystem.":workspace_roots"]
"." = "write"
[permissions.maker.network]
enabled = false
"""
# The SDK uses the operating system certificate store to verify the TLS endpoint.
PROVIDER = frozenset({"chatgpt.com", "api.openai.com", "auth.openai.com"})
NETWORK = "http://127.0.0.1:3128"
ENV = {
    "CODEX_HOME": HOME + "/.codex",
    "HTTPS_PROXY": NETWORK,
    "HTTP_PROXY": NETWORK,
    "https_proxy": NETWORK,
    "http_proxy": NETWORK,
    "NO_PROXY": "localhost,127.0.0.1",
    "SSL_CERT_FILE": "/etc/ssl/certs/ca-certificates.crt",
    "PLAYWRIGHT_BROWSERS_PATH": "/browsers",
    "NODE_PATH": "/qa/node_modules",
}
LAUNCH = """
set -eu
socat TCP4-LISTEN:3128,bind=127.0.0.1,reuseaddr,fork UNIX-CONNECT:/gate/https.sock </dev/null >/dev/null 2>/dev/null &
exec codex app-server --stdio --strict-config
"""

# Only for the owner's expressly authorized two-pass experiment. The regular client
# keeps its native policy. Do not relabel a billed remote call as a local read.
CONSULTATION = """
[mcp_servers.funatlas.tools.consult_design]
approval_mode = "approve"
"""
# A consultation can include planning, writing and a schema retry. The maker's
# overall wall-clock and token limits stay the same in both conditions.
DESIGN_PROFILE = SERVER_PROFILE.format(timeout=180) + CONSULTATION


@asynccontextmanager
async def encrypted_route(folder):
    endpoints = {}
    active = set()

    async def relay(reader, writer):
        task = asyncio.current_task()
        active.add(task)
        remote = None
        transfers = []
        try:
            header = await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), timeout=10)
            match = re.fullmatch(
                rb"CONNECT ([a-z0-9.-]+):443 HTTP/1\.[01]", header.split(b"\r\n", 1)[0]
            )
            domain = match[1].decode() if match else ""
            if domain not in PROVIDER:
                writer.write(b"HTTP/1.1 403 Forbidden\r\nContent-Length: 0\r\n\r\n")
                await writer.drain()
                return
            incoming, remote = await asyncio.wait_for(
                asyncio.open_connection(domain, 443), timeout=12
            )
            endpoints[domain] = endpoints.get(domain, 0) + 1
            writer.write(b"HTTP/1.1 200 Connection established\r\n\r\n")
            await writer.drain()
            transfers = [
                asyncio.create_task(copy(reader, remote)),
                asyncio.create_task(copy(incoming, writer)),
            ]
            await asyncio.wait(transfers, return_when=asyncio.FIRST_COMPLETED)
        except (OSError, asyncio.IncompleteReadError, asyncio.LimitOverrunError):
            pass
        finally:
            for stream in transfers:
                stream.cancel()
            await asyncio.gather(*transfers, return_exceptions=True)
            for conn in (remote, writer):
                if conn:
                    conn.close()
            active.discard(task)

    sock = folder / "https.sock"
    async with await asyncio.start_unix_server(relay, path=sock) as server:
        sock.chmod(0o600)
        try:
            yield sock, endpoints
        finally:
            server.close()
            for t in active:
                t.cancel()
            await asyncio.gather(*active, return_exceptions=True)


def command(folder, game, transport, service_socket=None, *, authorize_consultation=False):
    temp = folder / "home"
    config = temp / ".codex/config.toml"
    config.parent.mkdir(mode=0o700, parents=True)
    profile = TREATMENT if service_socket else ""
    if authorize_consultation and service_socket:
        profile = DESIGN_PROFILE
    config.write_text(CLI_CONFIG + profile)
    config.chmod(0o600)
    os.utime(config, (EPOCH, EPOCH))
    verify(
        LOGIN.is_file() and not LOGIN.is_symlink(), "Use a logged-in local CLI with file storage"
    )
    cli = native_cli()
    mounts = [
        (cli, "/opt/bin/codex"),
        (cli.with_name("codex-code-mode-host"), "/opt/bin/codex-code-mode-host"),
        (cli.parents[1] / "codex-path/rg", "/opt/bin/rg"),
        (binary("node"), "/opt/bin/node"),
        (PLAYWRIGHT, "/qa/node_modules"),
        (CHROMIUM, "/browsers"),
        ("/etc/ssl/certs", "/etc/ssl/certs"),
        (transport, "/gate/https.sock"),
    ]
    if service_socket:
        mounts.append((service_socket, "/bridge/mcp.sock"))
    prefix = isolate(mounts, [(game, "/game"), (temp, HOME)], env=ENV)
    # Bind the standard CLI login directly, never copy or parse its bytes.
    return [*prefix[:-1], "--ro-bind", str(LOGIN), HOME + "/.codex/auth.json", "--"]


@asynccontextmanager
async def host(game, use_service, *, design=False, handoff=None):
    with tempfile.TemporaryDirectory(dir="/tmp") as tmp:
        folder = Path(tmp)
        async with (
            encrypted_route(folder) as (transport, requests),
            bridge(Settings(), design=design, handoff=handoff)
            if use_service
            else nullcontext() as sock,
        ):
            prefix = command(
                folder, game, transport, sock, authorize_consultation=design and handoff is not None
            )
            process = await asyncio.create_subprocess_exec(
                *prefix,
                "/bin/sh",
                "-c",
                LAUNCH,
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.DEVNULL,
                cwd="/",
                env={},
                limit=32 * 1024 * 1024,
            )
            try:
                yield process, requests
            finally:
                await close(process)
