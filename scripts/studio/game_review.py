"""Optional post-build MCP profile. Access is limited to one immutable game per process."""

import argparse
import json
import os
import tempfile
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path
from threading import Lock
from typing import Literal

from mcp.server import MCPServer
from pydantic import BaseModel, Field

from funatlas.config import Settings
from funatlas.flash import Flash
from funatlas.studio.design_mcp import LIVE, server
from funatlas.studio.design_model import DesignModel
from funatlas.studio.mcp import QUEUE, READ
from funatlas.studio.revisions import Project, enable
from funatlas.studio.service import open_library

from .game_player import grant, public_critique, run
from .last_chance import analyze
from .playtest_feedback import Nomination, Selection, losing_endings, nominate


class Progress(BaseModel):
    build: str
    seed: int
    limit: int
    clicks: int
    status: Literal["ready", "running", "failed", "complete"]
    stage: int | None = None
    phase: str | None = None
    error: str | None = None


class Findings(Progress):
    outcome: str | None = None
    replayed: int | None = None
    traceHash: str | None = None
    critique: dict | None = None
    branch: dict | None = None
    moves: list[dict] | None = None
    next_offset: int | None = None
    decision: dict | None = Field(default=None, exclude_if=lambda value: value is None)


class Recovery(BaseModel):
    status: Literal[
        "awaiting_playtest", "not_a_loss", "running", "failed", "found", "budget_limit", "exhausted"
    ]
    build: str
    checked: int | None = None
    step: int | None = None
    played: str | None = None
    alternative: list[str] | None = None
    losing_endings_after_played: int | None = Field(default=None, exclude_if=lambda v: v is None)
    further_clicks_to_win: int | None = Field(default=None, exclude_if=lambda v: v is None)
    traceHash: str | None = None
    error: str | None = None


