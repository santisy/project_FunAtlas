"""Keep withheld material and private files outside the four-table dataset."""

import json
from hashlib import sha256
from types import SimpleNamespace
from unittest.mock import create_autospec

import pytest
from huggingface_hub import HfApi

from scripts.publication import dataset, private_upload


def test_all_links_resolve_without_store_leads_or_withheld_notes():
    from scripts.companion import export
    from scripts.companion.knowledge import load

    base = export.files(load())
    assert sha256(base["CHECKSUMS.sha256"]).hexdigest() == dataset.MANIFEST
    tables = dataset.project(base)
    rows = {r["key"]: r for r in tables["references"]}
    assert set(rows) == {json.loads(r)["key"] for r in base["references.jsonl"].splitlines()}
    assert "obelisk-patch05-b" not in rows
    assert sum(bool(r["wiki"]) for r in rows.values()) == 462
    assert all(r["wiki"]["credit"] for r in rows.values() if r["wiki"])
    assert all(r["source"] != "store" for r in rows.values())
    assert sum(g["reference_count"] == 0 for g in tables["games"]) == 2388
    assert sum(g["reference_count"] for g in tables["games"]) == len(rows)
    assert all(set(("lead_keys", "note_keys")).isdisjoint(g) for g in tables["games"])
    assert all(link["first"] in rows and link["second"] in rows for link in tables["links"])
    assert b"wiki/references.jsonl" not in dataset.wiki_notice(base)


@pytest.fixture
def folder(tmp_path, monkeypatch):
    data = b"verified"
    (tmp_path / "payload").write_bytes(data)
    manifest = f"{sha256(data).hexdigest()}  payload\n".encode()
    (tmp_path / "CHECKSUMS.sha256").write_bytes(manifest)
    monkeypatch.setattr(private_upload, "CHECKSUM", sha256(manifest).hexdigest())
    return tmp_path


@pytest.mark.parametrize("fault", ["extra", "file", "manifest", "symlink"])
def test_no_connection_for_altered_release(folder, fault):
    if fault == "extra":
        (folder / "vote.json").write_bytes(b"private")
    elif fault == "file":
        (folder / "payload").write_bytes(b"changed")
    elif fault == "symlink":
        (folder / "payload").unlink()
        (folder / "payload").symlink_to(folder / "CHECKSUMS.sha256")
    else:
        (folder / "CHECKSUMS.sha256").write_bytes(b"changed")
    client = create_autospec(HfApi, instance=True)
    with pytest.raises(ValueError):
        private_upload.upload(client, folder)
    client.whoami.assert_not_called()


@pytest.fixture
def api():
    client = create_autospec(HfApi, instance=True)
    client.whoami.return_value = {"name": "example"}
    client.repo_exists.return_value = False
    client.list_repo_files.return_value = [".gitattributes"]
    client.dataset_info.return_value = SimpleNamespace(
        id="example/FunAtlas", private=True, sha="initial"
    )
    return client


def test_no_overwrite_and_no_public_commit(folder, api):
    api.repo_exists.return_value = True
    with pytest.raises(FileExistsError):
        private_upload.upload(api, folder)
    api.create_repo.assert_not_called()
    api.repo_exists.return_value = False
    api.dataset_info.return_value.private = False
    with pytest.raises(ValueError, match="private dataset"):
        private_upload.upload(api, folder)
    api.create_commit.assert_not_called()


@pytest.mark.parametrize("changed", [False, True])
def test_check_every_file_on_the_exact_revision(folder, api, changed):
    api.dataset_info.side_effect = [
        api.dataset_info.return_value,
        SimpleNamespace(id="example/FunAtlas", private=True, sha="next"),
    ]
    api.create_commit.return_value = SimpleNamespace(oid="next")
    api.hf_hub_download.side_effect = lambda *a, **k: str(
        folder / ("payload" if changed else k["filename"])
    )
    if changed:
        with pytest.raises(ValueError, match="Different remote file"):
            private_upload.upload(api, folder)
        return
    assert private_upload.upload(api, folder) == ("example/FunAtlas", "next")
    api.create_repo.assert_called_once_with(
        "example/FunAtlas", repo_type="dataset", private=True, exist_ok=False
    )
    assert api.create_commit.call_args.kwargs["parent_commit"] == "initial"
    assert api.hf_hub_download.call_count == 2
    assert all(c.kwargs["revision"] == "next" for c in api.hf_hub_download.call_args_list)
