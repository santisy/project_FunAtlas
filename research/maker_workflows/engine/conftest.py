"""Provide missing archive paths only for an otherwise empty checkout."""

import pytest

from . import agent_cases, confirm_hosted, fixtures, free_orders, orders
from .bench import ROOT


@pytest.fixture(scope="module", autouse=True)
def verification_inputs(request, tmp_path_factory):
    # Always test the actual archive when present, even if damaged or incomplete.
    if request.module.__name__ != __package__ + ".test_verification" or ROOT.exists():
        yield
        return

    archive = tmp_path_factory.mktemp("engine-study")
    fixtures.unpack(archive)
    # Keep all original assertions, code fingerprints, rankings and ballots.
    with pytest.MonkeyPatch.context() as paths:
        for module in (request.module, agent_cases, confirm_hosted, free_orders):
            paths.setattr(module, "ROOT", archive)
        paths.setattr(orders, "ORDERS", archive / "orders.json")
        paths.setattr(free_orders, "PATH", archive / "free-orders.json")
        yield
