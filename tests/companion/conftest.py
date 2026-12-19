"""Use the shipped data and the same validation path as a new checkout."""

from contextlib import closing

import pytest

from research.decision_evidence.lab.library import Released
from scripts.companion.knowledge import assemble


@pytest.fixture(scope="session")
def book():
    with closing(Released()) as source:
        yield source


@pytest.fixture(scope="session")
def knowledge(book):
    return assemble(book)


@pytest.fixture(scope="session")
def search(knowledge):
    from scripts.companion.search import Search

    with closing(Search(knowledge)) as instance:
        yield instance
