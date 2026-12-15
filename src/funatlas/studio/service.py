"""A process pins one checked edition. The read profile never opens a write transaction."""

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass

from psycopg_pool import ConnectionPool

from ..config import Settings
from ..db import Conn, database
from ..embedding import Encoder
from ..encoder_assets import MODEL_REV
from .indexing import edition_id, verify_index
from .pack import Pack, load


@dataclass(frozen=True)
class Library:
    pack: Pack
    edition: str
    encoder: Encoder | None
    pool: ConnectionPool[Conn]

    @contextmanager
    def read(self) -> Iterator[Conn]:
        with self.pool.connection() as conn, conn.transaction():
            conn.execute("SET TRANSACTION READ ONLY")
            conn.execute("SET LOCAL statement_timeout='5s'")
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


@contextmanager
def open_library(
    settings: Settings, *, feedback: bool = False, current: bool = False
) -> Iterator[Library]:
    from .depth import current_pack

    pack = current_pack() if current else load()
    with database(settings, max_size=3, read_only=not feedback) as pool:
        with pool.connection() as conn:
            edition, version = pin(conn, pack)
        encoder = Encoder(settings.cache) if version == MODEL_REV else None
        yield Library(pack, edition, encoder, pool)
