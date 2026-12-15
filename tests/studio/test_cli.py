"""Exercise the public entry points. No external requests, user config or persistent data."""

import json
import sys
from pathlib import Path

import pytest

from funatlas.config import Settings
from funatlas.studio import cli
from funatlas.studio.catalog import BUNDLE
from funatlas.studio.review import Objection, Scope, file


@pytest.fixture
def invoke(monkeypatch, capsys):
    def run(*args, error=None):
        monkeypatch.setattr(sys, "argv", ["funatlas-studio", *map(str, args)])
        if error:
            with pytest.raises(SystemExit) as status:
                cli.main()
            capture = capsys.readouterr()
            assert status.value.code == 2 and error in capture.err and not capture.out
            return
        cli.main()
        capture = capsys.readouterr()
        assert not capture.err
        return json.loads(capture.out)

    return run


def test_local_validation_and_revision_require_no_db(invoke, pack, monkeypatch, tmp_path):
    monkeypatch.setenv("FUNATLAS_CACHE", str(tmp_path))
    monkeypatch.setenv("FUNATLAS_DB", "intentionally unavailable")
    assert invoke("stats") == {"dataset": pack.revision, **pack.stats()}
    result = invoke("diff", BUNDLE, BUNDLE)
    assert result["previous"] == result["candidate"] == pack.revision
    assert not result["review_plans"] and result["passages_requiring_encoding"] == 0
    invoke("install", error="Missing or invalid encoder files")
    with pytest.raises(ValueError, match="no downloads"):
        cli.install(Settings(), lexical=True, fetch=True)
    assert not list(tmp_path.iterdir())


@pytest.mark.db
def test_local_cli_round_trip(invoke, library, store, monkeypatch):
    monkeypatch.setenv("FUNATLAS_SCHEMA", store.schema)
    monkeypatch.setenv("FUNATLAS_DB", store.dsn)
    assert invoke("install", "--lexical")["existing"]
    results = invoke("browse", "--phase", "play", "--limit", 1)
    assert results["total"] > 0 and len(results["games"]) == 1
    assert results["edition"] == library.edition
    answer = invoke("ask", "Does drawing more help a dead hand or do we need energy?")
    assert answer["plan"]["study"] == "opening"
    note = answer["plan"]["counter"][0]
    records = invoke("inspect", library.edition, note["key"])["records"]
    assert records[0]["key"] == note["key"] and records[0]["limit"] == note["limit"]
    other = invoke(
        "ask",
        "Check again",
        "--edition",
        library.edition,
        "--study",
        "opening",
        "--view",
        "outcome",
        "--objection",
        "version",
    )
    assert other["plan"]["concern"] == "version"
    invoke("inspect", "1" * 64, note["key"], error="current edition")
    invoke("ask", "Check again", "--public-flash", error="--ledger")
    invoke(
        "ask",
        "Check again",
        "--public-flash",
        "--app",
        "646570",
        "--ledger",
        Path("unused"),
        error="unscoped",
    )


@pytest.mark.db
def test_operator_can_review_only_current_ticket_steps(invoke, store, library, monkeypatch):
    monkeypatch.setenv("FUNATLAS_SCHEMA", store.schema)
    monkeypatch.setenv("FUNATLAS_DB", store.dsn)
    item = file(
        library,
        Objection(
            edition=library.edition,
            study="opening",
            note=library.pack.studies["opening"].support[0],
            concern="version",
            scope=Scope(project="cli", build="one", cohort="initial"),
        ),
    )
    assert item.id in {r["id"] for r in invoke("tickets")}
    assert invoke("review", item.id, 1, "accepted")["status"] == "accepted"
    invoke("review", item.id, 1, "dismissed", error="Stale")
    assert item.id in {r["id"] for r in invoke("tickets", "--status", "accepted")}
    assert invoke("review", item.id, 2, "withdrawn")["step"] == 3
    assert item.id not in {r["id"] for r in invoke("tickets")}
