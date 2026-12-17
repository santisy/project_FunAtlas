"""Keep the pre-strategy replay intact and verify the only changed field in the new receipts."""

import asyncio
from hashlib import sha256

from funatlas.studio.engine import encode
from research.maker_workflows.engine.confirm_hosted import EDITION

from .cohort import immutable, read, require
from .controls import BASE, cases, questions
from .recorded import run


def main(*, replay=True):
    tasks = questions(cases())
    new = BASE / "with-strategy"
    for path in ("answers.json", "windows.json", "selector.json", "inference.json"):
        immutable(new / path, read(BASE / path))
    if replay:
        asyncio.run(run(new, tasks))
    old = read(BASE / "mcp.json")
    latest = read(new / "mcp.json")
    actual = read(BASE / "windows.json")["E"]
    for q, t in tasks.items():

        def identifier(extra, t=t, q=q):
            data = dict(
                query=t["question"],
                genre=t["genre"],
                app=None,
                channel="players",
                mode="auto",
                **extra,
            )
            return sha256(encode([EDITION, None, [], data, actual[q]]).encode()).hexdigest()

        require(old[q]["identity"] == identifier({}), "Unexpected first identity")
        require(
            latest[q]["identity"] == identifier({"strategy": "explore"}),
            "Unexpected second identity",
        )
        require(
            {**old[q], "identity": latest[q]["identity"]} == latest[q], "Changed provider receipts"
        )
    print("Reconciled", len(tasks), "identity changes from adding the default strategy field")


if __name__ == "__main__":
    main()
