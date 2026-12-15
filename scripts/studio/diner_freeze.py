"""Copy public study artifacts from completed jobs. Never publish author homes or raw consoles."""

import argparse
import shutil
from pathlib import Path

from .arena_site import FILES, SLOTS, read
from .diner_run import Maker
from .host import verify


def copy(folder, target, name):
    src = folder / name
    dst = target / name
    verify(not src.is_symlink() and src.is_file(), f"Missing regular artifact {name}")
    dst.parent.mkdir(exist_ok=True, parents=True)
    with dst.open("xb") as handle:
        handle.write(src.read_bytes())


def freeze(source: Path, target: Path):
    target.mkdir(exist_ok=False, parents=True)
    try:
        copy(source, target, "protocol.json")
        protocol = read(target / "protocol.json")
        for slot, arm in zip(SLOTS, protocol["arms"], strict=True):
            root = source / slot
            dest = target / slot
            for version in ("draft", "final"):
                for file in ("events.jsonl", "receipt.json", "summary.md", "output.json"):
                    copy(root, dest, version + "/" + file)
                for name in FILES:
                    copy(root, dest, version + "/game/" + name)
                if arm["tools"]:
                    for file in ("access.json", "clicks.jsonl", "delivery.json", "report.json"):
                        copy(root, dest, version + "/player/" + file)
            if arm["tools"]:
                verify(arm["tools"] == {"funatlas": sorted(Maker.toolset)}, "Unexpected service")
                for response in sorted((root / "responses").glob("[0-9][0-9][0-9].json")):
                    copy(root, dest, "responses/" + response.name)
    except BaseException:
        shutil.rmtree(target)
        raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    freeze(args.source, args.out)
