"""The key-free checkout launcher and historical Studio entry point are distinct."""

import asyncio
import json
import subprocess
from pathlib import Path

from mcp import Client, StdioServerParameters

ROOT = Path(__file__).resolve().parents[2]


def test_local_mcp_launcher_and_config_agree(monkeypatch):
    monkeypatch.setenv("MAKELEVEL", "1")
    servers = json.loads((ROOT / ".mcp.json").read_bytes())["mcpServers"]
    assert servers == {
        "funatlas": {
            "command": "uv",
            "args": ["run", "--offline", "--frozen", "python", "-m", "scripts.companion"],
        }
    }
    command = subprocess.check_output(["make", "-n", "mcp"], cwd=ROOT, text=True)
    assert command.split() == ["uv", *servers["funatlas"]["args"]]
    studio = json.loads((ROOT / ".mcp.studio.json").read_bytes())["mcpServers"]
    assert studio["funatlas"]["args"][-1] == "funatlas.studio.gateway"
    command = subprocess.check_output(["make", "-n", "studio-mcp"], cwd=ROOT, text=True)
    assert command.split() == ["uv", "run", "--frozen", "funatlas-mcp"]


def test_studio_archive_copies_only_the_explicit_historical_files(monkeypatch):
    from scripts.studio import package

    monkeypatch.setattr(
        package, "selected", lambda: [ROOT / ".mcp.studio.json", ROOT / "STUDIO.md"]
    )
    data = package.sources()
    assert set(data) == {".mcp.json", ".mcp.studio.json", "README.md", "STUDIO.md"}
    assert data[".mcp.json"] == data[".mcp.studio.json"] != (ROOT / ".mcp.json").read_bytes()
    assert data["README.md"] == data["STUDIO.md"]


def test_client_can_launch_make_from_a_nested_build(tmp_path):
    async def question():
        launch = StdioServerParameters(
            command="make",
            args=["mcp"],
            cwd=ROOT,
            env={"MAKELEVEL": "1", "HOME": str(tmp_path), "UV_OFFLINE": "1"},
        )
        async with Client(launch, read_timeout_seconds=90) as client:
            result = await client.call_tool(
                "consult_design",
                {
                    "question": "How costly is a wrong input without undo?",
                    "scope": {"app": 2052680},
                },
            )
            assert not result.is_error and isinstance(result.structured_content, dict)
            rows = result.structured_content["references"]
            assert any(r["key"] == "g2052680-r0c779edc08496d-58ff557d36" for r in rows)

    asyncio.run(question())
