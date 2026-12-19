"""Connect one local game maker to FunAtlas using MCP over stdio."""

import argparse
import os
from contextlib import closing
from pathlib import Path

from funatlas.studio.revisions import DEFAULT

from .server import Launch, Runtime, server


def main():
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
    args = p.parse_args()
    os.umask(0o077)
    with closing(Runtime(Launch(**vars(args)))) as runtime:
        server(runtime).run(transport="stdio")


if __name__ == "__main__":
    main()
