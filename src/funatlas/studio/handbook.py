"""Edition-bound navigation over player statements. Only original notes can be cited."""

from __future__ import annotations

import json
from collections.abc import Iterable
from hashlib import sha256
from pathlib import Path
from typing import Annotated, Literal, Self

import numpy as np
from pydantic import Field, StringConstraints, model_validator

from ..embedding import Encoder
from ..encoder_assets import MODEL_REV
from .genres import Genre
from .names import normalize
from .pack import Pack
from .reader import no_duplicates
from .sources import Digest, Key, Record
from .statement_index import WIDTH, Matrix, documents

Aspect = Literal["+", "-", "=", "~", "?"]
Line = Annotated[
    str, StringConstraints(min_length=3, max_length=260, pattern=r"^[^\x00-\x1F\x7F]+$")
]
MAX_SIZE = 48 * 1024 * 1024
MAGIC = b"FunAtlasHandbook/1\n"


class Heading(Record):
    """An editor's description is only a search cue, even when correctly linked."""

    key: Key
    summary: Line


class Entry(Record):
    key: Key
    attitude: Aspect


class Page(Record):
    title: Line
    genre: Genre
    entries: tuple[Entry, ...] = Field(min_length=1, max_length=20)
    headings: tuple[Heading, ...] = Field(min_length=1, max_length=2)

    @model_validator(mode="after")
    def local(self) -> Self:
        ids = [e.key for e in self.entries]
        heads = {h.key for h in self.headings}
        if (
            not normalize(self.title)
            or len(set(ids)) != len(ids)
            or len(self.headings) != len(heads)
            or not heads <= set(ids)
            or len(heads) != min(2, len(ids))
        ):
            raise ValueError("Expected distinct headings bound to members of this page")
        return self

    @property
    def text(self) -> str:
        return " ".join([self.title, *(s.summary for s in self.headings)])

    @property
    def identity(self) -> str:
        return sha256(self.model_dump_json().encode()).hexdigest()


class Book(Record):
    format: Literal["FunAtlasHandbook/1"] = "FunAtlasHandbook/1"
    dataset: Digest
    pages: tuple[Page, ...] = Field(min_length=1, max_length=50000)

    @property
    def revision(self) -> str:
        return sha256(self.model_dump_json().encode()).hexdigest()

    def validate_pack(self, p: Pack, *, exhaustive: bool = True) -> None:
        if p.revision != self.dataset:
            raise ValueError("The handbook belongs to a different player edition")
        expected = {key for key, _ in documents(p)}
        seen: set[str] = set()
        for page in self.pages:
            for entry in page.entries:
                k = entry.key
                if k not in expected or k in seen or p.genres[p.apps[k]] != page.genre:
                    raise ValueError("Mismatched handbook member or repeated document key")
                seen.add(k)
        if exhaustive and expected != seen:
            raise ValueError("The handbook omits released player records")

    @classmethod
    def load(cls, path: Path, pack: Pack, expected: str) -> Self:
        if path.is_symlink() or not path.is_file() or path.stat().st_size > MAX_SIZE:
            raise ValueError("Expected a local handbook")
        book = cls.model_validate(json.loads(path.read_bytes(), object_pairs_hook=no_duplicates))
        if book.revision != expected:
            raise ValueError("Unexpected handbook signature")
        book.validate_pack(pack)
        return book


def _header(book: Book) -> bytes:
    return MAGIC + sha256(f"{book.revision}/{MODEL_REV}/{WIDTH}".encode()).digest()


def vectors(book: Book, encoder: Encoder) -> bytes:
    header = _header(book)
    pieces = [header]
    for page in book.pages:
        row = np.asarray(encoder.passages([page.text])[0], dtype="<f4")
        if row.shape != (WIDTH,) or not np.isclose(np.linalg.norm(row), 1, atol=1e-4):
            raise ValueError("Invalid handbook vector")
        pieces.append(row.tobytes())
    data = b"".join(pieces)
    return data + sha256(data).digest()


def load_vectors(book: Book, path: Path) -> Matrix:
    h = _header(book)
    n = len(book.pages)
    expected = len(h) + n * WIDTH * 4 + 32
    if path.is_symlink() or not path.is_file() or path.stat().st_size != expected:
        raise ValueError("Unexpected handbook matrix")
    data = path.read_bytes()
    if not data.startswith(h) or sha256(memoryview(data)[:-32]).digest() != data[-32:]:
        raise ValueError("The handbook matrix changed")
    rows = np.frombuffer(data, dtype="<f4", count=n * WIDTH, offset=len(h)).reshape(n, WIDTH)
    if not np.allclose(np.linalg.norm(rows, axis=1), 1, atol=1e-4):
        raise ValueError("Corrupt handbook vectors")
    return rows


def admissible(pages: tuple[Page, ...], allowed: Iterable[str]) -> list[int]:
    """A whole page is hidden if its title or summaries could reveal an excluded source."""
    permitted = set(allowed)
    return [i for i, page in enumerate(pages) if all(e.key in permitted for e in page.entries)]
