"""Every database test uses a disposable, unique schema. No network source calls."""

from contextlib import contextmanager
from uuid import uuid4

import pytest
from psycopg import sql

from funatlas.config import Settings
from funatlas.db import database, migrate
from funatlas.embedding import Encoder
from funatlas.studio.indexing import publish
from funatlas.studio.pack import load
from funatlas.studio.service import open_library


@pytest.fixture(scope="session")
def pack():
    return load()


@contextmanager
def isolated_store(pack):
    settings = Settings(schema=f"fa_studio_test_{uuid4().hex}")
    with database(settings, max_size=3) as pool:
        try:
            with pool.connection() as conn:
                migrate(conn, settings.schema)
                publish(conn, pack, None)
            yield settings
        finally:
            with pool.connection() as conn:
                conn.execute(
                    sql.SQL("DROP SCHEMA IF EXISTS {} CASCADE").format(
                        sql.Identifier(settings.schema)
                    )
                )


@pytest.fixture(scope="session")
def store(pack):
    with isolated_store(pack) as settings:
        yield settings


@pytest.fixture(scope="session")
def library(store):
    with open_library(store, feedback=True) as lib:
        yield lib


@contextmanager
def indexed(store, pack):
    with database(store) as pool, pool.connection() as conn:
        report = publish(conn, pack, Encoder(store.cache))
        try:
            with open_library(store) as lib:
                yield lib, report
        finally:
            publish(conn, pack, None)


@pytest.fixture(scope="module")
def encoded(store, pack, library):
    with indexed(store, pack) as result:
        yield result


@pytest.fixture
def fresh_index(pack):
    # The first-install test must start with no stored vectors, in any module order.
    with (
        isolated_store(pack) as settings,
        open_library(settings, feedback=True) as text,
        indexed(settings, pack) as result,
    ):
        yield settings, text, result
