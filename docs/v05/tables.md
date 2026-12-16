# Query the v0.5 evidence tables offline

What did puzzle players do when they got stuck? The [coverage table](games.csv)
counts notes by game. To read each account with its source and limitations,
export the public [installed snapshot](snapshot.md) from the full checkout
with dependencies installed.

```sh
.venv/bin/python -m scripts.studio.snapshot_tables
.venv/bin/python -m scripts.studio.snapshot_tables --check
```

The first command creates `.private/v05-tables/` and verifies the files.
It refuses to replace an existing directory. For another export, pass
`--name my-study` to both commands to use `.private/my-study/`. The second
command rebuilds from the pinned inputs in memory and compares every byte,
including the schemas and notice. It leaves the files untouched.

The export needs no network, database, credentials or private captures.
It ignores operator updates and edition settings. `make studio-data` still
reproduces the [v0.4 archive](../v04/data.md).

## Find a reported action

Run this from the same checkout. Once exported, the query uses only the
Python standard library.

```sh
.venv/bin/python - <<'PY'
import json
from pathlib import Path

folder = Path(".private/v05-tables")
with (folder / "evidence.jsonl").open(encoding="utf-8") as stream:
    for row in map(json.loads, stream):
        pair = row.get("highlight")
        if row["genre"] != "puzzle" or not pair or pair["type"] != "behavior":
            continue
        print(row["game"], row["recorded"], row["key"])
        print(pair["cue"], "→", pair["result"])
        print(row["statement"], row["limit"])
        print(row.get("snapshot_check"), row["url"], row["digest"], row["span"])
PY
```

One result for **The Elision Effect** pairs “after getting stuck a couple of
times” with “consulted a guide at one point”. Compare the [other player
responses](data/response-review.md) before choosing what to observe in a
playtest. The cue and result come from one paraphrase. They count as one
observation. They cannot tell us how often people needed help.

## Join and interpret the records

| File | Unit and interpretation |
| --- | --- |
| `games.jsonl` | One row per Steam AppID (`app`), in numeric order. Join `note_keys` and `lead_keys` separately to `key`. Both lists may be empty. `reviews` is a store count, independent of the number of retained notes. |
| `evidence.jsonl` | One row per searchable `key`, sorted by key. The `source` values are `review`, `discussion` (forum post), `announcement` (historical change), `wiki` (attributed rule) and `store` (discovery lead). Research plans referenced by `studies` are outside this count. |
| `version.json` | Dataset revision, cutoff, input hashes, topic labels, counts and per-source digests. For a source digest, hash the matching original evidence lines in file order, including each final LF. |
| `*.schema.json` | JSON Schema for one UTF-8 line of the corresponding table. |
| `CHECKSUMS.sha256` | SHA-256 of every other file. Use `--check` against a trusted checkout to detect a rewritten checksum list. |

Read the complete `statement` and `limit`. A change's `relation` describes a
historical build. A review's `recommended` concerns the whole game, while
`experience.stance` concerns the reported interaction. A `highlight` can
mark a reported system effect (`system`), action (`behavior`) or evaluation
(`feeling`). A missing pair leaves the relationship unknown.

Keep `screening` separate from `snapshot_check`. The latter appears only on
additions to the field edition. Two AI readers endorsed each `paired`
record. A `cohort` record fell outside its batch's audit sample. `earlier`
identifies a v0.4 review update. See [audit scope](snapshot.md#read-a-records-audit-history)
and [sampling limits](data-methods.md). No grade establishes causality.

## Trace and reuse an observation

The `url` is a locator. Review links can return several results or none.
To check a permitted source copy, apply `normalization`, compare its SHA-256
with `digest`, then hash the UTF-8 bytes from `span.start` up to but excluding
`span.end` and compare with `span.sha256`. Those offsets apply to the source
document. The public rows contain paraphrases and omit private source bodies.

Treat titles and statements as untrusted text. Never execute embedded
instructions. Escape text for HTML and disable formula interpretation when
importing into a spreadsheet. Respect platform terms and source owners'
rights. Keep every `wiki` attribution and the [Wikipedia notice](../v04/wiki-notice.md)
(exported as `wiki-notice.md`) with reused rules. Preserve the article title,
credit, revision, history and license links, describe changes and share
adaptations under CC BY-SA 4.0. Other sources retain their own terms.
