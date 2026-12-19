"""Verify the release bytes, then optionally create a private dataset for the signed-in owner."""

from __future__ import annotations

import argparse
import tempfile
from pathlib import Path
from typing import Any

from .dataset import pinned
from .hub import OUTPUT, Files

CHECKSUM = "c86283a340b8903f660dc5bf14f332d7be31e0de93e66fd61d3d3b4ebbf7cd4a"
ENDPOINT = "https://huggingface.co"


def verified(folder: Path) -> Files:
    """Only the seven named release files and their pinned manifest can leave the host."""
    return pinned(folder, CHECKSUM)


def upload(api: Any, folder: Path) -> tuple[str, str]:
    """Never overwrite a repository. Check the new private commit by downloading each file."""
    from huggingface_hub import CommitOperationAdd

    payload = verified(folder)
    owner = api.whoami()["name"]
    repo = f"{owner}/FunAtlas"
    if api.repo_exists(repo, repo_type="dataset"):
        raise FileExistsError(f"Dataset {repo} already exists. No files changed.")
    api.create_repo(repo, repo_type="dataset", private=True, exist_ok=False)
    initial = api.dataset_info(repo)
    if initial.private is not True or initial.id != repo:
        raise ValueError("Could not verify a new private dataset for this owner.")
    if set(api.list_repo_files(repo, repo_type="dataset")) - {".gitattributes"}:
        raise ValueError("Unexpected files on the new branch.")
    operations = [
        CommitOperationAdd(path_in_repo=name, path_or_fileobj=content)
        for name, content in payload.items()
    ]
    commit = api.create_commit(
        repo,
        repo_type="dataset",
        operations=operations,
        commit_message="Add the 15 December FunAtlas references, source credits and data card",
        parent_commit=initial.sha,
    )
    info = api.dataset_info(repo, revision=commit.oid)
    if info.private is not True or info.sha != commit.oid or info.id != repo:
        raise ValueError("Could not verify the private revision.")
    with tempfile.TemporaryDirectory() as tmp:
        for name, data in payload.items():
            target = api.hf_hub_download(
                repo,
                filename=name,
                revision=commit.oid,
                cache_dir=tmp,
                repo_type="dataset",
                force_download=True,
            )
            if Path(target).read_bytes() != data:
                raise ValueError(f"Different remote file {name}")
    return repo, commit.oid


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--folder", type=Path, default=OUTPUT)
    p.add_argument("--create-private", action="store_true", help="Create a dataset on the Hub.")
    args = p.parse_args()
    if not args.create_private:
        print("Verified", len(verified(args.folder)), "local files. No upload requested.")
        return
    from huggingface_hub import HfApi

    repo, revision = upload(HfApi(endpoint=ENDPOINT, token=True), args.folder)
    print(f"Verified private dataset {ENDPOINT}/datasets/{repo}/tree/{revision}")


if __name__ == "__main__":
    main()
