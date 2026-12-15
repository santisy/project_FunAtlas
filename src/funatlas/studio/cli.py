"""Install and query a FunAtlas research edition."""

import argparse
import json
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from ..config import Settings
from ..db import database, migrate
from ..embedding import Encoder
from ..encoder_assets import MODEL_FILES, acquire
from ..flash import Completion, Flash, request_digest
from . import billing, review
from .consult import Question, consult
from .depth import current_pack
from .design_model import DesignModel
from .discovery import Browse, browse, inspect
from .engine import Prior, Request, advise
from .indexing import publish
from .pack import load
from .revision import diff
from .service import Library, open_library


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
    settings: Settings, *, lexical: bool = False, fetch: bool = False, current: bool = False
) -> dict[str, Any]:
    if lexical and fetch:
        raise ValueError("Lexical editions require no downloads")
    if fetch:
        acquire(MODEL_FILES, settings.cache)
    if not lexical and not all(f.verified(settings.cache) for f in MODEL_FILES):
        raise ValueError(
            "Missing or invalid encoder files. Use install --fetch or install --lexical."
        )
    pack = current_pack() if current else load()
    encoder = None if lexical else Encoder(settings.cache)
    with database(settings) as pool, pool.connection() as conn:
        migrate(conn, settings.schema)
        return publish(conn, pack, encoder)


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
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--current", action="store_true", help="Use the expanded v0.3 edition")
    cmd = p.add_subparsers(dest="cmd", required=True)
    cmd.add_parser("stats", help="Validate bundled records without a database")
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
    browse_cmd.add_argument("--topic")
    browse_cmd.add_argument("--depth", default="any")
    browse_cmd.add_argument("--limit", default=6, type=int)
    browse_cmd.add_argument("--offset", default=0, type=int)
    browse_cmd.add_argument("--phase")
    browse_cmd.add_argument("--operator")
    chat = cmd.add_parser("chat", help="Ask the live design engine one or more questions in order")
    chat.add_argument("questions", nargs="+")
    chat.add_argument("--brief", default="")
    chat.add_argument(
        "--live",
        action="store_true",
        required=True,
        help="Send the game context and evidence to metered DeepSeek Flash",
    )
    question = cmd.add_parser("ask", help="Historical pilot only. Consult a pinned research plan")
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
    queue = cmd.add_parser("tickets", help="List scoped objections for this edition")
    queue.add_argument(
        "--status", default="pending", choices=["pending", "accepted", "dismissed", "withdrawn"]
    )
    decision = cmd.add_parser("review", help="Append an operator decision in the active edition")
    decision.add_argument("id")
    decision.add_argument("expected_step", type=int)
    decision.add_argument("status", choices=["accepted", "dismissed", "withdrawn"])
    return p


def main() -> None:
    cmd = parser()
    a = cmd.parse_args()
    settings = Settings()
    try:
        if a.cmd == "diff":
            show(diff(load(a.previous), load(a.candidate)))
            return
        if a.cmd == "stats":
            pack = current_pack() if a.current else load()
            show({"dataset": pack.revision, **pack.stats()})
            return
        if a.cmd == "install":
            show(install(settings, lexical=a.lexical, fetch=a.fetch, current=a.current))
            return
        with open_library(settings, feedback=a.cmd == "review", current=a.current) as lib:
            if a.cmd == "browse":
                show(
                    browse(
                        lib,
                        Browse.model_validate(
                            {k: v for k, v in vars(a).items() if k not in {"cmd", "current"}}
                        ),
                    )
                )
            elif a.cmd == "chat":
                history: list[Prior] = []
                with Flash() as api:
                    model = DesignModel(api)
                    for question in a.questions:
                        advice = advise(
                            lib, model, Request(question=question, brief=a.brief), history
                        )
                        show(advice)
                        history.append(advice.prior(question))
            elif a.cmd == "ask":
                ask(lib, a)
            elif a.cmd == "inspect":
                show(inspect(lib, a.edition, a.keys))
            elif a.cmd == "tickets":
                show(review.tickets(lib, status=a.status))
            elif a.cmd == "review":
                with lib.pool.connection() as conn:
                    ruling = review.Ruling(id=a.id, expected_step=a.expected_step, status=a.status)
                    if review.current(conn, a.id).edition != lib.edition:
                        raise ValueError("Select a ticket from this edition")
                    show(review.decide(conn, ruling))
    except (ValueError, RuntimeError) as e:
        cmd.error(str(e))
