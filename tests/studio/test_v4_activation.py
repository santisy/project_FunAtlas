"""Public refresh receipts and the separation between installation and previews."""

from dataclasses import replace

import pytest

from funatlas.db import database
from funatlas.flash import MODEL
from funatlas.studio import cli
from funatlas.studio.billing import FINGERPRINT
from scripts.studio.v4_activation import receipt, totals


def test_refresh_receipts_are_minimal_and_repriced_for_each_time():
    first = receipt(
        dict(
            input_sha256="a" * 64,
            requested_at="2026-12-15T15:45:00Z",
            model=MODEL,
            fingerprint=FINGERPRINT,
            ms=5,
            finish="stop",
            usage=dict(
                prompt_tokens=1000,
                completion_tokens=100,
                prompt_cache_hit_tokens=500,
                unrelated="private",
            ),
            content="private",
            judgments=["private"],
        )
    )
    assert "private" not in str(first) and "content" not in first
    second = dict(first, requested_at="2026-12-15T01:45:00Z", input_sha256="b" * 64)
    result = totals([first, second])
    assert result["calls"] == 2 and result["estimated_cny"] == 0.00273
    for changed in [
        first,
        dict(second, content="x"),
        dict(second, finish="length"),
        dict(second, model="other"),
    ]:
        with pytest.raises(ValueError):
            totals([first, changed])


@pytest.mark.db
def test_install_refreshes_statistics_for_a_new_edition(store, pack, monkeypatch):
    # Install a separate pack in the disposable schema so that existing readers stay pinned.
    variant = replace(
        pack, plan=pack.plan.model_copy(update={"pack": "catalog-statistics"}), revision="a" * 64
    )
    monkeypatch.setattr(cli, "select_pack", lambda **_: variant)
    result = cli.install(store, lexical=True)
    assert not result["existing"]
    with database(store) as pool, pool.connection() as conn:
        tables = conn.execute("""
            SELECT c.relname FROM pg_class c
            WHERE c.relnamespace=current_schema::regnamespace
              AND c.relname IN ('atlas_game', 'atlas_unit', 'atlas_source', 'atlas_edge')
              AND c.reltuples > 0
        """).fetchall()
        assert len(tables) == 4
    assert cli.install(store, lexical=True)["existing"]
