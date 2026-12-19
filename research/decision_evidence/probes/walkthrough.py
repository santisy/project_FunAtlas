"""Ask for the next playtest run over MCP, one reset at a time on recorded menus."""

from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from ..common import check, digest
from ..timing.study import NAMES, table
from .assay import replay
from .live import TOOL
from .private_server import profile, stage

EXAMPLES = {"neighbors": "11211", "spoon": "13124", "sky-5": "111121", "sky-6": "111112"}


def captions(path):
    return "".join(label.removeprefix("slot") for label in path)


def describe(out):
    result = [f"{out['extra_used']} additional runs. Status {out['status']}."]
    bound = out["bound"]
    if bound:
        n = bound["at_least_edits"]
        count = bound["failed_endings"]
        result.append(
            f"Any win must differ by move {bound['change_by']} and change at least "
            + ("one position." if n == 1 else f"{n} positions.")
        )
        result.append(
            ("The only ending" if count == 1 else f"All {count} endings")
            + f" after {captions(bound['failed_prefix'])} failed."
        )
    for title, key in (("Latest first change", "latest"), ("Fewest edits", "fewest")):
        if row := out[key]:
            stamp = "proved" if row["proven"] else "a witness only"
            result.append(f"{title} · {captions(row['path'])} · {stamp}")
    if bound and not out["latest"]:
        result.append("No win observed. Other routes are still open.")
    result.append("This is a deterministic replay of submitted actions. No player probabilities.")
    return "\n".join(result)


async def exercise(home, name, path, priority, budget, verbose=False):
    states, info = table(name)
    check(tuple(path) in states and states[tuple(path)].won is not None, "Use a complete route")

    def menu(p):
        x = states[p]
        return x.actions, x.won

    def labels(route):
        return ["slot" + v for v in route]

    runtime = home / "runtime"
    stage(runtime)
    reset = "fixed-" + info["source"][:12]
    setup = dict(
        reset=reset,
        origin="replay_reference",
        extra_runs=budget,
        goal=dict(field="won", op="eq", value=True),
    )
    async with profile(runtime, home / "client") as client:

        async def call(name, request):
            reply = await client.call_tool(name, dict(request=request))
            check(not reply.is_error and reply.structured_content, "Invalid request")
            return reply.structured_content

        brief = dict(
            project="local",
            build=reset,
            question="How could the run finish differently?",
            rules=[dict(name="goal", text="Reach a successful ending.")],
        )
        version = (await call("set_design_brief", dict(brief=brief)))["revision"]
        prefix, suffix = tuple(path), ()
        prior = None
        for i in range(budget + 1):
            actual = replay(menu, prefix, suffix)
            recording = dict(
                path=labels(actual.path),
                menus=[labels(s) for s in actual.menus],
                terminal=dict(won=actual.won),
            )
            observation = dict(
                **recording,
                reset=reset,
                control="player",
                deterministic=True,
                complete_menus=True,
                ended=True,
                artifact=digest([info["source"], recording]),
            )
            request = dict(revision=version, case="walk", priority=priority, run=observation)
            if prior:
                request.update(previous=prior)
            else:
                request.update(setup=setup)
            answer = await call(TOOL, request)
            check(
                answer["extra_used"] == i and answer["remaining"] == budget - i, "Incorrect budget"
            )
            if verbose:
                print(i, "".join(actual.path), "win" if actual.won else "loss", answer["status"])
            next_run = answer["next_run"]
            if not next_run:
                return answer
            prior = answer["receipt"]
            prefix = tuple(captions(next_run["prefix"]))
            suffix = tuple(captions(next_run["try_suffix"]))
    raise ValueError("Exceeded budget")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--game", choices=NAMES, default="neighbors")
    cli.add_argument("--path", help="Starting buttons, one-based")
    cli.add_argument("--priority", choices=("latest", "fewest"), default="fewest")
    cli.add_argument("--budget", type=int, default=16, help="How many extra runs may be used")
    cli.add_argument("--json", action="store_true")
    opts = cli.parse_args()
    if not 0 <= opts.budget <= 2047:
        cli.error("Supply a budget between 0 and 2047")
    path = EXAMPLES[opts.game] if opts.path is None else opts.path
    with TemporaryDirectory() as tmp:
        try:
            reply = asyncio.run(
                exercise(Path(tmp), opts.game, path, opts.priority, opts.budget, not opts.json)
            )
        except ValueError as exc:
            cli.error(str(exc))
    print(json.dumps(reply, indent=2) if opts.json else describe(reply))


if __name__ == "__main__":
    main()
