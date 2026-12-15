"""Independent checks for the one-round pair. The live inbox is never opened."""

import argparse
import json
import shutil
import subprocess
import tempfile
from pathlib import Path

from .arena_preview import sandbox
from .arena_qa import tests
from .arena_site import FILES, read, sha
from .diner_probe import probe
from .diner_run import INPUT
from .game_player import grant
from .host import verify
from .isolation import inside
from .last_chance import analyze

SIZES = {(1366, 710), (390, 790), (320, 585), (844, 340)}


def short_game(tree):
    """The fixed, public opening must end in one round for every possible sequence."""
    options = tree["options"]
    endings = tree["lengths"]
    total = tree["won"] + tree["lost"]
    verify(
        tree["seed"] == 733
        and tree["won"] > 0
        and tree["lost"] > 0
        and set(endings) <= {"4", "5", "6"}
        and all(v > 0 for v in endings.values())
        and sum(endings.values()) == total
        and tree["nodes"] > total
        and 3 <= len({o["id"] for o in options}) == len(options) <= 5
        and all(sum(o[key] for o in options) == tree[key] for key in ("won", "lost")),
        "Invalid single-round search",
    )
    for option in options:
        witness = option["solution"]
        verify(
            option["won"] > 0
            and option["lost"] >= 0
            and witness["seed"] == tree["seed"]
            and 4 <= len(witness["path"]) <= 6
            and witness["path"][0] == option["id"],
            "No winning continuation for an opening",
        )


def checked(folder, game, first, last):
    test = read(folder / "verification.json")
    verify(
        test["files"] == {k: sha((game / k).read_bytes()) for k in FILES}
        and test["files"]["index.html"] == last,
        "Stale browser tests",
    )
    screens = test["viewports"]
    verify(
        not test["errors"]
        and test["node_exit"] == 0
        and len(screens) >= 9
        and {(v["width"], v["height"]) for v in screens} >= SIZES
        and all(
            v["overflowX"] <= 2
            and v["overflowY"] <= 2
            and not v["brokenImages"]
            and 3 <= len(v["controls"]) <= 5
            and all(c["inView"] and c["topmost"] for c in v["controls"])
            for v in screens
        ),
        "Unreachable card or browser error",
    )
    walks = test["walks"]
    verify(
        walks["seeds"] >= 128
        and 4 <= walks["longest"] <= 6
        and set(walks["phases"]) <= {"play", "won", "lost"}
        and walks["transitions"] + walks["seeds"] == walks["invalidChecks"],
        "Unexpected phase or incomplete walk",
    )
    required = {(i, o) for i in ["mouse", "touch", "keyboard"] for o in ["win", "loss"]}
    routes = test["routes"]
    verify(
        len(routes) == len(required)
        and {
            (r["input"], r["outcome"])
            for r in routes
            if r["seed"] == 733 and 4 <= r["actions"] <= 6
        }
        == required
        and all(
            len({r["trace_sha256"] for r in routes if r["outcome"] == outcome}) == 1
            for outcome in ["win", "loss"]
        ),
        "Input paths disagree",
    )
    record = read(folder / "witnesses.json")
    tree = record["tree"]
    short_game(tree)
    proof = record["replayed"]
    seeds = record["witnesses"]
    check_sizes = {(w, h, o["id"]) for w, h in SIZES for o in tree["options"]}
    verify(
        record["sha256"] == last
        and proof["openings"]["wins"] == len(tree["options"])
        and len({w["seed"] for w in seeds}) == len(seeds) == proof["seeds"]["wins"] >= 128
        and all(4 <= len(w["path"]) <= 6 for w in seeds)
        and sum(len(w["path"]) for w in seeds) == proof["seeds"]["actions"]
        and {
            (s["width"], s["height"], s["opening"])
            for s in record["scenarios"]
            if 4 <= s["states"] <= 6 and s["controls"] >= 3 * s["states"]
        }
        == check_sizes,
        "Incomplete browser replays",
    )
    probe = read(folder / "probe.json")
    verify(
        probe["draft"] == first
        and probe["final"] == last
        and probe["seed"] == 733
        and probe["before"] != probe["after"]
        and probe["description"]
        and len(probe["path"]) < 6,
        "Missing before-and-after observation",
    )
    return dict(
        routes=routes,
        walks=walks,
        controls=record["scenarios"],
        probe=probe,
        witnesses=proof,
        options=tree["options"],
        tree={k: v for k, v in tree.items() if k != "options"},
    )


def run(slot: Path, out: Path, *, plan=None):
    out = out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    if plan:
        probe(slot, out, short=plan)
    final = slot / "final"
    with tempfile.TemporaryDirectory() as tmp:
        game = Path(tmp) / "game"
        grant(final / "game", game, INPUT / "assets")
        try:
            result = inside(
                sandbox(game, Path(__file__).with_name("quick_paths.cjs"), out),
                "node",
                "/qa/check.cjs",
                json.dumps(plan["path"] if plan else None),
                timeout=150,
            )
        except subprocess.CalledProcessError as err:
            print(err.stderr[-1800:], flush=True)
            raise
        print(result.stdout, flush=True)
        short_game(read(out / "witnesses.json")["tree"])
        if (final / "player/report.json").exists():
            report = read(final / "player/report.json")
            if report["outcome"] == "lost":
                other = analyze(game, report, 5000, "createKitchen")
                verify(other["status"] == "found", "No recovery example")
                (out / "alternative.json").write_text(json.dumps(other, indent=2) + "\n")
        for name in ("paths.json", "verify.cjs"):
            shutil.copyfile(final / "game" / name, game / name)
        tests(game, out, 128, single=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--slot", type=Path, required=True)
    cli.add_argument("--out", type=Path, required=True)
    cli.add_argument("--plan", type=Path, help="Saved before-and-after decision recipe")
    args = cli.parse_args()
    run(args.slot, args.out, plan=read(args.plan) if args.plan else None)
