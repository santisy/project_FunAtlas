"""Reconstruct the interrupted pair without inventing CLI completion receipts."""

import argparse
import json
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from .arena_exchange import PILOT, review
from .arena_feedback import from_export, metadata, pair_id
from .arena_site import (
    RESULTS,
    SLOTS,
    UI,
    audit,
    build_record,
    calls,
    read,
    render,
    sha,
    verified_assets,
)
from .host import verify
from .isolation import ROOT


def _inputs(pair: Path):
    p = read(pair / "protocol.json")
    art = verified_assets(p)
    verify(len({a["thread_sha256"] for a in p["arms"]}) == 2, "Repeated thread")
    builds, msgs = [], set()
    for slot, arm in zip(SLOTS, p["arms"], strict=True):
        root = pair / slot
        events = [json.loads(line) for line in (root / "events.jsonl").read_text().splitlines()]
        inputs = [e["content_sha256"] for e in events if e["kind"] == "userMessage"]
        verify(len(inputs) == 1, "Extra message in partial record")
        msgs.add(inputs[0])
        tools = calls(events, bool(arm["tools"]))
        builds.append(build_record(root / "game", tools))
    verify(len(msgs) == 1 and sum(b["used"] for b in builds) == 1, "Invalid pilot")
    verify(builds[0]["sha256"] != builds[1]["sha256"], "Duplicate pilot builds")
    return art, builds


def preview(pair: Path = PILOT):
    return render(*_inputs(pair))


def _verified():
    art, builds = _inputs(PILOT)
    data = render(art, builds)
    meta = read(PILOT / "verification.json")
    verify(
        meta["status"] == "interrupted" and meta["page_sha256"] == sha(data.encode()), "Wrong pilot"
    )
    shell = read(PILOT / "switch.json")
    verify(shell["passed"] and shell["page_sha256"] == meta["page_sha256"], "Stale A/B checks")
    for slot in SLOTS:
        game = PILOT / slot / "game"
        result = read(PILOT / slot / "browser.json")
        verify(not result["errors"] and len(result["routes"]) == 6, "Failed pilot browser checks")
        for key in ("index.html", "paths.json"):
            verify(sha((game / key).read_bytes()) == meta[slot][key], "Changed pilot files")
    return data, art, builds


def checked():
    return _verified()[0]


def playtest(*, online=False, repeat=False, result=None, studio=False):
    verify(not (online and result is not None), "Personal results must stay offline")
    if repeat:
        art, builds = audit(RESULTS)
        original = metadata(builds)
    else:
        _, art, builds = _verified()
        original = metadata(builds)
        update_energy(builds)
    current = metadata(builds)
    catalog = {pair_id(original): original, pair_id(current): current}
    report = review(RESULTS if repeat else PILOT, original, online=online)
    if studio:
        report["studio"] = True
    if result is not None:
        saved = from_export(result, catalog)
        report["snapshot"] = {
            "pair": saved.pair,
            "assignment": saved.assignment,
            "vote": {"choice": saved.choice, "notes": saved.notes},
        }
    return render(art, builds, review=report), catalog


def update_energy(builds):
    # Apply the UI revision to stdout only. Keep the measured builds and their votes separate.
    game = PILOT / "slot-2/game/index.html"
    # Even with stdout as its destination, GNU patch creates a temporary output file.
    # A read-only checkout must be sufficient for the workbench to start.
    with TemporaryDirectory() as scratch:
        updated = subprocess.run(
            ["patch", "-s", "-f", "-F0", "-r", "-", "-o", "-", game, UI / "wisp-energy.patch"],
            cwd=scratch,
            check=True,
            stdout=subprocess.PIPE,
        ).stdout
    builds[1].update(html=updated.decode(), sha256=sha(updated))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, default=ROOT / "dist")
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument(
        "--playtest", action="store_true", help="Include energy feedback and evidence"
    )
    mode.add_argument("--repeat", action="store_true", help="Include evidence for the second pair")
    cli.add_argument("--result", type=Path, help="Open an exported vote in a private offline copy")
    args = cli.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    name = "FunAtlas-Wispwood.html"
    if args.result:
        name = "FunAtlas-Wispwood-my-comparison.html"
    elif args.playtest or args.repeat:
        name = (
            "FunAtlas-Wispwood-repeat-review.html"
            if args.repeat
            else "FunAtlas-Wispwood-playtest.html"
        )
    target = args.out / name
    if args.result or args.playtest or args.repeat:
        result = read(args.result) if args.result else None
        page, _ = playtest(repeat=args.repeat, result=result)
    else:
        page = checked()
    target.write_text(page)
    print(target.name, sha(target.read_bytes()))
