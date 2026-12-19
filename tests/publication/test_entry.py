"""The key-free checkout launcher and historical Studio entry point are distinct."""

import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_local_mcp_launcher_and_config_agree():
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
