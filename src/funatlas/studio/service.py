"""A process pins one checked edition. The read profile never opens a write transaction."""

import os
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from psycopg_pool import ConnectionPool

from ..config import Settings
from ..db import Conn, database
from ..embedding import Encoder
from ..encoder_assets import MODEL_REV
from .indexing import edition_id, verify_index
from .pack import Pack, load
from .revision_types import ReviewState


def configured_version() -> str:
    """The CLI and design MCP server use the same default, even on a fresh installation."""
    version = os.getenv("FUNATLAS_EDITION", "v04")
    if version not in {"v03", "v04"}:
        raise ValueError("FUNATLAS_EDITION must be v03 or v04")
    return version


@dataclass(frozen=True)
class Library:
    pack: Pack
    edition: str
    encoder: Encoder | None
    pool: ConnectionPool[Conn]
    reviews: Callable[[], ReviewState] | None = None
    # Reproduction of pre-release studies is selected by their own process, never by a maker.
    registered_dialogue: bool = False
    evidence_preview: bool = False

    @contextmanager
    def read(self) -> Iterator[Conn]:
        with self.pool.connection() as conn, conn.transaction():
            conn.execute("SET TRANSACTION READ ONLY")
            conn.execute("SET LOCAL statement_timeout='5s'")
            # A prepared search can range from one game to thousands of IDs. A generic
            # plan severely underestimates the latter and may time out on common terms.
            if self.pack.genres:
                conn.execute("SET LOCAL plan_cache_mode='force_custom_plan'")
            yield conn


def pin(conn: Conn, pack: Pack) -> tuple[str, str]:
    row = conn.execute(
        """SELECT edition,encoder FROM atlas_head JOIN atlas_edition USING(pack,edition)
        WHERE pack=%s""",
        (pack.plan.pack,),
    ).fetchone()
    if (
        not row
        or row["encoder"] not in {MODEL_REV, "lexical"}
        or edition_id(pack, row["encoder"]) != row["edition"]
    ):
        raise RuntimeError("No matching active edition. Run the studio install command.")
    verify_index(conn, pack, row["edition"], row["encoder"])
    return row["edition"], row["encoder"]


def select_pack(*, current: bool = False, expanded: bool = False) -> Pack:
    from .depth import current_pack
    from .fieldwork import expanded_pack

    if current and expanded:
        raise ValueError("Select a single evidence edition")
    if expanded:
        base = expanded_pack()
        selected = os.environ.get("FUNATLAS_UPDATE")
        if selected:
            from .updates import load as apply_updates

            return apply_updates(base, Path(selected)).pack
        return base
    return current_pack() if current else load()


@contextmanager
def open_library(
    settings: Settings, *, feedback: bool = False, current: bool = False, expanded: bool = False
) -> Iterator[Library]:
    pack = select_pack(current=current, expanded=expanded)
    with database(settings, max_size=3, read_only=not feedback) as pool:
        with pool.connection() as conn:
            edition, version = pin(conn, pack)
        encoder = Encoder(settings.cache) if version == MODEL_REV else None
        yield Library(pack, edition, encoder, pool)
