"""Grant a bounded, static build to a browser without network or project access."""

from __future__ import annotations

import json
import os
import select
import subprocess
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from dataclasses import dataclass, field
from hashlib import sha256
from pathlib import Path
from time import monotonic
from typing import Any, Literal

from pydantic import Field, ValidationError

from funatlas.studio.revisions import code
from funatlas.studio.sources import Digest, Record
from scripts.studio.arena_preview import sandbox
from scripts.studio.game_player import grant

CHECK = Path(__file__).with_name("check.cjs")
FAULTS = frozenset(
    {
        "invalid_state",
        "terminal_actions",
        "state_too_large",
        "script_error",
        "missing_asset",
        "unexpected_window",
        "external_request",
        "missing_adapter",
        "unknown_action",
        "unstable_state",
        "missing_control",
        "blocked_click",
        "no_progress",
        "browser_failed",
    }
)


class Options(Record):
    seed: int = Field(default=733, ge=0, lt=2**32, strict=True)
    width: int = Field(default=1366, ge=300, le=1800, strict=True)
    height: int = Field(default=768, ge=300, le=1600, strict=True)
    starts: int = Field(default=6, ge=1, le=32, strict=True)
    depth: int = Field(default=8, ge=1, le=24, strict=True)


@dataclass(frozen=True)
class Grant:
    game: Path
    assets: Path | None = None
    settings: Options = field(default_factory=Options)

    def copy(self, target: Path) -> str:
        return code(grant(self.game, target, self.assets))

    @property
    def configuration(self) -> str:
        return code(protocol(self.settings, "pinned by runner"))

    def current(self) -> str | None:
        if not (self.game / "index.html").exists():
            return None
        return self.identity()

    def identity(self) -> str:
        with tempfile.TemporaryDirectory() as tmp:
            return self.copy(Path(tmp) / "game")


class Move(Record):
    id: str = Field(min_length=1, max_length=120)
    label: str = Field(max_length=160)
    predict: str = Field(max_length=16)


class Meter(Record):
    id: str = Field(max_length=60)
    expected: str | None = Field(max_length=160)
    observed: str = Field(max_length=160)


class Finding(Record):
    kind: str = Field(min_length=1, max_length=80)
    item: str = Field(default="", max_length=160)
    expected: str = Field(default="", max_length=160)
    observed: str = Field(default="", max_length=160)


class Frame(Record):
    phase: Literal["play", "reward", "won", "lost"]
    stage: int = Field(ge=0, strict=True)
    turn: int = Field(ge=0, strict=True)
    state: Digest
    view: Digest
    moves: tuple[Move, ...] = Field(max_length=35)
    meters: tuple[Meter, ...] = Field(default=(), max_length=24)
    issues: tuple[Finding, ...] = Field(default=(), max_length=12)
    summary: str = Field(default="", max_length=260)

    @property
    def ended(self) -> bool:
        return self.phase in {"won", "lost"}

    @property
    def ids(self) -> tuple[str, ...]:
        return tuple(m.id for m in self.moves)


class BrowserFault(RuntimeError):
    """Only an operator-defined code can cross the browser boundary."""

    attempted: tuple[str, ...] | None = None


class Browser:
    def __init__(self, proc: subprocess.Popen[bytes], deadline: float):
        self.proc = proc
        self.deadline = deadline
        self.pending = b""
        hello = self._read()
        version = hello.get("engine")
        if not isinstance(version, str) or len(version) > 80:
            raise BrowserFault("browser_failed")
        self.engine = version

    def _read(self) -> dict[str, Any]:
        assert self.proc.stdout
        end = min(self.deadline, monotonic() + 17)
        while b"\n" not in self.pending:
            remaining = end - monotonic()
            if remaining <= 0 or not select.select([self.proc.stdout], [], [], remaining)[0]:
                raise BrowserFault("timeout")
            chunk = os.read(self.proc.stdout.fileno(), 32768)
            if not chunk or len(chunk) + len(self.pending) > 131072:
                raise BrowserFault("browser_failed")
            self.pending += chunk
        raw, self.pending = self.pending.split(b"\n", 1)
        try:
            data = json.loads(raw)
        except (ValueError, RecursionError):
            raise BrowserFault("browser_failed") from None
        if not isinstance(data, dict):
            raise BrowserFault("browser_failed")
        if "fault" in data:
            kind = data["fault"]
            raise BrowserFault(
                kind if isinstance(kind, str) and kind in FAULTS else "browser_failed"
            )
        return data

    def move(self, action: str | None) -> Frame:
        assert self.proc.stdin
        try:
            self.proc.stdin.write((json.dumps({"action": action}) + "\n").encode())
            self.proc.stdin.flush()
            return Frame.model_validate(self._read())
        except (OSError, ValidationError):
            raise BrowserFault("invalid_state") from None


@contextmanager
def launch(game: Path, cfg: Options) -> Iterator[Browser]:
    with tempfile.TemporaryDirectory() as tmp:
        args = sandbox(game, CHECK, Path(tmp))
        with subprocess.Popen(
            [*args, "node", "/qa/check.cjs", cfg.model_dump_json()],
            env={},
            cwd="/",
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
        ) as proc:
            try:
                yield Browser(proc, monotonic() + 110)
            finally:
                if proc.stdin:
                    with suppress(BrokenPipeError):
                        proc.stdin.close()
                try:
                    proc.wait(3)
                except subprocess.TimeoutExpired:
                    proc.kill()


def protocol(settings: Options, engine: str) -> dict[str, Any]:
    return dict(
        settings=settings.model_dump(),
        chromium=engine,
        driver=sha256(CHECK.read_bytes()).hexdigest(),
        protocol="companion-clicks-1",
    )
