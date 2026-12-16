# Use the v0.5 data

A maker can search the [published dataset](overview.md) without running the
collector or granting a game agent access to any source archive. The full
checkout and the wheel carry the same optional snapshot. Use the full
checkout to reproduce experiments. The v0.4 research ZIP targets its
original study.

## Read the dataset without a server

From the checkout, with dependencies installed, run the following.

```sh
uv run --offline --frozen funatlas --v05 stats --by-genre
uv run --offline --frozen funatlas --v05 stats --by-topic review
```

Both commands run without an API key or PostgreSQL. The first gives the
SHA-256 of the combined edition, title coverage, number of individual
records and audit counts. The second counts games with at least one
review on a topic. The same game can appear under several topics.

Python applications can use the library directly.

```python
from funatlas.studio.snapshot import load

snapshot = load()
pack = snapshot.pack
for key, audit in snapshot.grades.items():
    note = pack.notes[key]
    source = pack.sources[note.source]
    if source.channel == "review" and audit == "paired":
        print(pack.catalog[pack.apps[key]].title, note.statement, key)
        break
```

## Install a local index

The [PostgreSQL setup](../../README.md#connect-a-local-agent) uses pgvector
for the schema. Lexical installation does not download or run any model.
Set the edition separately in each terminal or tool environment.

```sh
export FUNATLAS_EDITION=v05
uv run --offline --frozen funatlas install --lexical
uv run --offline --frozen funatlas doctor
uv run --offline --frozen funatlas browse --genre puzzle --channel review --limit 3
```

The CLI defaults to v0.4. An explicit flag wins over the environment.
The v0.5 installer appends `_v05` to the selected database schema so
the two versions can stay installed side by side. The base schema
name can have at most 59 characters. Installation is local. It does
not open a TCP server. Use the edition shown in the search response
when inspecting a result. The index ID also binds the retrieval method
and differs from the dataset revision.

If a previous session selected an operator update with FUNATLAS_UPDATE,
unset it to see the bundled snapshot. Pointing at an update for a
different base fails the parent check. A matching update can add notes
without discarding the checks on the bundled records. New review and
announcement windows start from the snapshot cutoff.

## Read a record's audit history

For a record returned by search, `inspect_evidence` returns its statement,
source, date, byte offsets, digest, limitations and applicable checks.
The `snapshot_checks` map has one of these values for each addition to
the field edition.

| Value | What was checked |
| --- | --- |
| paired | Two isolated AI readers endorsed the individual observation on support, usefulness and supplied fields. |
| cohort | The observation passed model checks and its batch passed a blind sample audit. This record was outside that sample. |
| earlier | The observation comes from one of the two [v0.4 review updates](../v04/updates.md). This is a provenance label. |

Keys absent from the map can belong to the base dataset or to a
subsequent operator update. Check their own screening fields. No label
indicates a human playtest or independent verification of the game's
behavior. A player can be mistaken. A change may describe a historical
version. Store descriptions remain discovery leads.

## Rebuild and verify

The [overview](overview.md#verify-the-numbers) gives the exact command
for the shipped release. The publisher replays the original field
edition, both v0.4 updates, each selected review stage and each historical
announcement supplement. It compares the projected pack, every grade,
the aggregate counts and each genre with the public replay. The projection excludes private
passages, Steam author identifiers, playtest ballots and credentials.

The runtime requires a canonical manifest matching the hash in
[snapshot.py](../../src/funatlas/studio/snapshot.py). The manifest covers
the exact canonical JSONL, its uncompressed size, the base and resulting
revisions and the number of additions. The individual records have a
fixed schema. Gzip bytes can vary by compressor version. Verify the
uncompressed content to compare builds.

To stage another pair of already published supplements, run the
publisher with its two cohort names, `--folder` pointing at a new empty
directory and --write. Stage outside the package. Compare the review
and news ledgers, confirm the projection and review the proposed
manifest hash before changing the release pin. The publisher fails if
the default package directory does not match the pin. The [operator
guide](data/operations.md) describes the separate, paid collection process.
