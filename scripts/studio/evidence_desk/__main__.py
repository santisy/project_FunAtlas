"""Build the v0.5 offline evidence explorer or verify citations in an exported brief."""

import argparse
import os
import tempfile
from pathlib import Path

from ..isolation import ROOT
from .data import FILENAME, MAX_BYTES, dataset, render, verify


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--check", action="store_true", help="Compare the existing file byte for byte"
    )
    mode.add_argument(
        "--verify-brief", type=Path, metavar="FILE", help="Check an exported JSON brief"
    )
    args = parser.parse_args()
    target = ROOT / "dist" / FILENAME
    try:
        if args.verify_brief is not None:
            if not args.verify_brief.is_file():
                parser.error("Choose a regular JSON file.")
            with args.verify_brief.open("rb") as stream:
                raw = stream.read(MAX_BYTES + 1)
            count = verify(raw, dataset())
            print(f"Matched {count} references to the installed dataset. Maker text is unverified.")
            return
        payload = render(dataset())
        if not args.check:
            target.parent.mkdir(parents=True, exist_ok=True)
            if target.parent.resolve() != target.parent:
                parser.error("Use a real dist directory in this checkout.")
            with tempfile.TemporaryDirectory(dir=target.parent) as staging:
                tmp = Path(staging) / FILENAME
                tmp.write_bytes(payload)
                os.replace(tmp, target)
        if target.is_symlink() or not target.is_file() or target.read_bytes() != payload:
            parser.error("Missing or changed export. Rebuild from this checkout.")
        print(f"Verified dist/{FILENAME} ({len(payload):,} bytes)")
    except (OSError, ValueError, RecursionError):
        parser.error("The file, edition or a reference failed verification.")


if __name__ == "__main__":
    main()
