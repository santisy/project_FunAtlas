"""Ask a fresh local MCP process about an observed button sequence. No model or network."""

from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from ..common import check, digest
from .acceptance import TOOL, profile
from .capture import VARIANTS
from .inputs import PARTS, buttons, keys, setup, submit
from .study import NAMES, table

EXAMPLES = {"neighbors": "22111", "spoon": "22111", "sky-5": "112111", "sky-6": "111111"}


async def ask(folder, game, path, horizon):
    async with profile(folder) as client:

        async def call(name, **args):
            result = await client.call_tool(name, args)
            check(not result.is_error and result.structured_content, f"Failed call to {name}")
            return result.structured_content

        brief = await call("set_design_brief", request=dict(brief=setup(game)))
        revision = brief["revision"]
        tree = submit(game, revision)
        terminal = {
            tuple(x["path"]): x["state"]["won"] for x in tree["positions"] if not x["actions"]
        }
        sequence = tuple(keys(path))
        check(sequence in terminal, "Choose a complete observed route for this build")
        saved = await call("analyze_decision_paths", tree=tree)
        args = dict(
            tree=saved["receipt"],
            revision=revision,
            path=list(sequence),
            horizon=horizon,
            control="player",
            requirements=PARTS if game in VARIANTS else [],
        )
        report = await call(TOOL, attempt=args)
        check(report["attempt"] == args and report["artifact"] == tree["artifact"], "Wrong input")
        content = {k: v for k, v in report.items() if k not in ("guidance", "receipt")}
        check(digest(["timing-v1", content]) == report["receipt"], "Report digest changed")
        expected = "success" if terminal[sequence] else "last_chance"
        check(report["status"] == expected, "Unexpected diagnosis")
        if expected == "last_chance":
            witness = tuple(report["winning_example"])
            check(terminal[witness], "Winning example was not observed")
            confirmed = await call(TOOL, attempt=dict(args, path=list(witness)))
            check(confirmed["status"] == "success", "Confirmation failed")
        return report


def describe(game, report):
    def display(actions):
        return "".join(buttons(actions))

    path = display(report["attempt"]["path"])
    text = [
        f"{game} · recorded run {path}",
        "The goal is to " + setup(game)["rules"][0]["text"].lower(),
    ]
    if report["status"] == "success":
        text.append("The observed run succeeds.")
    else:
        progress = report["progress"]
        step = report["move"]
        text.append(f"The last chance was before pressing {path[step - 1]} on move {step}.")
        text.append(
            f"After {display(report['failed_prefix'])}, wins among all remaining endings = 0 of {report['closed_endings']}."
        )
        text.append(
            "A win remains possible with "
            + " or ".join("button " + b for b in buttons(report["possible_moves"]))
            + "."
        )
        suffix = buttons(report["same_suffix_moves"])
        if suffix:
            text.append(
                "One change is enough. Try " + path[: step - 1] + suffix[0] + path[step:] + "."
            )
        else:
            text.append("At least one later button must also change.")
        text.append("The confirmed winning example is " + display(report["winning_example"]) + ".")
        depth = report["attempt"]["horizon"]
        duration = "one input" if depth == 1 else f"{depth} inputs"
        scores = [
            f"button {k[-1]} gives {m['value']} {m['unit']}"
            for k, m in sorted(progress["scores"].items())
        ]
        text.append(f"Best progress after {duration} or at an earlier ending, by initial button")
        text.extend("  " + row for row in scores)
        if progress["status"] == "all_leaders_close":
            text.append("Every highest-scoring button rules out a win.")
        if progress["status"] == "mixed_leaders":
            text.append("The leading score ties a possible win with a guaranteed loss.")
        limits = report["requirements"]
        if limits:
            check(limits["status"] == "verified_on_tree", "Unverified order requirements")
            for conflict in limits["conflicts"]:
                names = [s.title() for s in conflict["requirements"]]
                if len(names) == 1:
                    text.append(names[0] + " can no longer finish.")
                else:
                    text.append(
                        "Each order can still be filled separately but no ending fills both."
                    )
                    for idx in conflict["without"].values():
                        example = limits["examples"][idx]
                        who = example["satisfied"][0]
                        text.append(
                            f"  {display(example['path'])} fills only {who.title()}’s order."
                        )
    text.append("Fixed controls only. No player preference or probability was measured.")
    text.append("Report SHA-256 " + report["receipt"])
    return "\n".join(text)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--game", choices=NAMES, default="neighbors")
    cli.add_argument("--path", help="One-based button numbers in order, for example 22111")
    cli.add_argument("--horizon", type=int, default=1, metavar="1..24")
    cli.add_argument("--json", action="store_true", help="Print the complete structured response")
    options = cli.parse_args()
    path = options.path if options.path is not None else EXAMPLES[options.game]
    if not 1 <= options.horizon <= 24 or not 1 <= len(path) <= 24 or set(path) - set("1234"):
        cli.error("Use one to 24 buttons from 1 through 4 and a horizon from 1 through 24")
    run = table(options.game)[0].get(tuple(path))
    if not run or run.won is None:
        cli.error("Choose a complete observed route for this build")
    with TemporaryDirectory() as home:
        try:
            result = asyncio.run(ask(Path(home), options.game, path, options.horizon))
        except ValueError as exc:
            cli.error(str(exc))
    print(json.dumps(result, indent=2) if options.json else describe(options.game, result))


if __name__ == "__main__":
    main()
