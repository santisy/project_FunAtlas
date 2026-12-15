"""Freeze only verified paired outputs and publish reproducible, offline research files."""

import argparse
import shutil
from pathlib import Path

from .arena_pilot import PILOT, checked
from .arena_site import ART, BASE, FILES, NAME, RESULTS, SLOTS, audit, page, read, sha
from .host import verify
from .isolation import ROOT
from .package import archive, manifest, sources

VERSION = "FunAtlas-Wispwood"


def put(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        verify(path.read_bytes() == data, "Refusing to overwrite a different release " + path.name)
        return
    path.write_bytes(data)


def copy(source, target):
    verify(source.is_file() and not source.is_symlink(), "Unsafe release input")
    put(target, source.read_bytes())


def materialize(dest, *, pilot=False):
    """Make two runnable copies with identical local image paths."""
    if pilot:
        checked()
    else:
        audit(RESULTS)
    for name in SLOTS:
        game = dest / name / "game"
        for filename in FILES:
            source = BASE / "builds" / name / filename
            if pilot:
                source = (
                    PILOT / filename
                    if filename == "verify.cjs"
                    else PILOT / name / "game" / filename
                )
            copy(source, game / filename)
        for image in ART:
            copy(BASE / "assets" / image, game / "assets" / image)


def checked_game(folder, original):
    data = read(folder / "verification.json")
    verify(data["node_exit"] == 0 and not data["errors"], "Game test failed")
    verify(len(data["viewports"]) >= 6, "Missing screen test")
    verify(
        all(
            c["inView"] and c["topmost"]
            for viewport in data["viewports"]
            for c in viewport["controls"]
        ),
        "First hand clipped or obstructed",
    )
    expected = {
        (kind, result) for kind in ["mouse", "touch", "keyboard"] for result in ["win", "loss"]
    }
    paths = {(r["input"], r["outcome"]) for r in data["routes"]}
    verify(paths == expected, "Missing path test")
    for outcome in ("win", "loss"):
        trace_set = {r["trace_sha256"] for r in data["routes"] if r["outcome"] == outcome}
        verify(len(trace_set) == 1, "Input modes diverged")
    verify(data["walks"]["seeds"] >= 128, "Incomplete seeded checks")
    verify(data["files"] == {f: sha((original / f).read_bytes()) for f in FILES}, "Stale game QA")
    controls = read(folder / "controls.json")
    verify(not controls["problems"] and len(controls["scenarios"]) == 3, "Controls failed")
    opening = read(folder / "openings.json")
    verify(opening["seed"] == 733 and opening["frontier"], "Missing opening enumeration")


def freeze(pair, qa, playtest):
    """Never read a session transcript, auth file, command text, environment or database."""
    expected = page(pair)
    report = read(playtest / "switch.json")
    verify(report["passed"] and not report["problems"], "Failed switcher checks")
    verify(len(report["contexts"]) == 4, "Incomplete controls")
    verify(report["page_sha256"] == sha(expected.encode()), "Stale website QA")
    for name in SLOTS:
        checked_game(qa / name, pair / name / "game")
    for name in SLOTS:
        target = RESULTS / name
        for item in FILES:
            copy(pair / name / "game" / item, BASE / "builds" / name / item)
        for filename in ["events.jsonl", "receipt.json", "output.json"]:
            copy(pair / name / filename, target / filename)
        for filename in ["verification.json", "controls.json", "openings.json"]:
            copy(qa / name / filename, target / filename)
    copy(pair / "protocol.json", RESULTS / "protocol.json")
    copy(playtest / "switch.json", RESULTS / "switch.json")
    verify(page() == expected, "Different page after freeze")


def publish(out):
    html = page().encode()
    verify(read(RESULTS / "switch.json")["page_sha256"] == sha(html), "Website changed")
    for name in SLOTS:
        checked_game(RESULTS / name, BASE / "builds" / name)
    out.mkdir(parents=True, exist_ok=True)
    put(out / NAME, html)
    pilot = out / (VERSION + ".html")
    put(pilot, checked().encode())
    target = archive(out, "source", sources(), version=VERSION)
    report = out / (VERSION + "-report.md")
    shutil.copyfile(RESULTS.parent / "report.md", report)
    checksums = manifest({p.name: p.read_bytes() for p in [pilot, out / NAME, report, target]})
    put(out / (VERSION + "-SHA256SUMS.txt"), checksums)
    print(checksums.decode(), end="")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_subparsers(dest="action", required=True)
    import_pair = action.add_parser("freeze")
    for field in ["--pair", "--qa", "--playtest"]:
        import_pair.add_argument(field, type=Path, required=True)
    unpack = action.add_parser("materialize")
    unpack.add_argument("--out", type=Path, required=True)
    unpack.add_argument("--pilot", action="store_true")
    action.add_parser("publish").add_argument("--out", type=Path, default=ROOT / "dist/wispwood")
    args = parser.parse_args()
    if args.action == "freeze":
        freeze(args.pair, args.qa, args.playtest)
    elif args.action == "materialize":
        materialize(args.out, pilot=args.pilot)
    else:
        publish(args.out)
