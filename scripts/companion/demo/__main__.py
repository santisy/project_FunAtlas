"""Play the two Honey Hop games or inspect local ballots. Requires no credentials."""

from __future__ import annotations

import argparse
import contextlib
import json
from pathlib import Path

from .build import render
from .host import HOST, Box, Local


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    mode = p.add_mutually_exclusive_group()
    mode.add_argument(
        "--out", type=Path, help="Create a self-contained HTML file with device-only votes."
    )
    mode.add_argument(
        "--votes", action="store_true", help="Print received votes as JSON Lines in this terminal."
    )
    mode.add_argument(
        "--port", type=int, default=8867, help="Loopback port for the game (default 8867)."
    )
    args = p.parse_args()
    if args.out:
        args.out.parent.mkdir(exist_ok=True, parents=True)
        with args.out.open("xb") as out:
            out.write(render().html)
        print(args.out)
        return
    if args.votes:
        for vote in Box().entries():
            print(json.dumps(vote))
        return
    if not 0 <= args.port <= 65535:
        p.error("Expected a port between 0 and 65535.")
    with Local(render(online=True), Box(), args.port) as session:
        print(f"Play Honey Hop at http://{HOST}:{session.server_port}/", flush=True)
        with contextlib.suppress(KeyboardInterrupt):
            session.serve_forever()


if __name__ == "__main__":
    main()
