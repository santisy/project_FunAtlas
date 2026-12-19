"""Operator-only actions. The stdio agent cannot approve its own challenges or install new data."""

from __future__ import annotations

import argparse
import json
import os
from contextlib import ExitStack
from pathlib import Path

from funatlas.flash import Flash
from funatlas.studio import revisions, snapshot, updates
from funatlas.studio.design_model import DesignModel
from scripts.studio import refresh

from .journal import Binding
from .knowledge import Knowledge, load


def project(k: Knowledge, name: str, root: Path = revisions.DEFAULT) -> revisions.Project:
    # Reviewing a source must never activate a build or change a project's brief.
    return revisions.Project(Binding(k.revision, k.pack), name, root)


def _review(p: argparse.ArgumentParser) -> None:
    p.add_argument("--project", required=True)
    p.add_argument("--root", type=Path, default=revisions.DEFAULT)


def _stage(p: argparse.ArgumentParser) -> None:
    p.add_argument("--private", required=True, type=Path)


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--update", type=Path, help="Select a previously approved child edition.")
    actions = p.add_subparsers(dest="action", required=True)
    q = actions.add_parser("reviews", help="Read the private source review queue.")
    _review(q)
    q.add_argument("--history", action="store_true")
    d = actions.add_parser("review", help="Act on an exact, current feedback receipt.")
    _review(d)
    d.add_argument("id")
    d.add_argument("step", type=int)
    d.add_argument("decision", choices=["attach", "exclude", "dismiss", "withdraw"])
    d.add_argument(
        "--share",
        action="store_true",
        help="Show an attached project note to this project's MCP client.",
    )
    actions.add_parser("status", help="Inspect an edition without activating it.")
    c = actions.add_parser("capture", help="Collect a small Steam sample for review.")
    _stage(c)
    c.add_argument("--live", action="store_true", required=True)
    c.add_argument("--apps", nargs="+", type=int, required=True)
    c.add_argument("--through", type=int)
    c.add_argument("--pause", type=float, default=1.0)
    s = actions.add_parser("stage", help="Stage an inactive update and print its digest.")
    _stage(s)
    s.add_argument(
        "--live", action="store_true", help="Allow metered Flash extraction on uncached records."
    )
    s.add_argument("--exclude", nargs="+")
    a = actions.add_parser(
        "approve", help="Replay a proposal locally and install the reviewed bytes."
    )
    _stage(a)
    a.add_argument("--expected", required=True)
    a.add_argument("--directory", required=True, type=Path)
    return p


def main() -> None:
    p = parser()
    args = p.parse_args()
    os.umask(0o077)
    if args.action in {"review", "reviews", "status"}:
        k = load(args.update)
        if args.action == "status":
            print(json.dumps(k.summary(), indent=2))
            return
        store = project(k, args.project, args.root)
        if args.action == "review":
            print(
                store.decide(args.id, args.step, args.decision, share=args.share).model_dump_json()
            )
        else:
            for row in store.entries(history=args.history):
                print(row.model_dump_json(exclude_none=True))
        return
    folder = args.private
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    if (
        folder.absolute() != folder.resolve()
        or folder.stat().st_mode & 0o077
        or folder.stat().st_uid != os.getuid()
    ):
        p.error("Use an owner-only staging directory without symlinks.")
    state = updates.load(snapshot.load().pack, args.update)
    if args.action == "capture":
        refresh.capture(state, folder, args.apps, args.through, args.pause)
    elif args.action == "stage":
        with ExitStack() as resources:
            model = DesignModel(resources.enter_context(Flash())) if args.live else None
            refresh.stage(state, folder, model, exclude=args.exclude)
    else:
        refresh.authorize(state, folder, args.directory, args.expected)


if __name__ == "__main__":
    main()
