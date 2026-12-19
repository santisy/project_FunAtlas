"""Use ordinary game controls in a network-disabled browser on a selected discrepancy."""

from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from ..common import check, read, save
from ..probes.live import game, receive
from .pivot import DEMOS, OUTPUT, PLAN, RULES, TARGET, compute, paths, positions


async def observe(folder, mechanic):
    process = await game(folder, mechanic)
    try:
        header = await receive(process)
        check(header["mechanic"] == mechanic, "Wrong game rule")
        plays = []
        for path in paths():
            req = dict(prefix=list(positions(path)), try_suffix=[])
            process.stdin.write(json.dumps(req).encode() + b"\n")
            await process.stdin.drain()
            plays.append(await receive(process))
        return dict(header=header, plays=plays)
    finally:
        process.stdin.close()
        try:
            code = await asyncio.wait_for(process.wait(), timeout=15)
        except TimeoutError:
            process.kill()
            await process.wait()
            raise
        check(code == 0, "Browser failure")


async def main():
    with TemporaryDirectory() as temp:
        data = [await observe(Path(temp), k) for k in RULES]
    return dict(plan=PLAN, variants=data)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--record", action="store_true")
    args = ap.parse_args()
    data = asyncio.run(main())
    proofs = compute(data, read(OUTPUT))
    if args.record:
        save(TARGET, data)
    check(read(TARGET) == data, "Browser runs changed")
    for k, answers in proofs.items():
        for priority, answer in answers.items():
            output = DEMOS / f"{k}-{priority}.json"
            if args.record:
                save(output, answer)
            check(read(output) == answer, "Changed proof")
            print(k, priority, answer["value"], len(answer["records"]))
    print("Verified", len(paths()) * len(proofs), "browser plays")
