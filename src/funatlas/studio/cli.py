"""Install and query a FunAtlas research edition."""

import argparse
import json
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any, get_args

from psycopg import Error as DatabaseError
from pydantic import BaseModel

from ..config import Settings
from ..db import database, migrate
from ..embedding import Encoder
from ..encoder_assets import MODEL_FILES, acquire
from ..flash import Completion, Flash, request_digest
from . import billing, release, review
from .consult import Question, consult
from .design_model import DesignModel
from .discovery import Browse, BrowseChannel, PlayerDetail, browse, inspect, topic_coverage
from .engine import Advice, Prior, Request, advise
from .genres import LABELS
from .indexing import publish
from .pack import load
from .release import configured_version, isolated, open_snapshot, snapshot_pack
from .revision import diff
from .service import Library, open_library, select_pack


def show(value: Any) -> None:
    print(
        json.dumps(
            value,
            indent=2,
            ensure_ascii=False,
            default=lambda x: x.model_dump(mode="json") if isinstance(x, BaseModel) else str(x),
        )
    )


def install(
    settings: Settings,
    *,
    lexical: bool = False,
    fetch: bool = False,
    current: bool = False,
    expanded: bool = False,
    snapshot: bool = False,
) -> dict[str, Any]:
    if snapshot and current:
        raise ValueError("Select a single evidence edition")
    if lexical and fetch:
        raise ValueError("Lexical editions require no downloads")
    if fetch:
        acquire(MODEL_FILES, settings.cache)
    if not lexical and not all(f.verified(settings.cache) for f in MODEL_FILES):
        raise ValueError(
            "Missing or invalid encoder files. Use install --fetch or install --lexical."
        )
    if snapshot:
        pack = snapshot_pack()
        settings = isolated(settings)
    else:
        pack = select_pack(current=current, expanded=expanded)
    encoder = None if lexical else Encoder(settings.cache)
    with database(settings) as pool, pool.connection() as conn:
        migrate(conn, settings.schema)
        result = publish(conn, pack, encoder)
        if not result["existing"]:
            # Statistics from a smaller edition can trigger a nested loop across every title.
            # Refresh on installation only. Rolled-back previews must leave statistics alone.
            conn.execute("ANALYZE atlas_game, atlas_unit, atlas_source, atlas_edge")
        return result


