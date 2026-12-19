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

The [PostgreSQL setup](../../STUDIO.md#connect-a-local-agent) uses pgvector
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

## Connect a maker over MCP

For broader candidate lists, same-game updates and design checks, use the [optional investigation profile](engine-decision.md#run-the-optional-investigation-server). It requires a vector installation. The standard server below also supports lexical search.

After the lexical installation above, launch the bundled server in the
same environment as the index. Use the process as a stdio server in the
maker's client. It waits for an MCP handshake on standard input.

```sh
FUNATLAS_EDITION=v05 uv run --offline --frozen funatlas-mcp
```

For a client using [the repository configuration](../../.mcp.studio.json), pass
`FUNATLAS_EDITION=v05` to its child process. Start in the project root.
The server version describes the design service. Check the data separately.

1. Call `dataset_status` with an empty object. Compare `dataset` with the
   SHA-256 from `funatlas --v05 stats`. Check `retrieval` for the installed
   search mode. The counts describe the installed public index before
   project filters. Personal corrections can change which notes appear.
2. Call `find_examples` with `{"filters":{"channel":"review","limit":3}}`.
   Pass the returned `inspect_evidence` object unchanged to the tool of
   that name. Its `edition` field prevents mixing results from different indexes.
3. Read the complete observation and its limits. Check the source and
   the audit status below before using an observation in a design brief.

These three tools need no API key. A hosted `consult_design` call needs
the [separate model configuration](../v04/agent.md#optional-hosted-conversation).
An offline dependency launch does not disable hosted calls when credentials
are supplied.

### Inspect a player experience

Start with a question narrow enough to check against a single account.
For example, pass this input to `find_examples` on the regular v0.5 server.

```json
{
  "filters": {
    "query": "Did a player issue orders while paused, or only use the pause to plan?",
    "channel": "players",
    "genre": "management",
    "limit": 8
  }
}
```

Pass the response's `inspect_evidence` object to `inspect_evidence` if present.
Check whether the player issued an order. Being able to think during a pause
alone leaves the order question open. A partial match can still tell the
maker which behavior to measure in a playtest.

Use the same input with `research_player_experience` to inspect the component
ranks. To continue, pass its non-null `next_page` object as `filters` on the
next call. A changed query or project review state requires a fresh page.
For a second look on a vector installation, set `match` to `semantic` inside
the `find_examples` filters. A score cannot verify a player's motive.

### Use a hosted planner without an answer writer

With Flash configured, call `prepare_evidence` using this input. It is a
metered tool. Prefer the local tools for routine lookups.

```json
{
  "request": {
    "question": "What did one player do when a production line stalled?",
    "channel": "players",
    "genre": "management"
  },
  "use_session": false
}
```

The planner can propose other search phrases. The server uses the source
route even when `planner_intent` says design. It returns unendorsed records,
exact keys, scope and usage receipts. No new conversation turn is saved.
Set `use_session` to `true` only to share prior context and earlier citations
from this private session with the planner. Use the following CLI form for
a single, metered lookup.

```sh
uv run --offline --frozen funatlas --v05 chat --live --evidence-only \
  --genre management --channel players \
  "What did one player do when a production line stalled?"
```

On a normal hosted source turn, `consult_design.citation_check` distinguishes
an attached statement from a search without a citation. An attached record
still needs a comparison against the question. A missing citation suppresses
generated factual prose. If the client supports MCP prompts, select
`read_player_evidence` to guide local reading or `review_design_decision`
to review one change using the maker's own rules. Choosing a prompt sends
no request from this server to Flash. Client inference may cost money.

The [engine evaluation](engine-selection.md) explains the limits, failures,
optional research profiles and evidence behind these choices. Earlier
registered and preview services retain their own interfaces.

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

### What do the highlights mean?

For an individually checked pair, `inspect_evidence.highlights` maps the
requested key to a cue, result, type, full statement and limitation. The
two phrases occur in **one** review note. Count them once. A `system`
result describes a reported game effect. A `feeling` captures an evaluation.
A `behavior` requires an action the author reports taking. A missing key
means the index has no approved pair for that note. It says nothing about
whether a player took an action.

The [interaction study](data/interaction-index.md) gives the actual counts,
rejections, costs and blind audit results. Its denominator covers the
examined stages only.

Try the [puzzle examples](data/response-review.md) to see an external guide,
help from a friend, a break and a decision to stop playing. For these
individual accounts, two additional readers checked whether the player
responded to a specific game situation. They excluded milestone reports
and software failures. The examples were selected to illustrate different
behaviors. They cannot tell a maker which behavior is most common.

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
