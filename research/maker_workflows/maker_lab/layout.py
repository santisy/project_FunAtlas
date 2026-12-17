"""Build matched full-information handoffs. Neither future rules nor the stress set appear early."""

from __future__ import annotations

from pathlib import Path
from tempfile import TemporaryDirectory

from research.maker_workflows.architecture.common import check, digest, read, save
from research.maker_workflows.architecture.envelopes import issue
from research.maker_workflows.architecture.requests import opaque
from research.maker_workflows.architecture.roles import ordered

from .briefs import FIELDS, brief
from .games import GENRES, TURNS, board
from .play import card

BLOCKS = 24
ARMS = "URKB"
BOTH = "B"
NUMBERS = "KB"
SOURCES = "RB"


def stimuli(seed, block):
    cases = ordered(seed, ["order", block], GENRES)
    groups = {opaque(seed, "subject", block, g): g for g in cases}
    presentations = []
    for version in TURNS:
        presentations.append(
            [card(board(seed, genre, block), version, key) for key, genre in groups.items()]
        )
    return groups, presentations


async def snapshots(seed, blocks, path):
    from research.maker_workflows.interaction.list_check import process

    from .access import identity, numbers

    with TemporaryDirectory(prefix="maker-analysis-") as temp:
        async with process(Path(temp), "hybrid") as client:
            await identity(client)
            for block in blocks:
                _, stages = stimuli(seed, block)
                reply = []
                for rows in stages:
                    data = {}
                    for row in rows:
                        facts, proof = await numbers(client, row)
                        data[row["id"]] = dict(row=digest(row), values=facts, calls=proof)
                    reply.append(data)
                save(path / f"{block}.json", reply)
                print("Compiled block", block + 1, digest(reply), flush=True)


def one_client(seed, block, arm, groups, presentations, analysis, home):
    passes = []
    check(arm in ARMS and len(arm) == 1, "Invalid condition")
    label = [seed, block, arm]
    for ver, rows in enumerate(presentations):
        instructions = brief(ver, arm in NUMBERS, arm in SOURCES)
        ticket = issue([label, ver, "maker"], rows, instructions, FIELDS)
        tool = None
        if arm in NUMBERS:
            check(
                all(digest(row) == analysis[ver][row["id"]]["row"] for row in rows),
                "Wrong calculation base",
            )
            facts = [dict(id=x["id"], facts=analysis[ver][x["id"]]["values"]) for x in rows]
            tool = issue([label, ver, "analysis"], facts, "Local calculations, same cases.", [])
        passes.append(dict(writer=ticket, rows=groups, calculation=tool, search=arm in SOURCES))
    workspace = dict(passes=passes)
    client = digest(workspace)[:16]
    save(home / "clients" / client / "scope.json", workspace)
    return client


def schedule(seed, blocks, home):
    roster = {}
    for block in blocks:
        groups, presentations = stimuli(seed, block)
        prepared = read(home / "tables" / f"{block}.json")
        for j, arm in enumerate(ordered(seed, ["assign", block], ARMS)):
            client = one_client(seed, block, arm, groups, presentations, prepared, home)
            check(client not in roster, "Ticket collision")
            roster[client] = dict(group=block, position=j, arm=arm)
    save(home / "projects.json", roster)
    # Preserve randomized issue positions. Per-block packets must not share a context.
    sequence = sorted(roster, key=lambda key: (roster[key]["group"], roster[key]["position"]))
    save(home / "sequence.json", sequence)
    print("Two-pass workspaces", len(roster), digest(roster))
    return sequence
