"""Build and verify the four-table Hugging Face distribution. No uploads."""

from __future__ import annotations

import argparse
import json
import os
import tempfile
from hashlib import sha256
from pathlib import Path
from typing import Any

from .dataset import MANIFEST, SOURCE, TABLES, Row, project, read_export, wiki_notice

OUTPUT = Path("dist/FunAtlas-reference")
HERE = Path(__file__).resolve().parent
Files = dict[str, bytes]


def encode(data: Any) -> bytes:
    return (json.dumps(data, indent=2, sort_keys=True, ensure_ascii=False) + "\n").encode()


def parquet(rows: list[Row]) -> bytes:
    import pyarrow as pa
    import pyarrow.parquet as pq

    out = pa.BufferOutputStream()
    pq.write_table(
        pa.Table.from_pylist(rows),
        out,
        compression="zstd",
        compression_level=9,
        row_group_size=2048,
    )
    return out.getvalue().to_pybytes()


def distribution(base: Files, tables: dict[str, list[Row]]) -> Files:
    source = json.loads(base["version.json"])
    edition = source["companion"]
    meta = {
        "cutoff": source["cutoff"],
        "edition": edition["edition"],
        "snapshot": source["dataset"],
        "source_manifest_sha256": MANIFEST,
        "format": "funatlas-parquet-1",
        "counts": {k: len(tables[k]) for k in TABLES},
        "genres": {k: v["name"] for k, v in edition["cohorts"].items()},
        "topics": source["topics"],
    }
    files = {
        "README.md": (HERE / "dataset-card.md").read_bytes(),
        "wiki-notice.md": wiki_notice(base),
        "edition.json": encode(meta),
        **{name + ".parquet": parquet(tables[name]) for name in TABLES},
    }
    files["CHECKSUMS.sha256"] = "".join(
        f"{sha256(b).hexdigest()}  {key}\n" for key, b in sorted(files.items())
    ).encode()
    return files


def check(folder: Path, files: Files) -> None:
    if not folder.is_dir() or folder.resolve() != folder.absolute():
        raise ValueError("Choose a real directory without links.")
    if set(files) != {f.name for f in folder.iterdir()}:
        raise ValueError("Unexpected or missing distribution files")
    for name, content in files.items():
        path = folder / name
        if path.is_symlink() or not path.is_file() or path.read_bytes() != content:
            raise ValueError(f"Unexpected file or content for {name}")


def validate(folder: Path, tables: dict[str, list[Row]]) -> None:
    # A fresh cache avoids loading an old local generation under an unchanged repo ID.
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["HF_DATASETS_OFFLINE"] = "1"
    os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
    from datasets import get_dataset_config_names, load_dataset

    with tempfile.TemporaryDirectory() as tmp:
        path = str(folder.resolve())
        configs = get_dataset_config_names(path)
        if set(configs) != set(TABLES):
            raise ValueError("Unexpected data configurations")
        for name in TABLES:
            loaded = load_dataset(
                path, None if name == "references" else name, split="train", cache_dir=tmp
            )
            if len(loaded) != len(tables[name]):
                raise ValueError(f"Incomplete {name}")
            for first in range(0, len(loaded), 512):
                last = first + 512
                if loaded.data.slice(first, 512).to_pylist() != tables[name][first:last]:
                    raise ValueError(f"Changed {name} rows at offset {first}")
            print("Verified", name, len(loaded), flush=True)


def write(folder: Path, files: Files, tables: dict[str, list[Row]]) -> None:
    if folder.is_symlink() or folder.absolute() != folder.resolve():
        raise ValueError("Choose a directory without links or traversal.")
    if folder.exists():
        check(folder, files)
        validate(folder, tables)
        return
    folder.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=folder.parent) as tmp:
        output = Path(tmp) / "dataset"
        output.mkdir()
        for name, content in files.items():
            (output / name).write_bytes(content)
        validate(output, tables)
        check(output, files)
        if folder.exists() or folder.is_symlink():
            raise FileExistsError(folder)
        output.rename(folder)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=SOURCE)
    parser.add_argument("--out", type=Path, default=OUTPUT)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    base = read_export(args.input)
    tables = project(base)
    files = distribution(base, tables)
    if args.check:
        check(args.out, files)
        validate(args.out, tables)
    else:
        write(args.out, files, tables)
    check(args.out, files)
    print("Verified", len(files), "files in", args.out)
    print("Manifest SHA-256", sha256(files["CHECKSUMS.sha256"]).hexdigest())


if __name__ == "__main__":
    main()
