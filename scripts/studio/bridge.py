"""Private, short-lived byte transport from Codex stdio to the fixed read-only service.

The client has no database mount. Only the broker's child sees the database socket and the
read-only edition. The broker neither interprets nor fabricates MCP messages.
"""

import asyncio
import os
import pwd
import sys
import sysconfig
import tempfile
from contextlib import asynccontextmanager
from pathlib import Path

from psycopg.conninfo import conninfo_to_dict, make_conninfo

from funatlas.config import PACKAGE

from .isolation import isolate

BASE_MODULES = ("__init__", "encoder_assets", "db", "config", "embedding", "steam", "flash")


def service_command(settings):
    config = conninfo_to_dict(settings.dsn)
    if config.get("password") or config.get("service") or config.get("hostaddr"):
        raise ValueError("The isolated probe requires PostgreSQL Unix peer authentication.")
    host = config.get("host") or "/var/run/postgresql"
    port = config.get("port", "5432")
    if not Path(host).is_absolute() or not port.isdecimal():
        raise ValueError("A local PostgreSQL socket is required.")
    user = config.get("user") or pwd.getpwuid(os.getuid()).pw_name
    dsn = make_conninfo(user=user, dbname=config.get("dbname", user), host="/db", port=port)
    socket = Path(host) / f".s.PGSQL.{port}"
    if not socket.is_socket():
        raise ValueError("PostgreSQL socket absent")
    major, minor = sys.version_info[:2]
    python = Path(f"/usr/bin/python{major}.{minor}")
    if not python.is_file():
        raise ValueError("The probe needs the same system Python minor version as the venv")
    mounts = [
        (socket, f"/db/{socket.name}"),
        (Path(sysconfig.get_path("purelib")), "/pkgs"),
        (PACKAGE / "studio", "/app/funatlas/studio"),
        (PACKAGE / "data" / "studio", "/app/funatlas/data/studio"),
        *((PACKAGE / (name + ".py"), f"/app/funatlas/{name}.py") for name in BASE_MODULES),
    ]
    if (settings.cache / "models").is_dir():
        mounts.append((settings.cache / "models", "/cache/models"))
    env = {
        "FUNATLAS_DB": dsn,
        "FUNATLAS_SCHEMA": settings.schema,
        "FUNATLAS_CACHE": "/cache",
        "PYTHONPATH": "/app:/pkgs",
        "PYTHONNOUSERSITE": "1",
    }
    return [*isolate(mounts, env=env, cwd="/app"), str(python), "-PBS", "-m", "funatlas.studio.mcp"]


async def copy(reader, writer):
    while data := await reader.read(65536):
        writer.write(data)
        await writer.drain()


async def close(child):
    if child.stdin:
        child.stdin.close()
    try:
        await asyncio.wait_for(child.wait(), 4)
    except TimeoutError:
        if child.returncode is None:
            child.terminate()
        try:
            await asyncio.wait_for(child.wait(), 3)
        except TimeoutError:
            child.kill()
            await child.wait()


@asynccontextmanager
async def bridge(settings, *, design=False, handoff=None):
    environment = {}
    if design:
        # This trusted sibling is outside the maker's mount and network namespaces.
        # The only shared object is its private stdio socket.
        command = [sys.executable, "-I", "-B", "-m", "funatlas.studio.design_mcp"]
        environment = {
            "HOME": str(Path.home()),
            "PATH": "/usr/bin:/bin",
            "LANG": "C.UTF-8",
            "DEEPSEEK_API_KEY": os.environ["DEEPSEEK_API_KEY"],
            "FUNATLAS_CACHE": str(settings.cache),
            "FUNATLAS_DB": settings.dsn,
            "FUNATLAS_SCHEMA": settings.schema,
            "FUNATLAS_EDITION": os.environ.get("FUNATLAS_EDITION", "v03"),
        }
        if "FUNATLAS_DAILY_CNY" in os.environ:
            environment["FUNATLAS_DAILY_CNY"] = os.environ["FUNATLAS_DAILY_CNY"]
    else:
        command = service_command(settings)
    if design and handoff is not None:
        environment["FUNATLAS_AUTHORIZED_REPORT"] = str(handoff.resolve())
    jobs = set()
    failures = []

    async def serve(reader, writer):
        job = asyncio.current_task()
        if len(jobs) >= 3:
            writer.close()
            failures.append("Connection limit exceeded")
            return
        jobs.add(job)
        child = None
        transfers = []
        try:
            child = await asyncio.create_subprocess_exec(
                *command,
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.DEVNULL,
                env=environment,
                cwd="/",
            )
            transfers = [
                asyncio.create_task(copy(reader, child.stdin)),
                asyncio.create_task(copy(child.stdout, writer)),
            ]
            await asyncio.wait(transfers, return_when=asyncio.FIRST_COMPLETED)
        except OSError as err:
            failures.append(type(err).__name__)
        finally:
            for task in transfers:
                task.cancel()
            await asyncio.gather(*transfers, return_exceptions=True)
            writer.close()
            if child is not None:
                await close(child)
                if child.returncode:
                    failures.append(f"Read service exited with status {child.returncode}")
            jobs.discard(job)

    with tempfile.TemporaryDirectory(dir="/tmp") as tmp:
        path = Path(tmp) / "mcp.sock"
        async with await asyncio.start_unix_server(serve, path=path) as listener:
            path.chmod(0o600)
            try:
                yield path
            finally:
                listener.close()
                await listener.wait_closed()
                if jobs:
                    _, open_jobs = await asyncio.wait(list(jobs), timeout=6)
                    for job in open_jobs:
                        job.cancel()
                    await asyncio.gather(*open_jobs, return_exceptions=True)
        if failures:
            raise RuntimeError(", ".join(failures))
