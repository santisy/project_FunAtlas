"""Exercise public MCP routing and the lexical snapshot through a clean stdio client."""

import asyncio
import json
import sys
import tomllib
from collections import Counter
from collections.abc import Iterator
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest
from mcp import Client, StdioServerParameters
from mcp.types import TextContent
from psycopg import sql

from funatlas.config import Settings
from funatlas.db import database
from funatlas.studio import cli, design_mcp, gateway, interactions, release, service, snapshot

MODULE = "funatlas.studio.gateway"
type Installed = tuple[Settings, snapshot.Snapshot, dict[str, Any]]


def test_studio_launchers_route_through_the_gateway() -> None:
    root = Path(__file__).resolve().parents[2]
    scripts = tomllib.loads((root / "pyproject.toml").read_text())["project"]["scripts"]
    assert scripts["funatlas-mcp"] == f"{MODULE}:main"
    assert scripts["funatlas-mcp-pilot"] == "funatlas.studio.mcp:main"
    config = json.loads((root / ".mcp.studio.json").read_bytes())
    assert config["mcpServers"]["funatlas"] == {
        "command": "uv",
        "args": ["run", "--offline", "--frozen", "python", "-m", MODULE],
    }


@pytest.mark.parametrize("version", [None, "v03", "v04"])
def test_previous_editions_keep_the_original_entry_point(
    monkeypatch: pytest.MonkeyPatch, version: str | None
) -> None:
    monkeypatch.delenv("FUNATLAS_EDITION", raising=False)
    if version:
        monkeypatch.setenv("FUNATLAS_EDITION", version)
    calls: list[str] = []
    monkeypatch.setattr(design_mcp, "main", lambda: calls.append(service.configured_version()))
    gateway.main()
    assert calls == [version or "v04"]


