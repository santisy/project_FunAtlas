"""Operator-approved, content-addressed Steam additions to a pinned expanded edition."""

import json
import os
import re
import secrets
import stat
from collections import defaultdict
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from itertools import pairwise
from pathlib import Path
from types import MappingProxyType
from typing import Literal, Self

from pydantic import Field, ValidationError, model_validator

from ..steam import AppId
from .fieldwork import EXPANDED, Observation
from .pack import Pack
from .records import Screening
from .sources import Digest, Game, Plan, Record, Span

Channel = Literal["review", "announcement"]
MAX_BYTES = 8 * 1024 * 1024
MAX_ROWS = 2_000
HISTORY_START = datetime(1970, 1, 1, tzinfo=UTC)


class Window(Record):
    """An inclusive upper bound for one AppID and one Steam channel."""

    app: AppId = Field(strict=True)
    channel: Channel
    after: datetime = Field(strict=True)
    through: datetime = Field(strict=True)

    @model_validator(mode="after")
    def ordered(self) -> Self:
        if any(t.utcoffset() != timedelta(0) or t.microsecond for t in [self.after, self.through]):
            raise ValueError("Use UTC cutoffs at whole-second precision")
        if self.through <= self.after:
            raise ValueError("A cutoff must advance")
        return self


class Delta(Record):
    format: Literal["funatlas-steam-update-1", "funatlas-review-backfill-1"] = (
        "funatlas-steam-update-1"
    )
    base: Digest
    parent: Digest
    windows: list[Window] = Field(min_length=1, max_length=MAX_ROWS)
    observations: list[Observation] = Field(min_length=1, max_length=MAX_ROWS)
    screening: dict[str, Screening] | None = Field(default=None, exclude_if=lambda v: v is None)

    @property
    def historical(self) -> bool:
        return self.format == "funatlas-review-backfill-1"

    @model_validator(mode="after")
    def covered(self) -> Self:
        streams = {(w.app, w.channel) for w in self.windows}
        if len(streams) != len(self.windows) or streams != {
            (row.app, row.source.channel) for row in self.observations
        }:
            raise ValueError("Declare exactly one window per observed Steam stream")
        if self.historical:
            self._check_backfill()
        elif self.screening is not None:
            raise ValueError("Unexpected historical checks on a new Steam window")
        return self

    def _check_backfill(self) -> None:
        if not self.screening or self.screening.keys() != {r.note.key for r in self.observations}:
            raise ValueError("A backfill requires screening for every observation")
        for row in self.observations:
            check = self.screening[row.note.key]
            experience = row.note.experience
            if (
                check.stage != "backfill"
                or check.sample != row.sample
                or check.assistant_checks != ("backfill-review",)
                or row.source.channel != "review"
                or not experience
                or experience.review != "model-checked"
                or (
                    (check.appraisal_disputed or check.appraisal_unsupported)
                    and experience.stance != "unassessed"
                )
            ):
                raise ValueError("Invalid historical review or screening")


@dataclass(frozen=True)
class State:
    pack: Pack
    base: str
    original_cutoff: datetime
    high_water: Mapping[tuple[int, str], datetime]

    def cutoff(self, app: int, channel: Channel) -> datetime:
        if app not in self.pack.catalog or channel not in {"review", "announcement"}:
            raise ValueError("Unknown AppID or Steam channel")
        return self.high_water.get((app, channel), self.original_cutoff)


def initial(base: Pack) -> State:
    """Start from the checked bundled pack. Never use a child as a new baseline."""
    if base.plan.pack != EXPANDED or not re.fullmatch("[a-f0-9]{64}", base.revision):
        raise ValueError("Updates require a pinned expanded edition")
    return State(base, base.revision, base.plan.cutoff, MappingProxyType({}))


def encode(delta: Delta) -> bytes:
    """Canonical UTF-8 with one final newline. The operator approves these exact bytes."""
    data = delta.model_dump(mode="json", warnings="error")
    raw = (
        json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n"
    ).encode()
    if len(raw) > MAX_BYTES:
        raise ValueError("Update exceeds the local file limit")
    return raw


def digest(delta: Delta) -> str:
    return sha256(encode(delta)).hexdigest()


