"""Verify saved A/A, Codex transport and offline viewer records. Optionally repeat the game checks."""

import argparse
import json
import tempfile
from hashlib import sha256
from pathlib import Path

from funatlas.encoder_assets import MODEL_REV
from funatlas.studio.indexing import edition_id
from funatlas.studio.mcp import TOOLS
from funatlas.studio.pack import load

from .arms import BRIEF, initial_input
from .audit import require
from .host import ALLOWED, THREAD, digest
from .isolation import FIXTURE, materialize
from .play import SEEDS, run_one, run_pair, suite
from .portable import atlas, tidepost
from .release import RESULTS
from .viewer import SUITE

HIDDEN = "\n#cards { display: none !important; }\n"


def file_hash(path):
    return sha256(path.read_bytes()).hexdigest()


def host_audit(record):
    pack = load()
    shared = record["common"]
    with tempfile.TemporaryDirectory() as tmp:
        actual = materialize(FIXTURE, Path(tmp) / "game")
    frames, images = initial_input(FIXTURE)
    require(actual == shared["files"] and images == shared["references"], "Game or image drift")
    require(
        shared["prompt_sha256"] == file_hash(BRIEF)
        and shared["prepared_input_sha256"] == digest(frames),
        "Brief changed",
    )
    require(
        shared["host"]["thread_request_sha256"] == digest(THREAD), "Thread probe settings changed"
    )
    require(
        shared["host"]["prior_turns"] == shared["host"]["prior_threads"] == 0
        and shared["host"]["ephemeral"],
        "Context leakage",
    )
    require(
        shared["probe"]["blocked"] and shared["probe"]["interfaces"] == ["lo"],
        "Unexpected exposure",
    )
    require(
        record["prepared_input_equal"] and record["model_turns"] == record["game_patches"] == 0,
        "Transport scope changed",
    )
    control, treatment = record["control"], record["treatment"]
    require(not control["servers"] and not control["tools"], "Control has an MCP connection")
    require(
        treatment["servers"] == ["funatlas"] and set(treatment["tools"]) == TOOLS, "Wrong treatment"
    )
    require(treatment["edition"] == edition_id(pack, MODEL_REV), "Wrong dataset or encoder")
    for arm in [control, treatment]:
        require(
            set(arm["requests"]) <= ALLOWED and "turn/start" not in arm["requests"],
            "Inference in transport run",
        )
    require(
        {c["tool"] for c in treatment["calls"]} == TOOLS
        and len(treatment["calls"]) == treatment["requests"].count("mcpServer/tool/call"),
        "Missing call",
    )
    return actual


def game_audit(directory, files):
    status = {}
    reports = {}
    locked = suite()
    for name in ["A", "B", "hidden", "portable"]:
        target = directory / name
        run = json.loads((target / "status.json").read_bytes())
        report = json.loads((target / "report.json").read_bytes())
        require(
            run["suite"] == locked and run["trials"] == SEEDS and run["unchanged_tests"],
            "Changed rules or suite",
        )
        require(
            run["receipt"] == file_hash(target / "report.json")
            and run["browser"] == report["passed"],
            "Result hash mismatch",
        )
        require(
            report["gpu"]["gpu_compositing"] == "disabled_software"
            and report["gpu"]["rasterization"] == "disabled_software",
            "Expected software",
        )
        require(run["engine"] and run["passed"] == (name != "hidden"), "Unexpected outcome")
        if name in {"A", "B"}:
            require(run["manifest"] == files, "Starter drift")
        if name == "portable":
            index = next(item for item in run["manifest"] if item["path"] == "index.html")
            require(
                index["sha256"] == sha256(tidepost().encode()).hexdigest(), "Single file changed"
            )
        if name == "hidden":
            altered = next(item for item in run["manifest"] if item["path"] == "harbor.css")
            mutation = (FIXTURE / "harbor.css").read_text() + HIDDEN
            require(altered["sha256"] == sha256(mutation.encode()).hexdigest(), "Mutation drift")
            require(
                len([r for r in report["failures"] if "Clipped or hidden card" in r["reason"]])
                == 5,
                "Hidden hand went unnoticed",
            )
        status[name] = run
        reports[name] = report
    pair = json.loads((directory / "pair.json").read_bytes())
    require(
        pair["technical_gate"] == "clear"
        and pair["passed"] == [True, True]
        and pair["suite"] == locked,
        "Missing pair receipt",
    )
    require(
        status["A"] == status["B"] and reports["A"] == reports["B"] == reports["portable"],
        "A/A or portable differences",
    )
    events = reports["A"]["cases"]
    require(
        len(events) == 5
        and all(
            c["journey"]["completed"]
            and c["journey"]["rewards"] == 2
            and c["journey"]["disabledSeen"]
            and not c["issues"]
            for c in events
        ),
        "Missing UI coverage",
    )
    refs = {k: v for c in events for k, v in c.get("screenshots", {}).items()}
    for name in ["phone", "desktop"]:
        require(file_hash(FIXTURE / f"style-{name}.png") == refs[name], "Reference image mismatch")
    return {
        "suite": locked,
        "technical_gate": pair["technical_gate"],
        "seeds_per_build": SEEDS,
        "actions_per_build": sum(len(c["trace"]) for c in events),
        "browser_profiles": len(events),
        "hidden_rejected": True,
    }


def repeat(output):
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        hidden = root / "hidden"
        files = materialize(FIXTURE, hidden)
        with (hidden / "harbor.css").open("a") as f:
            f.write(HIDDEN)
        single = root / "portable"
        materialize(FIXTURE, single)
        (single / "index.html").write_text(tidepost())
        for path in ("harbor.css", "harbor.js", "coast.svg"):
            (single / path).unlink()
        run_pair(FIXTURE, FIXTURE, output)
        run_one(hidden, output / "hidden")
        run_one(single, output / "portable")
        return game_audit(output, files)


def saved():
    host = json.loads((RESULTS / "codex.json").read_bytes())
    files = host_audit(host)
    games = game_audit(RESULTS / "play", files)
    viewer = json.loads((RESULTS / "viewer.json").read_bytes())
    require(
        viewer["passed"]
        and len(viewer["cases"]) == 5
        and not viewer["failures"]
        and all(
            not c["issues"] and c["external_requests"] == 0 and c["passed"] for c in viewer["cases"]
        ),
        "Viewer QA",
    )
    require(
        viewer["asset_sha256"] == sha256(atlas().encode()).hexdigest()
        and viewer["suite_sha256"] == file_hash(SUITE),
        "Viewer changed",
    )
    return {
        **games,
        "viewer_actions": sum(r["actions"] for r in viewer["cases"]),
        "mcp_calls": len(host["treatment"]["calls"]),
        "model_turns": 0,
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--repeat", type=Path, help="New output directory for offline Chromium checks")
    args = p.parse_args()
    print(json.dumps(repeat(args.repeat) if args.repeat else saved()))