def test_invalid_edition_never_falls_back(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FUNATLAS_EDITION", "other")
    with pytest.raises(ValueError, match="FUNATLAS_EDITION"):
        gateway.main()


def stdio(settings: Settings, home: Path, **options: str) -> Client:
    params = StdioServerParameters(
        command=sys.executable,
        args=["-m", MODULE],
        cwd=home,
        env={
            "HOME": str(home),
            "PYTHONDONTWRITEBYTECODE": "1",
            "FUNATLAS_SCHEMA": settings.schema,
            "FUNATLAS_DB": settings.dsn,
            "FUNATLAS_CACHE": str(settings.cache),
            "FUNATLAS_EDITION": "v05",
            **options,
        },
    )
    return Client(params, read_timeout_seconds=60)


async def call(client: Client, name: str, **args: object) -> dict[str, Any]:
    result = await client.call_tool(name, args)
    data = result.structured_content
    assert not result.is_error and isinstance(data, dict)
    return data


@pytest.fixture(scope="module")
def lexical_snapshot(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Installed]:
    settings = Settings(schema=f"fa_gateway_{uuid4().hex}", cache=tmp_path_factory.mktemp("empty"))
    bundle = snapshot.load()
    with database(settings) as pool:
        try:
            with pytest.MonkeyPatch.context() as patch:
                patch.delenv("FUNATLAS_UPDATE", raising=False)
                patch.setattr(snapshot, "load", lambda: bundle)
                index = cli.install(settings, lexical=True, snapshot=True)
            assert index["encoder"] == "lexical" and index["new_vectors"] == 0
            yield settings, bundle, index
        finally:
            with pool.connection() as conn:
                conn.execute(
                    sql.SQL("DROP SCHEMA IF EXISTS {} CASCADE").format(
                        sql.Identifier(release.isolated(settings).schema)
                    )
                )


@pytest.mark.db
def test_clean_stdio_snapshot_search_and_inspection(
    lexical_snapshot: Installed, tmp_path: Path
) -> None:
    settings, bundle, index = lexical_snapshot
    pack = bundle.pack
    hints = interactions.load(pack)
    # Choose a review visible on the first inspection page without hardcoding a title.
    counts = Counter(pack.apps[k] for k in pack.notes)
    key = next(k for k in hints if counts[pack.apps[k]] <= 8)

    async def check() -> None:
        async with stdio(settings, tmp_path) as client:
            tools = {t.name: t for t in (await client.list_tools()).tools}
            assert not {"submit_feedback", "request_evidence", "playtest_report"} & tools.keys()
            assert all(
                t.annotations and t.annotations.read_only_hint and not t.annotations.open_world_hint
                for name, t in tools.items()
                if name != "consult_design"
            )
            off = await client.call_tool("consult_design", {"question": "Which rule to test?"})
            assert off.is_error and isinstance(off.content[0], TextContent)
            assert "Local search remains available" in off.content[0].text
            status = await call(client, "dataset_status")
            assert status["version"] == "v05" and status["retrieval"] == "text"
            assert status["edition"] == index["edition"]
            assert status["dataset"] == pack.revision
            assert status["catalog"] == len(pack.catalog)
            assert status["titles_with_evidence"] == index["titles_with_evidence"]
            assert (
                sum(status["sources_by_channel"].values()) == status["sources"] == len(pack.sources)
            )
            assert status["records_by_channel"]["review"] == index["steam_reviews"]
            assert (
                sum(status["records_by_channel"].values()) == status["searchable"] == len(pack.apps)
            )
            assert status["highlights"] == len(hints) > 0
            assert "no observations" in status["guidance"]
            results = await call(
                client,
                "find_examples",
                filters={"app": pack.apps[key], "channel": "review", "limit": 8},
            )
            request = results["inspect_evidence"]
            assert key in request["keys"] and request["edition"] == status["edition"]
            inspection = await call(client, "inspect_evidence", **request)
            assert len(inspection["records"]) == len(request["keys"])
            assert inspection["snapshot_checks"][key] == bundle.grades[key]
            assert inspection["highlights"][key] == hints[key].model_dump(mode="json")
            assert set(inspection["highlights"]) <= set(request["keys"])

            # Reproduce the public puzzle walkthrough without access to raw reviews.
            for app, example, phrase in (
                (2621420, "g2621420-r5c3cf07b72c67e-1aa687443c", "guide"),
                (3194840, "g3194840-r2c12f7b5b1e352-1b25765bf9", "friend"),
            ):
                page = await call(
                    client, "find_examples", filters={"app": app, "channel": "review", "limit": 8}
                )
                assert example in page["inspect_evidence"]["keys"]
                item = await call(
                    client, "inspect_evidence", edition=status["edition"], keys=[example]
                )
                link = item["highlights"][example]
                assert item["snapshot_checks"][example] == "paired"
                assert link["type"] == "behavior" and phrase in link["result"]
                assert link["cue"] in link["statement"] and link["result"] in link["statement"]

    asyncio.run(check())


@pytest.mark.db
@pytest.mark.parametrize("preview", ["0", "1"])
def test_project_tools_and_handoff_require_host_opt_in(
    lexical_snapshot: Installed, tmp_path: Path, preview: str
) -> None:
    settings, bundle, _ = lexical_snapshot
    report = tmp_path / "report.json"
    options = {
        "FUNATLAS_PROJECT": "gateway-test",
        "FUNATLAS_EVIDENCE_PREVIEW": preview,
        "FUNATLAS_AUTHORIZED_REPORT": str(report),
    }

    async def check() -> None:
        async with stdio(settings, tmp_path, **options) as client:
            names = {t.name for t in (await client.list_tools()).tools}
            assert {"submit_feedback", "feedback_status", "playtest_report"} <= names
            assert (
                ("request_evidence" in names)
                == ("evidence_request_status" in names)
                == (preview == "1")
            )
            assert (await call(client, "playtest_report"))["status"] == "waiting_for_first_delivery"
            report.write_text('{"status":"complete"}')
            assert (await call(client, "playtest_report"))["status"] == "complete"
            status = await call(client, "dataset_status")
            encoded = json.dumps(status)
            assert "gateway-test" not in encoded and str(tmp_path) not in encoded
            if preview == "1":
                ticket = await call(
                    client,
                    "request_evidence",
                    genre="puzzle",
                    question="Which cues explain a reset?",
                )
                assert ticket["status"] == "pending"
                feedback = await call(
                    client,
                    "submit_feedback",
                    evidence=next(iter(bundle.grades)),
                    category="scope",
                    observation="Check the rule in a second build.",
                )
                assert feedback["status"] == "pending"
                assert await call(client, "dataset_status") == status

    asyncio.run(check())
