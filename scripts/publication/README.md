# Use the reference dataset

Run the build from the repository root on Linux with Python 3.13, uv and Make. The first run may download dependencies. Building and verifying the local files needs no model key, Hub account, database service or browser.

```sh
make dataset
```

This creates both the Parquet and JSON Lines directories below. The final step checks the local release files. Only the separate [maintainer command](#maintainer-upload) uploads data. Running `make dataset` again verifies both directories. The tools refuse files that differ from this edition, including an additional file placed in an output directory. Keep your own examples and edits elsewhere.

| Directory | Contents | Which rows to use |
| --- | --- | --- |
| `dist/FunAtlas-reference/` | Four [Parquet tables](dataset-card.md), a dataset card, an edition record, attribution and checksums. | Read `references.parquet` for 19,329 notes about 4,912 games. The 7,300 rows in `games.parquet` include 2,388 games without a note. Join a note to a game on `app` and resolve `first` and `second` in the links table against the note’s `key`. |
| `dist/FunAtlas-data/` | Five JSON Lines tables, JSON Schemas, version details, notes and checksums. Use `make reference-data` to build just this directory. | `evidence.jsonl` preserves all 20,114 historical records. For the current selection, join `references.jsonl` to `evidence.jsonl` by `key`. That leaves out 717 store leads and 68 withheld rows. |

## Read one record without extra dependencies

Run from the repository root after either build command. This prints the [*Colorful Recolor* note](../../docs/demo/decisions.md#undo), the limits of that player report and its lookup key. The text is an English paraphrase.

```python
import json
from pathlib import Path

data = Path("dist/FunAtlas-data")
with (data / "references.jsonl").open(encoding="utf8") as stream:
    keys = {json.loads(line)["key"] for line in stream}

with (data / "evidence.jsonl").open(encoding="utf8") as stream:
    for line in stream:
        note = json.loads(line)
        if note["app"] == 2052680 and note["key"] in keys and "undo" in note["statement"]:
            print(note["statement"], note["limit"], note["key"])
```

To use the Hugging Face loader, see the [dataset card](dataset-card.md#try-a-question). The card's example runs **inside the Parquet directory**. When reading locally, set `HF_HUB_OFFLINE=1` to avoid Hub requests. Only the loader and Parquet builder require the separate [packaging dependencies](requirements.txt). They do not change the server environment.

## Verify the distribution

- [The selector](dataset.py) checks the base manifest and all file digests before joining any rows. It never reads the playtest inbox or uses an operator's local edition. Only fields listed in the selector are eligible for the Parquet tables.
- [The builder](hub.py) loads all four configurations through `datasets` with a fresh cache and networking disabled in the Hub client. Every row must agree with the selected JSON Lines values, including nulls, source spans, article credits and relationships.
- [The release check](private_upload.py) accepts only the eight files of the reviewed release. The check is sensitive to exact Parquet encoding and library versions. A new export or revised data card requires a fresh review of the differences and a new manifest digest.
- `make publication-check` checks the local launchers, source selection, downloadable archives and charts. It tests owner and visibility checks with a mock client. The tests use local fixtures for upload checks.

The JSON Lines edition is the complete historical export. Its Wikipedia notice also describes the separate v0.4 source archive. For this edition, the credit is in the `wiki` object on each affected row. [The source guide](../../research/companion/quality.md) explains what the records can support.

## Maintainer upload

This action requires the account owner's authorization. Log in with the [Hugging Face CLI](https://huggingface.co/docs/huggingface_hub/en/quick-start#authentication). Do not paste a token into the command line or commit one. The following command explicitly creates a private dataset named `FunAtlas` in the authenticated user's personal namespace. It refuses to overwrite an existing repository and cannot make a dataset public. It verifies the new revision by downloading and comparing all eight files.

```sh
uv run --no-project --no-env-file --python 3.13 --with-requirements scripts/publication/requirements.txt python -m scripts.publication.private_upload --create-private
```

A failed network operation can leave an empty or partly verified private repository. Check its state before trying again. No automatic publication or public license is configured.