def ask(lib: Library, args: argparse.Namespace) -> None:
    q = Question(
        query=args.query,
        app=args.app,
        topic=args.topic,
        view=args.view,
        edition=args.edition,
        study=args.study,
        objection=args.objection,
    )
    if not args.public_flash:
        show(consult(lib, q))
        return
    if not args.ledger or q.app is not None or q.study is not None:
        raise ValueError(
            "Supply --ledger and a public, unscoped design question for --public-flash."
        )
    with Flash() as client:

        def call(kind: str, body: dict[str, Any]) -> Completion:
            label = f"public-{kind}-{request_digest(body)}"
            return billing.run(client, args.ledger, "public", label, body)

        show(consult(lib, q, advisor=call))


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description=__doc__,
        epilog="Default edition is v0.4. An explicit flag takes precedence over FUNATLAS_EDITION.",
    )
    versions = p.add_mutually_exclusive_group()
    versions.add_argument(
        "--v05",
        dest="version",
        action="store_const",
        const="v05",
        help="Use the audited snapshot with additional player accounts and historical changes",
    )
    versions.add_argument(
        "--v04",
        "--expanded",
        dest="version",
        action="store_const",
        const="v04",
        help="Use all six groups, player accounts, developer updates and Wikipedia rules",
    )
    versions.add_argument(
        "--v03",
        "--current",
        dest="version",
        action="store_const",
        const="v03",
        help="Reproduce the v0.3 edition",
    )
    versions.add_argument(
        "--pilot",
        dest="version",
        action="store_const",
        const="v02",
        help="Reproduce the v0.2 pilot and its fixed research plans",
    )
    cmd = p.add_subparsers(dest="cmd", required=True)
    cmd.add_parser(
        "doctor", help="Check the installed index and local Flash configuration without paid calls"
    )
    stats = cmd.add_parser("stats", help="Validate bundled records without a database")
    stats.add_argument(
        "--by-genre", action="store_true", help="Break down titles and records in --expanded"
    )
    stats.add_argument(
        "--by-topic",
        choices=get_args(BrowseChannel),
        help="Count distinct games by mechanic and genre for one source in --expanded",
    )
    usage = cmd.add_parser("usage", help="Read aggregate local Flash usage without an API call")
    window = usage.add_mutually_exclusive_group()
    window.add_argument("--day", type=date.fromisoformat, help="UTC date, defaults to today")
    window.add_argument("--since", help="Inclusive date in UTC or timestamp with offset")
    usage.add_argument("--until", help="Exclusive end for --since, default now")
    usage.add_argument(
        "--holiday",
        type=date.fromisoformat,
        action="append",
        help="Chinese public holiday date to price off peak. Repeat for multiple days.",
    )
    compare = cmd.add_parser("diff", help="Compare two bundle directories before publishing")
    compare.add_argument("previous", type=Path)
    compare.add_argument("candidate", type=Path)
    install_cmd = cmd.add_parser("install", help="Publish a transactional database edition")
    group = install_cmd.add_mutually_exclusive_group()
    group.add_argument(
        "--fetch", action="store_true", help="Download only the pinned retrieval encoder"
    )
    group.add_argument("--lexical", action="store_true", help="Skip vector ranking")
    browse_cmd = cmd.add_parser("browse", help="Look up an AppID, title or tag")
    browse_cmd.add_argument("--title")
    browse_cmd.add_argument("--app", type=int)
    browse_cmd.add_argument("--tag")
    browse_cmd.add_argument("--genre", choices=tuple(LABELS))
    browse_cmd.add_argument("--channel", choices=get_args(BrowseChannel))
    browse_cmd.add_argument(
        "--player-detail",
        choices=get_args(PlayerDetail),
        help="Require optional structured fields on the same player account",
    )
    browse_cmd.add_argument("--topic")
    browse_cmd.add_argument("--depth", default="any")
    browse_cmd.add_argument("--limit", default=6, type=int)
    browse_cmd.add_argument("--offset", default=0, type=int)
    browse_cmd.add_argument("--phase")
    browse_cmd.add_argument("--operator")
    chat = cmd.add_parser("chat", help="Ask the live design engine one or more questions in order")
    chat.add_argument("questions", nargs="+")
    chat.add_argument("--brief", default="")
    chat.add_argument("--app", type=int)
    chat.add_argument("--genre", choices=tuple(LABELS))
    chat.add_argument("--channel", choices=get_args(BrowseChannel))
    chat.add_argument(
        "--evidence-only",
        action="store_true",
        help="v0.5 only. Pay for query planning and read local candidates without a writer.",
    )
    chat.add_argument("--observation", default="", help="Observation to share on the first turn")
    chat.add_argument(
        "--pin",
        action="append",
        default=[],
        help="Constrain the first answer to consider this evidence key",
    )
    feedback = cmd.add_parser("feedback", help="Review the local FUNATLAS_PROJECT queue in v0.4")
    feedback.add_argument(
        "--history", action="store_true", help="Include every previous review step"
    )
    feedback.add_argument("--decide", choices=["attach", "exclude", "dismiss", "withdraw"])
    feedback.add_argument("--id")
    feedback.add_argument("--step", type=int)
    feedback.add_argument(
        "--share",
        action="store_true",
        help="Make this attachment visible to MCP clients and hosted design requests",
    )
    chat.add_argument(
        "--live",
        action="store_true",
        required=True,
        help="Send the game context and evidence to metered DeepSeek Flash",
    )
    question = cmd.add_parser("ask", help="Replay a fixed v0.2 research plan with --pilot")
    question.add_argument("query")
    question.add_argument("--app", type=int)
    for key in ["view", "topic", "objection", "study", "edition"]:
        question.add_argument("--" + key)
    question.add_argument(
        "--public-flash",
        action="store_true",
        help="Send a public question to DeepSeek Flash. Costs money. Requires --ledger.",
    )
    question.add_argument(
        "--ledger",
        type=Path,
        help="Private receipt directory, shared by all calls under the same budget",
    )
    cite = cmd.add_parser("inspect", help="Resolve up to eight source keys")
    cite.add_argument("edition")
    cite.add_argument("keys", nargs="+")
    queue = cmd.add_parser("tickets", help="List scoped objections with --pilot")
    queue.add_argument(
        "--status", default="pending", choices=["pending", "accepted", "dismissed", "withdrawn"]
    )
    decision = cmd.add_parser("review", help="Review a v0.2 objection with --pilot")
    decision.add_argument("id")
    decision.add_argument("expected_step", type=int)
    decision.add_argument("status", choices=["accepted", "dismissed", "withdrawn"])
    return p


