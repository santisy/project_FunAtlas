"""Launch a private stdio session or print local references for a quick query."""

from __future__ import annotations

import argparse
import os
from contextlib import ExitStack, closing
from functools import cache

from .library import Inspect, Released, Search
from .session import Session


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    index = cli.add_mutually_exclusive_group()
    index.add_argument(
        "--hybrid", action="store_true", help="Use verified local E5 matrices with BM25"
    )
    index.add_argument(
        "--prepared",
        action="store_true",
        help="Use a pinned local BM25 projection built by lab.prepared",
    )
    cli.add_argument(
        "--linked",
        action="store_true",
        help="Enable the local rule-to-player tools or search those groups in CLI mode",
    )
    cli.add_argument("--related-to", help="Filter --linked by one exact rule or player key")
    cli.add_argument(
        "--clarify",
        action="store_true",
        help="Keep up to four trees in memory for decision questions over stdio",
    )
    cli.add_argument(
        "--outcomes",
        action="store_true",
        help="Enable clarification and compare player-controlled terminal outcomes over stdio",
    )
    cli.add_argument(
        "--timing",
        action="store_true",
        help="Enable all three local follow-ups including loss timing and conflicting goals",
    )
    cli.add_argument(
        "--probe",
        action="store_true",
        help="Add bounded replay planning from a single failed run, including timing tools",
    )
    cli.add_argument(
        "--series",
        action="store_true",
        help="Reuse observed endings for up to 32 replay questions on one fixed reset",
    )
    cli.add_argument("--offset", type=int, default=0, help="First group for --linked")
    cli.add_argument(
        "--flash-reader",
        action="store_true",
        help="Expose the optional paid DeepSeek selector for explicitly public questions over stdio",
    )
    actions = cli.add_mutually_exclusive_group()
    actions.add_argument("--query")
    actions.add_argument("--open", dest="source")
    cli.add_argument("--app", type=int)
    cli.add_argument(
        "--genre", choices=("deckbuilder", "puzzle", "idle", "arcade", "tabletop", "management")
    )
    cli.add_argument("--role", choices=("developer", "rule", "player"))
    cli.add_argument("--with-context", action="store_true")
    cli.add_argument("--limit", type=int, default=8)
    options = cli.parse_args()
    groups = options.linked and any(
        v is not None for v in (options.query, options.app, options.genre, options.related_to)
    )
    if options.flash_reader and (
        not options.hybrid or groups or options.query is not None or options.source is not None
    ):
        cli.error("Use --flash-reader with --hybrid in stdio mode")
    if (
        options.clarify or options.outcomes or options.timing or options.probe or options.series
    ) and (groups or options.query is not None or options.source is not None):
        cli.error("Use playtest tools in stdio mode")
    if options.linked and (options.role or options.with_context or options.source is not None):
        cli.error("Use --linked for rule and player groups only")
    if (options.related_to is not None or options.offset) and not groups:
        cli.error("Use --related-to and --offset with a linked search")
    if groups and (not 1 <= options.limit <= 8 or not 0 <= options.offset <= 1000):
        cli.error("Use a group limit from 1 to 8 and an offset from 0 to 1000")
    if (
        (
            options.app is not None
            or options.genre
            or options.role
            or options.with_context
            or options.limit != 8
        )
        and options.query is None
        and not groups
    ):
        cli.error("Use filters with --query")
    if os.getenv("FUNATLAS_PROJECT") or os.getenv("FUNATLAS_UPDATE"):
        cli.error(
            "This profile only opens the isolated v0.5 snapshot. Use the project server for configured updates and reviews."
        )
    with ExitStack() as resources:

        @cache
        def library():
            # A client can inspect the protocol before the first evidence lookup.
            return resources.enter_context(
                closing(Released(hybrid=options.hybrid and not groups, prepared=options.prepared))
            )

        session = Session(library)
        if groups:
            from .linked import Connections, Explore

            request = Explore(
                question=options.query,
                app=options.app,
                genre=options.genre,
                key=options.related_to,
                offset=options.offset,
                limit=options.limit,
            )
            result = Connections(session.book).find(session, request)
            print(result.model_dump_json(indent=2))
        elif options.query is not None:
            result = session.search(
                Search(
                    question=options.query,
                    app=options.app,
                    role=options.role,
                    genre=options.genre,
                    limit=options.limit,
                    with_context=options.with_context,
                )
            )
            print(result.model_dump_json(indent=2))
        elif options.source is not None:
            print(session.open(Inspect(key=options.source)).model_dump_json(indent=2))
        else:
            from .server import server

            reader = None
            if options.flash_reader:
                from funatlas.flash import Flash
                from funatlas.studio.design_model import DesignModel

                from .reader import Reader

                reader = Reader(DesignModel(resources.enter_context(Flash())))
            server(
                library,
                reader,
                linked=options.linked,
                clarify=options.clarify,
                outcomes=options.outcomes,
                timing=options.timing,
                probe=options.probe,
                series=options.series,
            ).run(transport="stdio")


if __name__ == "__main__":
    main()