def decode(data: bytes) -> Delta:
    if not 0 < len(data) <= MAX_BYTES:
        raise ValueError("Invalid update size")
    try:
        delta = Delta.model_validate_json(data, strict=True)
    except ValidationError:
        raise ValueError("Invalid update fields or evidence binding") from None
    # A duplicate JSON key, ignored whitespace or coerced field cannot round-trip.
    if encode(delta) != data:
        raise ValueError("Expected a canonical update")
    return delta


def _check_row(row: Observation, game: Game, window: Window, pack: Pack) -> None:
    note, source = row.note, row.source
    prefix = "r" if window.channel == "review" else "n"
    if source.game != game.key or source.key != f"{game.key}-{prefix}{source.sha256[:14]}":
        raise ValueError("Steam source does not match its game and digest")
    if (
        not source.created
        or not window.after.timestamp() < source.created <= window.through.timestamp()
        or source.fetched < window.through
        or (source.channel == "review" and source.updated != source.created)
    ):
        raise ValueError("Out-of-window, edited or prematurely fetched source")
    if source.channel == "review" and source.language not in pack.plan.languages:
        raise ValueError("Unsupported review language")
    if not set(note.topics) <= pack.topics.keys() or (
        note.experience and note.experience.review == "verified"
    ):
        raise ValueError("Unpublished topic or internal review state")
    entire = note.span.start == 0 and note.span.end == source.nbytes
    if entire != (note.span.sha256 == source.sha256):
        raise ValueError("Inconsistent full-body span digest")


def _extend(state: State, chain: Sequence[tuple[str, Delta]]) -> State:
    """Copy the existing projections once. A failed row cannot affect the parent."""
    pack = state.pack
    revision = pack.revision
    clocks = dict(state.high_water)
    games, sources = pack.games.copy(), pack.sources.copy()
    notes, changes, apps = pack.notes.copy(), pack.changes.copy(), pack.apps.copy()
    screening = pack.screening.copy()
    anchors = {app: list(keys) for app, keys in pack.anchors.items()}
    documents = {s.sha256 for s in sources.values()} | {g.sha256 for g in pack.catalog.values()}
    fragments = {n.span.sha256 for n in notes.values()} | {
        p.span.sha256 for p in pack.proposals.values()
    }
    gids = {int(s.gid) for s in sources.values() if s.gid}
    for child, delta in chain:
        if delta.base != state.base or delta.parent != revision:
            raise ValueError("Wrong base or parent revision")
        windows: dict[tuple[int, str], Window] = {(w.app, w.channel): w for w in delta.windows}
        for stream, window in windows.items():
            app = window.app
            if app not in pack.catalog or pack.catalog[app].status != "released":
                raise ValueError("Expected an existing released catalog game")
            if delta.historical:
                if window.after != HISTORY_START or window.through != state.original_cutoff:
                    raise ValueError("Historical reviews must use the original edition cutoff")
            else:
                if window.after != clocks.get(stream, state.original_cutoff):
                    raise ValueError("Update window must start at the previous stream cutoff")
                clocks[stream] = window.through
            if app not in games:
                title = pack.catalog[app].title
                games[app] = Game(
                    key=f"g{app}",
                    app_id=app,
                    name=title,
                    alias=title[:50],
                    news_before=state.original_cutoff.date(),
                )
            if window.channel == "announcement":
                games[app] = games[app].model_copy(update={"news_before": window.through.date()})

        patches: dict[str, list[Span]] = defaultdict(list)
        for row in delta.observations:
            n, s, app = row.note, row.source, row.app
            _check_row(row, games[app], windows[app, s.channel], pack)
            if n.key in apps or n.key in pack.studies or n.span.sha256 in fragments:
                raise ValueError("Duplicate observation key or fragment")
            if s.key in patches:
                if sources[s.key] != s:
                    raise ValueError("A patch changed within the update")
            else:
                if s.key in sources or s.sha256 in documents:
                    raise ValueError("Existing source key or document")
                if s.gid:
                    if int(s.gid) <= 0 or int(s.gid) in gids:
                        raise ValueError("Previously published or invalid announcement ID")
                    gids.add(int(s.gid))
                sources[s.key] = s
                documents.add(s.sha256)
            if row.transition:
                patches[s.key].append(n.span)
                changes[n.key] = row.transition
            notes[n.key] = n
            if delta.screening:
                screening[n.key] = delta.screening[n.key]
            apps[n.key] = app
            fragments.add(n.span.sha256)
            anchors.setdefault(app, []).append(n.key)
        for spans in patches.values():
            spans.sort(key=lambda x: x.start)
            if any(a.end > b.start for a, b in pairwise(spans)):
                raise ValueError("Overlapping announcement fragments")
        revision = child

    plan = Plan.model_validate(
        {
            **pack.plan.model_dump(),
            "cutoff": max(clocks.values(), default=state.original_cutoff),
            "games": list(games.values()),
        }
    )
    result = replace(
        pack,
        revision=revision,
        plan=plan,
        games=games,
        sources=sources,
        notes=notes,
        changes=changes,
        apps=apps,
        anchors=anchors,
        screening=screening,
    )
    return State(result, state.base, state.original_cutoff, MappingProxyType(clocks))


