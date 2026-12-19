"""Play an explicitly granted local HTML game. Write a private report and exact rerun inputs."""

from __future__ import annotations

import argparse
import json
import os
import tempfile
from base64 import b64encode
from collections.abc import Iterable
from contextlib import closing, nullcontext
from hashlib import sha256
from html import escape
from itertools import zip_longest
from pathlib import Path
from typing import Any

from funatlas.studio.revisions import DEFAULT
from scripts.studio.package import manifest

from .browser import Grant, Options
from .export import publish
from .routes import Goal
from .server import Launch, Runtime

CSS = Path(__file__).with_name("report.css")


def text(s: object) -> str:
    return escape(str(s), quote=True)


def steps(seq: Iterable[str]) -> str:
    return " → ".join(map(text, seq)) or "Start"


def table(
    cols: Iterable[str], rows: Iterable[Iterable[object]], *, focus: int | None = None
) -> str:
    headings = "".join(f'<th scope="col">{text(s)}</th>' for s in cols)
    cells = "".join(
        ('<tr class="focus">' if n == focus else "<tr>")
        + "".join(f"<td>{item}</td>" for item in r)
        + "</tr>"
        for n, r in enumerate(rows, 1)
    )
    return f'<div class="scroll"><table><thead><tr>{headings}</tr></thead><tbody>{cells}</tbody></table></div>'


def findings(observed: dict[str, Any]) -> str:
    if observed["status"] == "withdrawn":
        return f"<h2>Report withdrawn</h2><p>The run stopped on <b>{text(observed['error'])}</b>. Check the game and its adapter before drawing conclusions.</p><p>Attempted inputs &nbsp; {steps(observed.get('reproduce', []))}</p>"
    stats = (
        ("Routes", observed["verified_routes"]),
        ("Won", observed["won"]),
        ("Lost", observed["lost"]),
        ("Open branches", observed["open_branches"]),
    )
    cards = "".join(f"<div><dt>{name}</dt><dd>{v}</dd></div>" for name, v in stats)
    out = f'<dl>{cards}</dl><p class="muted">The browser played each route twice from a fresh start. Across {observed["browser_starts"]} runs it checked {observed["positions"]} distinct positions. Open branches still have untested choices or missing controls. These counts cannot predict a player’s win rate.</p>'
    if observed["issue_counts"]:
        out += "<h2>What to check first</h2>"
        counts = observed["issue_counts"]
        out += (
            "<p>"
            + " · ".join(f"<b>{n}</b> {text(k.replace('_', ' '))}" for k, n in counts.items())
            + "</p>"
        )
        out += table(
            ["After", "Check", "Item", "Expected", "Observed"],
            (
                (
                    steps(e["after"]),
                    text(e["kind"].replace("_", " ")),
                    text(e["item"]),
                    text(e["expected"]),
                    text(e["observed"]),
                )
                for e in observed["examples"]
            ),
        )
    else:
        out += '<p class="notice">No mismatch appeared in the checks run. Unmarked counters, hidden controls and other seeds may still need testing.</p>'
    loss = observed["first_loss"]
    if loss:
        out += "<h2>Where could the player still win?</h2>"
        if "move" in loss:
            n = loss["closed_endings"]
            explanation = (
                "That choice left just one ending, a loss."
                if n == 1
                else f"All {n} possible endings after that choice were losses."
            )
            out += f"<p>The last chance was move <b>{loss['move']}</b>. {explanation}</p>"
            cols = observed.get("recovery", {})
            sides = zip_longest(
                cols.get("losing_buttons", loss["actions"]),
                cols.get("winning_buttons", loss["winning_example"]),
                fillvalue="—",
            )
            rows = [(str(i), text(a), text(b)) for i, (a, b) in enumerate(sides, 1)]
            out += table(["Move", "Loss", "Win"], rows, focus=loss["move"])
            out += f'<p class="muted">{text(loss["limit"])}</p>'
        else:
            out += f"<p>Failed route &nbsp; {steps(loss['actions'])}</p>"
            out += (
                "<p>No winning sequence was available under the tested reset and action menu.</p>"
                if observed["status"] == "complete"
                else "<p>We need more runs to locate the last recoverable choice. Untried options can still change the result.</p>"
            )
    return out