def main() -> None:
    cmd = parser()
    a = cmd.parse_args()
    try:
        if a.cmd == "usage":
            from .usage import instant, report

            if a.until and not a.since:
                cmd.error("Use --until together with --since")
            now = datetime.now(UTC)
            if a.since:
                start = instant(a.since)
                end = instant(a.until) if a.until else now
            else:
                start = instant(str(a.day or now.date()))
                end = start + timedelta(days=1)
            show(report(start, end, set(a.holiday or [])))
            return
        settings = Settings()
        if a.cmd == "diff":
            show(diff(load(a.previous), load(a.candidate)))
            return
        version = vars(a).pop("version") or configured_version()
        if a.cmd == "chat" and a.evidence_only and (version != "v05" or len(a.questions) != 1):
            cmd.error("Use --v05 chat --live --evidence-only with one question.")
        current, expanded = version == "v03", version in {"v04", "v05"}
        if a.cmd == "ask" and version != "v02":
            cmd.error("Use chat --live for design advice or --pilot ask for a fixed v0.2 plan.")
        if a.cmd in {"tickets", "review"} and version != "v02":
            cmd.error("Use feedback for a v0.4 project or --pilot for v0.2 objections.")
        if a.cmd == "stats":
            if (a.by_genre or a.by_topic) and not expanded:
                cmd.error("Use --expanded stats for genre and topic coverage")
            pack = (
                snapshot_pack()
                if version == "v05"
                else select_pack(current=current, expanded=expanded)
            )
            detail: dict[str, object] = {"by_genre": pack.coverage_by_genre} if a.by_genre else {}
            if version == "v05":
                from .snapshot import manifest

                record = manifest()
                detail["snapshot"] = record.model_dump(exclude={"new_games"})
                detail["searchable"] = len(pack.apps)
                detail["titles_with_steam_reviews"] = len(
                    {
                        pack.apps[k]
                        for k, n in pack.notes.items()
                        if pack.sources[n.source].channel == "review"
                    }
                )
            if a.by_topic:
                detail["channel"] = a.by_topic
                detail["games_by_topic"] = topic_coverage(pack)[a.by_topic]
            show({"dataset": pack.revision, **pack.stats(), **detail})
            return
        if a.cmd == "install":
            show(
                install(
                    settings,
                    lexical=a.lexical,
                    fetch=a.fetch,
                    current=current,
                    expanded=expanded,
                    snapshot=version == "v05",
                )
            )
            return
        if a.cmd == "feedback" and not expanded:
            cmd.error("Use --expanded feedback with a private project")
        selected = (
            open_snapshot(settings)
            if version == "v05"
            else open_library(
                settings, feedback=a.cmd == "review", current=current, expanded=expanded
            )
        )
        with selected as lib:
            if expanded and a.cmd in {"chat", "feedback"}:
                from .revisions import enable

                lib = enable(lib)
            if a.cmd == "doctor":
                from .readiness import diagnose

                show(diagnose(lib, version))
            elif a.cmd == "feedback":
                from .revisions import Project

                project = lib.reviews
                if not isinstance(project, Project):
                    raise ValueError("Choose a local project with FUNATLAS_PROJECT")
                if a.decide:
                    if not a.id or not a.step or a.history:
                        raise ValueError("A decision needs --id and --step, without --history")
                    result = project.decide(a.id, a.step, a.decide, share=a.share)
                    show({"receipt": result, "revision": project().revision})
                else:
                    if a.id or a.step or a.share:
                        raise ValueError("Use --decide for an approval or withdrawal")
                    show(
                        {
                            "revision": project().revision,
                            "items": project.entries(history=a.history),
                        }
                    )
            elif a.cmd == "browse":
                show(
                    browse(
                        lib,
                        Browse.model_validate({k: v for k, v in vars(a).items() if k != "cmd"}),
                    )
                )
            elif a.cmd == "chat":
                history: list[Prior] = []
                advice: Advice
                with Flash() as api:
                    model = DesignModel(api)
                    for i, question in enumerate(a.questions):
                        request = Request(
                            question=question,
                            brief=a.brief,
                            app=a.app,
                            genre=a.genre,
                            channel=a.channel,
                            pins=a.pin if not i else [],
                            observation=a.observation if not i else "",
                        )
                        if isinstance(lib, release.SnapshotLibrary):
                            if a.evidence_only:
                                from .planned_evidence import prepare

                                show(prepare(lib, model, request))
                                return
                            from . import advisor
                            from .continuity import remember

                            advice = advisor.consult(lib, model, request, history)
                            history.append(remember(request, advice))
                        else:
                            advice = advise(lib, model, request, history)
                            history.append(advice.prior(question))
                        show(advice)
            elif a.cmd == "ask":
                ask(lib, a)
            elif a.cmd == "inspect":
                if isinstance(lib, release.SnapshotLibrary):
                    show(release.inspect(lib, a.edition, a.keys))
                else:
                    show(inspect(lib, a.edition, a.keys))
            elif a.cmd == "tickets":
                show(review.tickets(lib, status=a.status))
            elif a.cmd == "review":
                with lib.pool.connection() as conn:
                    ruling = review.Ruling(id=a.id, expected_step=a.expected_step, status=a.status)
                    if review.current(conn, a.id).edition != lib.edition:
                        raise ValueError("Select a ticket from this edition")
                    show(review.decide(conn, ruling))
    except DatabaseError:
        cmd.error(
            "Cannot read the selected database. Check PostgreSQL, FUNATLAS_DB and the installed edition."
        )
    except (ValueError, RuntimeError) as e:
        cmd.error(str(e))
