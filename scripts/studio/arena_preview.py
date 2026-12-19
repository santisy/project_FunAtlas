"""One identical, isolated screenshot tool per author. No personal profile or network."""

import json
import subprocess
import tempfile
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

from .arena_host import CHROMIUM, PLAYWRIGHT
from .isolation import binary, inside, isolate, manifest
from .portable import b64

RUNNER = Path(__file__).with_suffix(".cjs")


class Request(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    width: int = Field(ge=300, le=1800)
    height: int = Field(ge=300, le=1600)
    seed: int = Field(ge=0, le=4294967295, default=733)
    actions: list[str] = Field(default_factory=list, max_length=160)


TOOL = {
    "type": "function",
    "name": "preview_game",
    "description": "Open index.html in a new offline Chromium context. Supply viewport width and height. Optionally apply a sequence of gameQA action IDs before the screenshot. Returns viewport, errors and visible state.",
    "inputSchema": Request.model_json_schema(),
    "deferLoading": False,
}


def sandbox(game: Path, script: Path, out: Path) -> list[str]:
    mounts = [
        (game, "/game"),
        (binary("node"), "/opt/bin/node"),
        (script, "/qa/check.cjs"),
        (PLAYWRIGHT, "/qa/node_modules"),
        (CHROMIUM, "/browsers"),
    ]
    return isolate(
        mounts,
        [(out, "/output")],
        {"PLAYWRIGHT_BROWSERS_PATH": "/browsers", "NODE_PATH": "/qa/node_modules"},
    )


def preview(game, args):
    try:
        req = Request.model_validate(args)
        if len(req.model_dump_json()) > 12500:
            raise ValueError("Long action list")
        manifest(game, max_bytes=36 * 1024 * 1024)
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            inside(
                sandbox(game, RUNNER, out),
                "node",
                "/qa/check.cjs",
                req.model_dump_json(),
                timeout=30,
            )
            manifest(out, max_files=2)
            return {
                "success": True,
                "contentItems": [
                    {"type": "inputText", "text": (out / "summary.json").read_text()},
                    {
                        "type": "inputImage",
                        "imageUrl": "data:image/jpeg;base64,"
                        + b64((out / "view.jpg").read_bytes()),
                    },
                ],
            }
    except (OSError, ValueError, subprocess.SubprocessError):
        return {
            "success": False,
            "errorMessage": "Preview failed. Check index.html, the requested actions and file sizes.",
        }


def receipt(result):
    return json.dumps(result, sort_keys=True).encode()