def render(report: dict[str, Any]) -> str:
    """All game labels, diagnostics and possible analogies are untrusted plain text."""
    style = CSS.read_text()
    token = b64encode(sha256(style.encode()).digest()).decode("ascii")
    obs = report["observed"]
    advice = report["interpretation"]
    config = obs["protocol"]["settings"]
    body = findings(obs)
    if replay := obs.get("retest"):
        body += "<h2>What changed after the edit?</h2>"
        body += f"<p>Previous report <code>{text(replay['previous'])}</code></p>"
        body += table(
            ["Actions", "Before", "After", "Comparison"],
            (
                (steps(r["actions"]), text(r["before"]), text(r["after"]), text(r["comparison"]))
                for r in replay["routes"]
            ),
        )
        body += f'<p class="muted">{text(replay["limit"])}</p>'
    body += f"""<section><h2>One possible explanation</h2><p>{text(advice["interpretation"])}</p>
        <p>{text(advice["alternative"])}</p><h3>Try this next</h3><p>{text(advice["next_test"])}</p></section>"""
    if obs.get("next_untried"):
        body += f"<p>One untested sequence starts with <b>{steps(obs['next_untried'])}</b>.</p>"
    if report["possible_analogies"]:
        body += "<h2>Related player reports</h2><p>These describe other games. They cannot establish the cause of this result.</p>"
        for r in report["possible_analogies"]:
            body += f'<article><h3>{text(r["game"])}</h3><p>{text(r["statement"])}</p><p class="muted">{text(r["limit"])}</p><code>{text(r["key"])}</code></article>'
    if routes := obs.get("routes"):
        body += "<details><summary>All verified inputs</summary>"
        body += (
            table(
                ["Actions", "Result", "Interrupted"],
                (
                    (steps(r["actions"]), text(r["phase"]), text(r["stopped"] or "No"))
                    for r in routes
                ),
            )
            + "</details>"
        )
    body += "<h2>Run details</h2>"
    for name, key in (("Report", "report"), ("Game build", "runtime")):
        body += f"<p>{name} <code>{text(obs[key])}</code></p>"
    body += f"<p>Chromium {text(obs['protocol']['chromium'])} · {config['width']} × {config['height']} · seed {config['seed']} · at most {config['starts']} routes of {config['depth']} actions each.</p>"
    status = {
        "partial": "Partial coverage",
        "complete": "Complete for the declared actions",
        "withdrawn": "Replay unavailable",
    }[obs["status"]]
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'sha256-{token}'; base-uri 'none'; form-action 'none'">
<title>FunAtlas playtest report</title><style>{style}</style></head>
<body><main><header><b>FunAtlas</b><span>{status}</span></header>
<h1>Playtest report</h1>{body}
<footer>The browser checks inputs and visible state. Only players can describe how the game felt.</footer></main></body></html>"""


def files(report: dict[str, Any]) -> dict[str, bytes]:
    obj = {
        "index.html": render(report).encode(),
        "report.json": (
            json.dumps(report, ensure_ascii=False, allow_nan=False, indent=2) + "\n"
        ).encode(),
    }
    obj["CHECKSUMS.sha256"] = manifest(obj)
    return obj


def run(
    options: Launch,
    *,
    first: tuple[str, ...] = (),
    compare_to: str | None = None,
    goal: Goal = "coverage",
) -> dict[str, Any]:
    if not options.game or options.hosted:
        raise ValueError("Choose an offline browser grant.")
    with closing(Runtime(options)) as runtime:
        assert runtime.tester is not None
        return runtime.tester.report(runtime.active, first=first, compare_to=compare_to, goal=goal)


def example(folder: str | Path) -> Path:
    from research.companion.maker.evidence import build, load

    game = Path(folder) / "game"
    build(game, load()["slots"]["slot-2"]["phases"]["final"])
    return game


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    target = p.add_mutually_exclusive_group(required=True)
    target.add_argument("--game", type=Path)
    target.add_argument("--example", action="store_true", help="Try the recorded Honey Hop game.")
    p.add_argument("--assets", type=Path)
    p.add_argument("--project")
    p.add_argument("--root", type=Path, default=DEFAULT)
    p.add_argument("--update", type=Path)
    p.add_argument("--start", nargs="+", default=[])
    p.add_argument("--goal", choices=("coverage", "last_chance"), default="coverage")
    p.add_argument("--compare-to", help="A report ID from this project's history.")
    p.add_argument("--out", type=Path, required=True, help="A fresh, private output directory.")
    for name in Options.model_fields:
        p.add_argument("--" + name, type=int)
    args = p.parse_args()
    if args.compare_to and (args.start or args.goal != "coverage" or not args.project):
        p.error("Use --compare-to with --project and without a start or a new goal.")
    if args.assets and args.example:
        p.error("The example already has shared assets.")
    if args.out.exists() or args.out.is_symlink() or args.out.absolute() != args.out.resolve():
        p.error("Choose a fresh output directory without links or traversal.")
    os.umask(0o077)
    settings = Options.model_validate(
        {n: getattr(args, n) for n in Options.model_fields if getattr(args, n) is not None}
    )
    with tempfile.TemporaryDirectory() if args.example else nullcontext(None) as root:
        game = example(root) if root is not None else args.game
        grant = Grant(game, args.assets, settings)
        if any(args.out.resolve().is_relative_to(d.resolve()) for d in (game, args.assets) if d):
            p.error("Keep reports outside the game and asset directories.")
        opts = Launch(project=args.project, root=args.root, update=args.update, game=grant)
        try:
            doc = run(opts, first=tuple(args.start), compare_to=args.compare_to, goal=args.goal)
        except (OSError, ValueError, RuntimeError) as exc:
            p.error(str(exc))
    publish(args.out, files(doc))
    record = doc["observed"]
    print("Report", record["report"], record["status"])
    print("Open", args.out / "index.html")
    if record["status"] == "withdrawn":
        raise SystemExit(2)


if __name__ == "__main__":
    main()
