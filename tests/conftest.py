"""Use --full for a disposable schema and the cached retrieval encoder."""

import pytest


def pytest_addoption(parser):
    parser.addoption("--full", action="store_true", help="Include local database and encoder tests")


def pytest_collection_modifyitems(config, items):
    if not config.getoption("--full"):
        for item in items:
            if "db" in item.keywords or "model" in item.keywords:
                item.add_marker(pytest.mark.skip(reason="Use --full with PostgreSQL and E5 ready"))
