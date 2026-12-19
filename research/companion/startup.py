"""Time the same first local question on two release paths. No provider or project access."""

from __future__ import annotations

import argparse
import json
import statistics
import subprocess
import sys
import time
from contextlib import closing
from pathlib import Path

HERE = Path(__file__).parent


def trial(recheck: bool):
    t = time.perf_counter()
    from scripts.companion.knowledge import load, rebuild
    from scripts.companion.search import Scope, Search
    from scripts.companion.server import Launch
    from scripts.companion.session import Ask, Conversation

    if Launch().hosted:
        raise ValueError("Expected the key-free configuration.")
    i = time.perf_counter()
    with closing(Search(rebuild() if recheck else load())) as search:
        s = Conversation(search)
        q = Ask(
            question="How can I preserve discovery while making hints useful?",
            search_terms="hints reveal solution puzzle",
            scope=Scope(genre="puzzle", role="player"),
        )
        a = time.perf_counter()
        r = s.consult(q)
        b = time.perf_counter()
        keys = tuple(row["key"] for row in r["references"])
        assert len(search.public) == 18422 and len(search.model_rows(keys)) == 4
        c = time.perf_counter()
        for _ in range(9):
            s.consult(q)
        d = time.perf_counter()
        return dict(
            path="recheck" if recheck else "pinned",
            keys=keys,
            edition=r["edition"],
            **{
                k: round(v * 1000, 2)
                for k, v in dict(
                    imports=i - t,
                    load=a - i,
                    search=b - a,
                    first=b - t,
                    screen=c - b,
                    warm=(d - c) / 9,
                ).items()
            },
        )


def run():
    rows = []
    for i in range(5):
        for mode in ("recheck", "pinned") if i % 2 == 0 else ("pinned", "recheck"):
            args = [sys.executable, "-m", "research.companion.startup", "--trial", mode]
            rows.append(json.loads(subprocess.check_output(args)))
            print(i + 1, mode, rows[-1]["first"], rows[-1]["screen"], flush=True)
    if len({(tuple(r["keys"]), r["edition"]) for r in rows}) != 1:
        raise ValueError("First question or release changed.")
    return dict(
        unit="milliseconds",
        median={
            mode: {
                k: statistics.median(r[k] for r in rows if r["path"] == mode)
                for k in ("imports", "load", "search", "first", "screen", "warm")
            }
            for mode in ("recheck", "pinned")
        },
        rows=rows,
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--trial", choices=["pinned", "recheck"])
    p.add_argument("--out", type=Path)
    args = p.parse_args()
    if args.trial:
        print(json.dumps(trial(args.trial == "recheck")))
        return
    result = run()
    if args.out:
        with args.out.open("x") as f:
            json.dump(result, f, indent=2)
            f.write("\n")
    print(result["median"])


if __name__ == "__main__":
    main()
