"""Read verified, source-local highlights from an offline review edition."""

import os
import re
import stat
from hashlib import sha256
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, StringConstraints, ValidationError

from ..config import PACKAGE
from .fieldwork import Observation
from .pack import Pack
from .records import Description
from .snapshot import encode
from .sources import Digest, Key, Record
from .updates import HISTORY_START, Window, _check_row

BUNDLE = PACKAGE / "data/v05_links"
FILENAME = "links.json"
# Set only after reviewing a complete projection in a separate staging folder.
BUNDLE_SHA256: str | None = "d99b72214de5d216277c8ee24ca635c570cc61b34a6eac1f0227f25727682f0a"
MAX_BYTES = 24 << 20
Kind = Literal["system", "behavior", "feeling"]
Bounds = tuple[int, int]
Stage = Annotated[
    str,
    StringConstraints(
        pattern=r"^(?:(?:census-)?(?:remainder|depth|tail|earlier)|personal-(?:coverage|depth|tail|earlier))$"
    ),
]


class Hint(Record):
    """Two phrases in one player's account. The original note remains the evidence."""

    key: Key
    cue: Description
    result: Description
    type: Kind
    statement: Description
    limit: Description


class Link(Record):
    cue: Bounds
    result: Bounds
    type: Kind


class Entry(Record):
    key: Key
    link: Link
    binding: Digest


class Bundle(Record):
    format: Literal["funatlas-interactions-1"]
    revision: Digest
    audits: dict[Stage, Digest] = Field(min_length=1, max_length=12)
    entries: tuple[Entry, ...] = Field(max_length=100_000)


def _phrase(statement: str, bounds: Bounds) -> str:
    """Replay the frozen extraction rules using half-open Unicode character offsets."""
    start, end = bounds
    if not 0 <= start < end <= len(statement):
        raise ValueError("Interaction outside its statement")
    text = statement[start:end]
    if (
        len(text) < 3
        or text != text.strip()
        or "one player" in text.casefold()
        or not re.search("[a-zA-Z]", text)
        or statement.find(text) != statement.rfind(text)
        or (start and statement[start - 1].isalnum() and text[0].isalnum())
        or (end < len(statement) and statement[end].isalnum() and text[-1].isalnum())
    ):
        raise ValueError("Ambiguous interaction highlight")
    return text


def bind(pack: Pack, key: str, link: Link) -> Entry:
    """Commit to the entire public observation, including source byte bounds and limits."""
    try:
        note = pack.notes[key]
        source = pack.sources[note.source]
        app = pack.apps[key]
        game = pack.games[app]
        screen = pack.screening[key]
    except KeyError:
        raise ValueError("Missing interaction source") from None
    if (
        key != note.key
        or game.app_id != app
        or source.channel != "review"
        or screen.stage != "backfill"
        or screen.assistant_checks != ("backfill-review",)
        or not note.experience
        or note.experience.review != "model-checked"
        or not 0 <= note.span.start < note.span.end <= source.nbytes
    ):
        raise ValueError("Expected a screened historical review")
    exp = note.experience
    if (exp.condition or exp.response) and (
        note.kind != "report"
        or link.type != "behavior"
        or exp.stance != "unassessed"
        or exp.condition != _phrase(note.statement, link.cue)
        or exp.response != _phrase(note.statement, link.result)
    ):
        raise ValueError("Existing personal action and highlight disagree")
    try:
        row = Observation(app=app, source=source, note=note, sample=screen.sample)
        window = Window(app=app, channel="review", after=HISTORY_START, through=pack.plan.cutoff)
        _check_row(row, game, window, pack)
    except ValueError:
        raise ValueError("Invalid interaction source binding") from None
    binding = sha256(encode(row) + encode(screen) + encode(link)).hexdigest()
    return Entry(key=key, link=link, binding=binding)


def _expand(pack: Pack, bundle: Bundle) -> dict[str, Hint]:
    if bundle.revision != pack.revision:
        raise ValueError("Interactions require the original edition")
    hints: dict[str, Hint] = {}
    documents: set[str] = set()
    passages: set[str] = set()
    previous = ""
    for entry in bundle.entries:
        key, link = entry.key, entry.link
        if entry != bind(pack, key, link):
            raise ValueError("Interaction binding changed")
        note = pack.notes[key]
        if key <= previous or note.digest in documents or note.span.sha256 in passages:
            raise ValueError("Repeated or unordered interaction source")
        previous = key
        documents.add(note.digest)
        passages.add(note.span.sha256)
        if min(link.cue[1], link.result[1]) > max(link.cue[0], link.result[0]):
            raise ValueError("Overlapping interaction highlights")
        hints[key] = Hint(
            key=key,
            cue=_phrase(note.statement, link.cue),
            result=_phrase(note.statement, link.result),
            type=link.type,
            statement=note.statement,
            limit=note.limit,
        )
    return hints


def _payload(folder: Path, *, packaged: bool) -> bytes:
    """Open only the regular file in the checked directory, without following links."""
    directory = os.open(folder, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        with os.scandir(directory) as files:
            first = next(files, None)
            if first is None or first.name != FILENAME or next(files, None) is not None:
                raise ValueError("Expected exactly one file in the interaction directory")
            if not first.is_file(follow_symlinks=False):
                raise ValueError("Invalid interaction file")
        fd = os.open(FILENAME, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
        with os.fdopen(fd, "rb") as stream:
            info = os.fstat(fd)
            # Installers may hard-link wheel files to a package cache. For that
            # read-only path we require the compiled digest before decoding.
            # Operator staging files must still have a single directory entry.
            if (
                not stat.S_ISREG(info.st_mode)
                or info.st_nlink < 1
                or (not packaged and info.st_nlink != 1)
            ):
                raise ValueError("Invalid interaction file")
            if info.st_size > MAX_BYTES:
                raise ValueError("Oversized interactions")
            raw = stream.read(info.st_size + 1)
            if len(raw) != info.st_size:
                raise ValueError("Interaction file changed during load")
            return raw
    finally:
        os.close(directory)


def load(pack: Pack, folder: Path | None = None, *, pin: str | None = None) -> dict[str, Hint]:
    """Require an independent SHA-256 for staging. The package pin cannot be overridden."""
    folder = BUNDLE if folder is None else folder
    try:
        resolved = folder.resolve()
        packaged = resolved == BUNDLE.resolve()
        if packaged:
            if BUNDLE_SHA256 is None or (pin is not None and pin != BUNDLE_SHA256):
                raise ValueError("Interactions are not pinned for this release")
            pin = BUNDLE_SHA256
        if not pin or folder.absolute() != resolved:
            raise ValueError("Expected a pinned interaction directory without links or traversal")
        raw = _payload(folder, packaged=packaged)
    except (OSError, RuntimeError):
        raise ValueError("Cannot read interaction bundle") from None
    if sha256(raw).hexdigest() != pin:
        raise ValueError("Interaction digest mismatch")
    try:
        bundle = Bundle.model_validate_json(raw, strict=True)
        if encode(bundle) != raw:
            raise ValueError("Noncanonical interaction bundle")
        return _expand(pack, bundle)
    except ValidationError:
        raise ValueError("Invalid interaction fields") from None
