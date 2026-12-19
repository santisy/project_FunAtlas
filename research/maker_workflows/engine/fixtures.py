"""Rebuild the offline inputs for test_verification from the archived study."""

import argparse
import gzip
import json
from hashlib import file_digest, sha256
from pathlib import Path
from zipfile import ZipFile

ARCHIVE = "1ccae733925b6e9500e19842a4ed3b69d00ed6f0b248ce0fffaf4df93a5e8570"
BUNDLE = Path(__file__).with_name("verification.json.gz")
CHECKSUM = "92d8713d22063f4f61f9e2aa739cd1116578fef6f2b11c3e2bdc3a49487a1b9b"
FILES = (
    "bridge-source/alpha/grades.tsv",
    "bridge-source/alpha/panel.json",
    "bridge-source/beta/grades.tsv",
    "bridge-source/beta/panel.json",
    "bridge-source/scores.json",
    "bridge-source/seal.json",
    "bridge/results.json",
    "bridge/retrieval.json",
    "bridge/tasks.json",
    "confirm/results.json",
    "exposure/lists.json",
    "exposure/score.json",
    "free-orders.json",
    "hosted/north/cases.tsv",
    "hosted/south/cases.tsv",
    "orders.json",
    "planning/results.json",
    "replicate/results.json",
    "replicate/tasks.json",
)


def bundle(source: Path) -> bytes:
    with source.open("rb") as stream:
        if file_digest(stream, "sha256").hexdigest() != ARCHIVE:
            raise ValueError("Expected the original FunAtlas-Engine-Evidence.zip")
        with ZipFile(stream) as archive:
            data = {
                name: archive.read(f"FunAtlas-engine/.cache/work/engine/{name}").decode("utf8")
                for name in FILES
            }
    return json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode()


def unpack(folder: Path) -> None:
    raw = gzip.decompress(BUNDLE.read_bytes())
    if sha256(raw).hexdigest() != CHECKSUM:
        raise ValueError("Archived test evidence changed")
    data = json.loads(raw)
    if tuple(data) != FILES:
        raise ValueError("Unexpected evidence manifest")
    for name in FILES:
        target = folder / name
        target.parent.mkdir(exist_ok=True, parents=True)
        with target.open("xb") as stream:
            stream.write(data[name].encode())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    data = bundle(parser.parse_args().archive)
    if sha256(data).hexdigest() != CHECKSUM:
        raise ValueError("Archived test evidence changed")
    BUNDLE.write_bytes(gzip.compress(data, compresslevel=9, mtime=0))
