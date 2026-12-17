"""Compare both text paths and read every mechanism page through the current, unmetered gateway."""

import asyncio

from mcp import Client

from funatlas.studio import gateway, mechanism_library

from . import confirmation, page_lint
from .agent_cases import call
from .bench import ROOT, lookups, read, temporary
from .grades import require
from .prompt_seal import read_verified
from .vectors import original


async def current(lib, prompts, reference):
    count = 0
    async with Client(gateway.server(lib, None)) as client:
        status = await call(client, "dataset_status")
        require(
            status["retrieval"] == "text" and not status["mechanism_pages"], "Unexpected service"
        )
        tools = {t.name for t in (await client.list_tools()).tools}
        require(not {"prepare_evidence", "browse_mechanisms"} & tools, "Unexpected opt-in")
        for q, t in prompts.items():
            filters = dict(query=t["question"], channel="players", genre=t["genre"], limit=8)
            records = await call(client, "find_examples", filters=filters)
            keys = [i["key"] for i in records["results"]]
            require(
                keys == reference[q]["keys"] and records["edition"] == lib.edition, "Different list"
            )
            if keys:
                info = await call(client, "inspect_evidence", **records["inspect_evidence"])
                for key, row in zip(keys, info["records"], strict=True):
                    require(
                        row["key"] == key
                        and row["statement"] == lib.pack.notes[key].statement
                        and row["genre"] == t["genre"]
                        and row["source"] in {"review", "discussion"},
                        "Changed source",
                    )
                    count += 1
    print("Current MCP", len(prompts), "requests and", count, "inspected records")


async def run():
    confirmation.verify()
    prompts = read_verified()
    lists = read(confirmation.OUT / "lists.json")
    controls = read(confirmation.OUT / "controls.json")
    with temporary() as lib:
        for arm, target in (("published", original(lib)), ("candidate", lib)):
            found = await confirmation.run(target, prompts)
            for group, (live, stored) in enumerate(
                [(found, lists[arm]), (lookups(target), controls[arm])]
            ):
                require(
                    set(live) == set(stored)
                    and all(live[q]["keys"] == stored[q]["keys"] for q in live),
                    "Changed text results",
                )
                print(arm, ["independent", "controls and development"][group], len(live))
        await current(lib, prompts, lists["candidate"])
        path = ROOT / "pages/research-shelf.json"
        shelf = mechanism_library.load(lib.pack, path)
        checked = await page_lint.verify(lib, path, shelf)
        require(checked == read(ROOT / "pages/inspection.json"), "Different page inspection")
        print("Optional MCP", checked)


if __name__ == "__main__":
    asyncio.run(run())
