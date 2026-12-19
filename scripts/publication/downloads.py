"""Rebuild or verify the offline downloads without contacting a provider."""

from __future__ import annotations

import argparse
import io
import json
from hashlib import sha256
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from research.companion.explorer.__main__ import data, render
from scripts.companion import playtest
from scripts.companion.demo import build

ROOT = Path(__file__).resolve().parents[2]
FOLDER = ROOT / "docs/demo"


def archive(files: dict[str, bytes]) -> bytes:
    stream = io.BytesIO()
    with ZipFile(stream, "w") as bundle:
        for name, content in sorted(files.items()):
            if not name or Path(name).name != name or name in {".", ".."} or "\\" in name:
                raise ValueError("Include only top-level file names.")
            info = ZipInfo(name, (2026, 12, 19, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            bundle.writestr(info, content, compress_type=ZIP_DEFLATED, compresslevel=9)
    return stream.getvalue()


def examples() -> dict[str, dict[str, bytes]]:
    record = (FOLDER / "playtest.json").read_bytes()
    if (
        sha256(record).hexdigest()
        != "596f43d75c79093f566e522efd4714ae3bc76882b823d6400a9fbc6ddf69097f"
    ):
        raise ValueError("The archived Chromium example changed.")
    return {
        "FunAtlas-Honey-Hop.zip": {"FunAtlas-Honey-Hop.html": build.render().html},
        "FunAtlas-Experiments.zip": {"FunAtlas-Experiments.html": render(data()).encode()},
        "FunAtlas-Playtest.zip": {
            "FunAtlas-Playtest.html": playtest.render(json.loads(record)).encode(),
            "playtest.json": record,
        },
    }


def check(bundle: Path, files: dict[str, bytes]) -> None:
    # Compare the contents instead of relying on any one zlib implementation.
    with ZipFile(bundle) as stream:
        if sorted(stream.namelist()) != sorted(files):
            raise ValueError(f"Unexpected files in {bundle.name}")
        for name, content in files.items():
            if stream.read(name) != content:
                raise ValueError(f"Different contents for {name}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    for name, contents in examples().items():
        path = FOLDER / name
        if args.write:
            path.write_bytes(archive(contents))
        check(path, contents)
        print(sha256(path.read_bytes()).hexdigest(), name)


if __name__ == "__main__":
    main()