def apply(state: State, delta: Delta) -> State:
    """Pure preview. Revalidate nested rows and detach mutable input lists."""
    raw = encode(delta)
    return _extend(state, [(sha256(raw).hexdigest(), decode(raw))])


@contextmanager
def _archive(directory: Path, *, create: bool = False) -> Iterator[int]:
    try:
        if directory.absolute() != directory.resolve():
            raise ValueError("Use a local archive path without links or traversal")
        if create:
            directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    except (OSError, RuntimeError):
        raise ValueError("Missing or inaccessible update archive") from None
    try:
        info = os.fstat(fd)
        if info.st_uid != os.getuid() or info.st_mode & 0o077:
            raise ValueError("Expected a private operator-owned archive directory")
        yield fd
    finally:
        os.close(fd)


def _read(fd: int, expected: str) -> Delta:
    try:
        handle = os.open(expected + ".json", os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
        with os.fdopen(handle, "rb") as file:
            info = os.fstat(file.fileno())
            if (
                not stat.S_ISREG(info.st_mode)
                or info.st_uid != os.getuid()
                or info.st_mode & 0o077
                or info.st_nlink != 1
                or info.st_size > MAX_BYTES
            ):
                raise ValueError("Expected a private regular update file")
            raw = file.read(info.st_size + 1)
    except OSError:
        raise ValueError("Missing or unsafe update file") from None
    if sha256(raw).hexdigest() != expected:
        raise ValueError("Update checksum mismatch")
    return decode(raw)


def _history(fd: int, base: str, latest: str) -> list[tuple[str, Delta]]:
    rows = []
    seen: set[str] = set()
    while latest != base:
        if latest in seen or not re.fullmatch("[a-f0-9]{64}", latest):
            raise ValueError("Cyclic or invalid update revision")
        seen.add(latest)
        delta = _read(fd, latest)
        if delta.base != base:
            raise ValueError("Update belongs to another base edition")
        rows.append((latest, delta))
        latest = delta.parent
    rows.reverse()
    return rows


def load(base: Pack, path: Path | None = None) -> State:
    """Select exactly one operator-named revision. None selects the bundled edition."""
    state = initial(base)
    if path is None:
        return state
    if path.name != path.stem + ".json" or path.stem == state.base:
        raise ValueError("Specify the approved update digest with a .json extension")
    with _archive(path.parent) as fd:
        history = _history(fd, state.base, path.stem)
    return _extend(state, history)


def approve(state: State, delta: Delta, directory: Path, *, expected: str) -> Path:
    """Persist the inspected bytes under their digest. Never select an active revision."""
    raw = encode(delta)
    if sha256(raw).hexdigest() != expected:
        raise ValueError("Update differs from the operator-approved checksum")
    _extend(state, [(expected, decode(raw))])
    name = expected + ".json"
    with _archive(directory, create=True) as fd:
        _history(fd, state.base, state.pack.revision)
        temporary = ".stage-" + secrets.token_hex(16)
        handle = os.open(
            temporary, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600, dir_fd=fd
        )
        try:
            with os.fdopen(handle, "wb") as file:
                file.write(raw)
                file.flush()
                os.fsync(file.fileno())
            os.link(temporary, name, src_dir_fd=fd, dst_dir_fd=fd, follow_symlinks=False)
        finally:
            os.unlink(temporary, dir_fd=fd)
        os.fsync(fd)
    return directory / name
