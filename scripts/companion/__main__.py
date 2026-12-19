"""Connect one local game maker to FunAtlas using MCP over stdio."""

import argparse
import os
from contextlib import closing
from pathlib import Path

from funatlas.studio.revisions import DEFAULT

from .browser import Grant, Options
from .server import Launch, Runtime, server


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--update", type=Path, help="Select an approved release delta.")
    p.add_argument("--vectors", type=Path, help="Enable a prebuilt local E5 index.")
    p.add_argument(
        "--project", help="Retain private brief, decisions and observations for this slug."
    )
    p.add_argument(
        "--root", type=Path, default=DEFAULT, help="Private operator-owned project directory."
    )
    p.add_argument(
        "--hosted",
        action="store_true",
        help="Permit explicit metered public questions to DeepSeek Flash.",
    )
    p.add_argument("--game", type=Path, help="Grant one local game folder for offline clicks.")
    p.add_argument("--assets", type=Path, help="Add a shared assets folder to the granted build.")
    for name in Options.model_fields:
        p.add_argument("--" + name, type=int)
    args = vars(p.parse_args())
    game = args.pop("game")
    assets = args.pop("assets")
    settings = {name: args.pop(name) for name in Options.model_fields}
    settings = {k: v for k, v in settings.items() if v is not None}
    if (settings or assets) and not game:
        p.error("Browser options require an explicit --game folder.")
    if game:
        args["game"] = Grant(game, assets, Options.model_validate(settings))
    os.umask(0o077)
    with closing(Runtime(Launch(**args))) as runtime:
        server(runtime).run(transport="stdio")


if __name__ == "__main__":
    main()