@contextmanager
def review_server(
    lib,
    model,
    game: Path,
    out: Path,
    *,
    seed=733,
    limit=128,
    assets=None,
    search_budget=500,
    factory=None,
    profile=None,
) -> Iterator[MCPServer]:
    if out.exists() or not 1 <= limit <= 160 or not 0 <= seed < 2**32:
        raise ValueError("Choose a fresh report folder, valid seed and action limit")
    if not 1 <= search_budget <= 5000:
        raise ValueError("Search budget must be between 1 and 5000")
    with tempfile.TemporaryDirectory() as tmp, ThreadPoolExecutor(max_workers=1) as pool:
        approved = Path(tmp) / "approved"
        files = grant(game, approved, assets)
        if profile:
            profile.approve(approved, files, seed, limit)
        mcp = server(lib, model)
        job = None
        recovery = None
        lock = Lock()
        progress = {"clicks": 0}

        def update(row):
            with lock:
                progress.update(
                    clicks=row["step"], stage=row["result"]["stage"], phase=row["result"]["phase"]
                )

        def state():
            info = {"build": files["index.html"], "seed": seed, "limit": limit, **progress}
            if job is None:
                return dict(info, status="ready")
            if not job.done():
                return dict(info, status="running")
            if job.exception() is not None:
                return dict(info, status="failed", error=type(job.exception()).__name__)
            return dict(info, status="complete")

        @mcp.tool(annotations=LIVE)
        def start_playtest(build: str) -> Progress:
            """Pass the build hash from playtest_report to play this approved game with DeepSeek Flash. Game UI text and controls leave the machine. One metered run per process, subsequent calls return its progress. Check playtest_report for results."""
            nonlocal job
            if build != files["index.html"]:
                raise ValueError("The approved game hash is required")
            with lock:
                if job is None:
                    job = pool.submit(
                        run,
                        approved,
                        out,
                        lib,
                        model,
                        seed=seed,
                        limit=limit,
                        progress=update,
                        profile=profile,
                    )
                return Progress(**state())

        @mcp.tool(annotations=READ)
        def playtest_report(offset: int = 0) -> Findings:
            """Read progress, findings and the next ten browser actions of the approved playthrough. This never starts a job. No paths, credentials or personal votes."""
            if offset < 0:
                raise ValueError("Use a nonnegative offset")
            with lock:
                info = state()
                if info["status"] != "complete":
                    return Findings(**info)
                report = job.result()
                actions = report["moves"]
                return Findings.model_validate(
                    {
                        **info,
                        "outcome": report["outcome"],
                        "replayed": report["replayed"],
                        "traceHash": report["traceHash"],
                        "critique": public_critique(report),
                        "branch": report["branch"],
                        "decision": report.get("decision"),
                        "moves": actions[offset : offset + 10],
                        "next_offset": offset + 10 if offset + 10 < len(actions) else None,
                    }
                )

        def search(report):
            result = analyze(approved, report, budget=search_budget, factory=factory)
            with (out / "recovery.json").open("x") as handle:
                json.dump(result, handle, indent=2)
                handle.write("\n")
            return result

        @mcp.tool(annotations=READ)
        def find_recovery(build: str) -> Recovery:
            """After an approved loss, search legal continuations backwards for the last recoverable choice. Uses offline browser computation only. Supply the approved build digest to start or poll. A budget limit is inconclusive. A found continuation was clicked through to a win. Its labels start at the reported one-based step. Losing endings count terminal paths after the original action in this deterministic replay, never player probabilities."""
            nonlocal recovery
            if build != files["index.html"]:
                raise ValueError("The approved game hash is required")
            with lock:
                if job is None or not job.done():
                    return Recovery(status="awaiting_playtest", build=build)
                if job.exception() is not None:
                    return Recovery(
                        status="failed", build=build, error=type(job.exception()).__name__
                    )
                report = job.result()
                if report["outcome"] != "lost":
                    return Recovery(status="not_a_loss", build=build)
                if recovery is None:
                    recovery = pool.submit(search, report)
                if not recovery.done():
                    return Recovery(status="running", build=build)
                if recovery.exception() is not None:
                    return Recovery(
                        status="failed", build=build, error=type(recovery.exception()).__name__
                    )
                result = recovery.result()
                step = result.get("step")
                return Recovery(
                    status=result["status"],
                    build=build,
                    checked=result["checked"],
                    step=step,
                    traceHash=report["traceHash"],
                    played=report["moves"][step - 1]["label"] if step else None,
                    alternative=[r["label"] for r in result["moves"][step - 1 :]] if step else None,
                    losing_endings_after_played=losing_endings(result),
                    further_clicks_to_win=len(result["moves"]) - step if step else None,
                )

        if isinstance(lib.reviews, Project):

            @mcp.tool(annotations=QUEUE)
            def submit_playtest_step(selection: Selection) -> Nomination:
                """Nominate one replayed click for local project review. Choose a relevant public evidence key, one-based move and traceHash from playtest_report. Set include_recovery only for the matching step after find_recovery reports a replayed win. A reviewer must approve it separately."""
                with lock:
                    if state()["status"] != "complete":
                        raise ValueError("Wait for a completed playtest report")
                    alternative = None
                    if selection.include_recovery:
                        if not recovery or not recovery.done() or recovery.exception() is not None:
                            raise ValueError("Complete a recovery search before including it")
                        alternative = recovery.result()
                        if (
                            alternative.get("status") != "found"
                            or alternative["step"] != selection.move
                        ):
                            raise ValueError("Choose the step of a verified recovery")
                    return nominate(
                        lib.reviews,
                        out,
                        job.result(),
                        files,
                        selection.evidence,
                        selection.move,
                        selection.trace,
                        alternative,
                    )

        yield mcp


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--allow-game", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--assets", type=Path)
    parser.add_argument("--seed", type=int, default=733)
    parser.add_argument("--limit", type=int, default=128)
    parser.add_argument(
        "--sky", action="store_true", help="Check the sealed Sky Post game tree after play"
    )
    parser.add_argument(
        "--search-budget",
        type=int,
        default=500,
        help="Maximum alternative moves on a requested recovery search",
    )
    parser.add_argument(
        "--factory", help="Optional local rules factory exposing the public act/state interface"
    )
    args = parser.parse_args()
    os.umask(0o077)
    profile = None
    if args.sky:
        from .trial4.reviewer import FlightReview

        profile = FlightReview()
    expanded = args.sky or os.environ.get("FUNATLAS_EDITION") == "v04"
    edition = {"expanded": True} if expanded else {"current": True}
    with (
        open_library(Settings(), **edition) as lib,
        Flash() as api,
        review_server(
            enable(lib) if expanded else lib,
            DesignModel(api),
            args.allow_game,
            args.out,
            seed=args.seed,
            limit=args.limit,
            assets=args.assets,
            search_budget=args.search_budget,
            factory=args.factory,
            profile=profile,
        ) as mcp,
    ):
        mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
