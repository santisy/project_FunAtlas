"""A small pool and ordered, transactional migrations inside an isolated schema."""

import hashlib
import re
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from psycopg import Connection, sql
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from .config import PACKAGE, Settings

Conn = Connection[dict[str, Any]]


@contextmanager
def database(
    settings: Settings, max_size: int = 6, *, read_only: bool = False
) -> Iterator[ConnectionPool[Conn]]:
    if not re.fullmatch(r"[a-z][a-z0-9_]{0,62}", settings.schema):
        raise ValueError("Invalid FUNATLAS_SCHEMA")
    options = f"-c search_path={settings.schema},public -c timezone=UTC"
    if read_only:
        options += " -c default_transaction_read_only=on"
    with ConnectionPool[Conn](
        settings.dsn,
        min_size=1,
        max_size=max_size,
        timeout=5,
        kwargs={
            "autocommit": True,
            "row_factory": dict_row,
            "connect_timeout": 5,
            "options": options,
        },
        open=False,
    ) as pool:
        pool.wait(timeout=8)
        yield pool


def migrate(conn: Conn, schema: str) -> None:
    with conn.transaction():
        conn.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (f"funatlas:{schema}",))
        conn.execute(sql.SQL("CREATE SCHEMA IF NOT EXISTS {}").format(sql.Identifier(schema)))
        if not conn.execute("SELECT 1 FROM pg_extension WHERE extname = 'vector'").fetchone():
            conn.execute("CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA public")
        conn.execute("""
            CREATE TABLE IF NOT EXISTS migrations (
              name text PRIMARY KEY, digest text NOT NULL, applied_at timestamptz DEFAULT now()
            )
        """)
        for path in sorted((PACKAGE / "sql").glob("*.sql")):
            data = path.read_bytes()
            digest = hashlib.sha256(data).hexdigest()
            existing = conn.execute(
                "SELECT digest FROM migrations WHERE name = %s", (path.name,)
            ).fetchone()
            if existing:
                if existing["digest"] != digest:
                    raise ValueError(f"Applied migration changed: {path.name}")
                continue
            conn.execute(sql.SQL(data.decode()))
            conn.execute(
                "INSERT INTO migrations(name, digest) VALUES (%s, %s)", (path.name, digest)
            )
