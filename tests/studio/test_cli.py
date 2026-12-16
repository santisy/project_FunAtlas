"""Exercise the public entry points. No external requests, user config or persistent data."""

import json
import sys
from dataclasses import replace
from datetime import UTC, datetime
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
    assert invoke("--pilot", "stats") == {"dataset": pack.revision, **pack.stats()}
    result = invoke("diff", BUNDLE, BUNDLE)
    assert result["previous"] == result["candidate"] == pack.revision
    assert not result["review_plans"] and result["passages_requiring_encoding"] == 0
    invoke("install", error="Missing or invalid encoder files")
    with pytest.raises(ValueError, match="no downloads"):
        cli.install(Settings(), lexical=True, fetch=True)
    assert not list(tmp_path.iterdir())


def test_group_stats_separate_titles_from_player_records(invoke, monkeypatch, pack):
    invoke("--pilot", "stats", "--by-genre", error="--expanded")
    invoke("--v03", "stats", "--by-topic", "players", error="--expanded")
    example = replace(pack, genres=dict.fromkeys(pack.catalog, "deckbuilder"))
    monkeypatch.setattr(cli, "select_pack", lambda **kwargs: example)
    stats = invoke("--expanded", "stats", "--by-genre")
    group = stats["by_genre"]["deckbuilder"]
    assert group["catalog"] == len(pack.catalog)
    assert group["with_players"] <= group["with_notes"] < group["catalog"]
    assert group["both"] == len(pack.focus)
    assert group["players"] == group["reviews"] + group["discussions"] == stats["player_notes"]
    assert group["changes"] + group["players"] + group["rules"] == stats["anchors"]
    assert group["reviews_english"] + group["reviews_schinese"] <= group["reviews"]
    assert (
        group["with_players_in_cutoff_year"] <= group["players_in_cutoff_year"] <= group["players"]
    )
    stats = invoke("--expanded", "stats", "--by-topic", "players")
    assert stats["channel"] == "players"
    assert set(stats["games_by_topic"]) == set(pack.topics)
    for topic, counts in stats["games_by_topic"].items():
        games = {
            pack.apps[key]
            for key, note in pack.notes.items()
            if pack.sources[note.source].channel == "review" and topic in note.topics
        }
        assert counts == {"deckbuilder": len(games)}


@pytest.mark.parametrize(
    ("env", "flags", "expected"),
    [
        (None, (), (False, True)),
        ("v04", (), (False, True)),
        ("v03", (), (True, False)),
        ("v03", ("--v04",), (False, True)),
        ("v03", ("--expanded",), (False, True)),
        ("v04", ("--current",), (True, False)),
        ("v04", ("--v03",), (True, False)),
        ("v04", ("--pilot",), (False, False)),
    ],
)
def test_cli_and_design_server_share_defaults(invoke, monkeypatch, pack, env, flags, expected):
    from funatlas.studio.design_mcp import configured_version

    monkeypatch.delenv("FUNATLAS_EDITION", raising=False)
    if env:
        monkeypatch.setenv("FUNATLAS_EDITION", env)
    assert configured_version() == (env or "v04")
    selected = []

    def choose(*, current, expanded):
        selected.append((current, expanded))
        return pack

    monkeypatch.setattr(cli, "select_pack", choose)
    invoke(*flags, "stats")
    assert selected == [expected]


def test_no_silent_pilot_or_invalid_edition(invoke, monkeypatch):
    monkeypatch.setenv("FUNATLAS_EDITION", "unknown")
    invoke("stats", error="must be v03 or v04")
    monkeypatch.delenv("FUNATLAS_EDITION")
    invoke("ask", "How do I balance energy?", error="chat --live")
    invoke("tickets", error="--pilot")
    invoke("review", "unused", 1, "accepted", error="--pilot")
    invoke("--pilot", "--v04", "stats", error="not allowed")


def test_coverage_uses_original_post_time_in_utc_not_edit_or_collection(pack):
    cutoff = datetime.fromisoformat("2027-01-01T02:00:00+09:00")
    start = int(datetime(2026, 1, 1, tzinfo=UTC).timestamp())
    last = int(cutoff.timestamp())
    keys = [k for k, n in pack.notes.items() if pack.sources[n.source].channel == "review"][:4]
    sources, notes = {}, {}
    for key, created in zip(keys, [start - 1, start, last, last + 1], strict=True):
        original = pack.notes[key]
        notes[key] = original.model_copy(update={"source": key})
        sources[key] = pack.sources[original.source].model_copy(
            update={
                "created": created,
                "updated": last + 1,
                "fetched": cutoff,
                "early_access": True,
            }
        )
    example = replace(
        pack,
        plan=pack.plan.model_copy(update={"cutoff": cutoff}),
        genres={1: "deckbuilder", 2: "deckbuilder"},
        anchors={1: keys[1:3], 2: keys[::3]},
        notes=notes,
        sources=sources,
    )
    group = example.coverage_by_genre["deckbuilder"]
    assert group["cutoff_year"] == 2026
    assert group["players_in_cutoff_year"] == 2
    assert group["with_players_in_cutoff_year"] == 1
    assert group["reviews_early_access"] == 4


@pytest.mark.db
def test_local_cli_round_trip(invoke, library, store, monkeypatch):
    monkeypatch.setenv("FUNATLAS_SCHEMA", store.schema)
    monkeypatch.setenv("FUNATLAS_DB", store.dsn)
    assert invoke("--pilot", "install", "--lexical")["existing"]
    results = invoke("--pilot", "browse", "--phase", "play", "--limit", 1)
    assert results["total"] > 0 and len(results["games"]) == 1
    assert results["edition"] == library.edition
    answer = invoke("--pilot", "ask", "Does drawing more help a dead hand or do we need energy?")
    assert answer["plan"]["study"] == "opening"
    note = answer["plan"]["counter"][0]
    records = invoke("--pilot", "inspect", library.edition, note["key"])["records"]
    assert records[0]["key"] == note["key"] and records[0]["limit"] == note["limit"]
    other = invoke(
        "--pilot",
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
    invoke("--pilot", "inspect", "1" * 64, note["key"], error="current edition")
    invoke("--pilot", "ask", "Check again", "--public-flash", error="--ledger")
    invoke(
        "--pilot",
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
    assert item.id in {r["id"] for r in invoke("--pilot", "tickets")}
    assert invoke("--pilot", "review", item.id, 1, "accepted")["status"] == "accepted"
    invoke("--pilot", "review", item.id, 1, "dismissed", error="Stale")
    assert item.id in {r["id"] for r in invoke("--pilot", "tickets", "--status", "accepted")}
    assert invoke("--pilot", "review", item.id, 2, "withdrawn")["step"] == 3
    assert item.id not in {r["id"] for r in invoke("--pilot", "tickets")}
