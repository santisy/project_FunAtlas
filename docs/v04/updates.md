# Updating an expanded evidence edition

An operator can add new Steam reviews and developer announcements to an existing FunAtlas catalog. Each update names its original dataset and its immediate parent. The bundled edition, old citations, topic identifiers and player comparison pairs remain available. A catalog-only game can gain its first observation. Adding a new AppID, forum source or Wikipedia revision requires a separate dataset release.

There are three separate decisions. An operator inspects a proposal, approves exact bytes and selects which approved edition a process uses. The model has no approval tool. Submitting feedback to an MCP project never publishes public evidence.

## Use the two historical updates

The frozen game comparisons use the original edition. An optional branch reads additional review passages from the same collection dates. It leaves all sampling cutoffs unchanged. The [first review](backfill.md) retained 299 observations and the [second review](depth-round.md) retained 438. Both have separate request ledgers, exclusions and assistant judgments. The [local search comparison](depth-search.md) tests what a maker can find in this branch.

The following example installs both additions in their own PostgreSQL schema. Use a shell with an existing vector installation and the pinned encoder available. Inspect the two [parent](../../eval/v04/backfill/update.json) and [child](../../eval/v04/depth-round/update.json) files first. The checksum below selects that specific child. The approval command accepts a new private archive and refuses to overwrite existing files.

```sh
archive=$(mktemp -d)
child=7d25f74ce942f4e6da9870030c17085c130d5f59d16e780a857ba5f20f2babfd
uv run --offline --frozen python -m scripts.studio.field.depth_audit \
  --approve "$archive" --expected "$child"
(
  export FUNATLAS_UPDATE="$archive/$child.json"
  export FUNATLAS_SCHEMA=funatlas_review_7d25f74c
  uv run --offline --frozen funatlas-studio --v04 stats --by-genre
  uv run --offline --frozen funatlas-studio --v04 install
  uv run --offline --frozen python -m scripts.studio.agent_example --selected-update
  uv run --offline --frozen funatlas-mcp
)
```

The expected totals are 13,848 Steam observations and 205 discussion notes. For text-only retrieval add `--lexical` to the install command. Use the same two environment variables to reopen this edition from another client. Keep the archive available. The subshell leaves the default database selection unchanged. Use a new project directory for an independent feedback experiment.

## How the cutoffs work

Each pair of Steam AppID and channel has its own UTC cutoff. The first cutoff is the original expanded snapshot time. A proposed window must start at the previous cutoff and advance it. Creation times must fall **after** the lower bound and **at or before** the upper bound. A source must have been fetched at or after the upper bound. Steam reviews must have identical creation and update times. Announcement IDs that already appeared in the dataset are rejected, including an old ID reused with new text.

Suppose reviews for a game advance through 12:00 UTC. Its last announcement cutoff can still be 09:00. A later update through 11:00 can add a 10:00 announcement without reopening the reviews. A channel with no admitted observations keeps its earlier cutoff. Use `state.cutoff(app, channel)` for the exact boundary. The pack's shared cutoff is the latest of all streams. The legacy game date has day precision only.

**This is a sample.** Capture requests a recent Steam announcement page and recent English and Simplified Chinese review pages. The search is bounded to at most 60 announcements and 100 reviews per language before filtering. A busy period can exceed these limits. A cutoff records how far sampling advanced. It cannot establish complete coverage, player prevalence or causality. Rejected and unsampled material below an advanced cutoff is not automatically revisited.

## Operator workflow

Run the commands from the repository root in the project environment. Keep the private working directory and the approved archive outside the repository. The example begins with the bundled edition. For a later update, set `FUNATLAS_UPDATE` to the approved parent file before capture and keep it fixed through approval.

```sh
unset FUNATLAS_UPDATE
work=$(mktemp -d)
archive="$HOME/.local/share/funatlas/updates"
python -m scripts.studio.refresh --private "$work" capture \
  --apps 646570 1811990 --pause 1.0 --live
```

Capture requires `--live` and contacts Steam. The default upper bound is the start of capture. Use `--through` with whole UTC epoch seconds for a specific past boundary. Resume in the same directory using the same ordered AppIDs and cutoff. Omitting `--through` on resume reuses the saved boundary. Choose a new directory for another scope. The private pages contain original material. Keep them out of the approved archive and source control.

### Stage and inspect

```sh
python -m scripts.studio.refresh --private "$work" stage --live
python -m scripts.studio.refresh --private "$work" stage
```

The first command permits metered DeepSeek Flash calls for missing records. It requires the operator's API credential in the environment. Source passages used for annotation can reach the hosted model. The second command replays saved receipts without authorizing any new calls. A missing receipt prevents that replay. The [refresh script](../../scripts/studio/refresh.py) applies the extraction and checking policy before proposing evidence.

Inspect the printed note keys and paraphrases, compare them to the private passages, and review `accounting.json`. Check game identity, source channel, scope, stated limitations and possible unsupported implications. The full candidate is `candidate.json`. When nothing qualifies, there is no proposal to approve. A later run cannot silently replace an existing proposal.

When only some notes qualify, remove their keys from the original proposal and inspect the smaller set offline. For example, to withhold two notes, use `python -m scripts.studio.refresh --private "$work" stage --exclude "$first_key" "$second_key"`. Keys identify whole observations. When all the notes from a source stream are excluded, its cutoff stays at the old value. To withhold everything, leave the proposal inactive.

The smaller selection has its own checksum and file. Keep the original candidate for verification. Approval reconstructs the original, removes the given keys and checks the resulting bytes. A changed word, added observation, reordered entry or extended window fails verification.

### Approve a specific checksum

After review, enter the exact SHA-256 displayed for the chosen proposal. The example reads the checksum separately to keep this a deliberate operator action.

```sh
printf 'Reviewed SHA-256? '
read -r approved_sha
python -m scripts.studio.refresh --private "$work" approve \
  --directory "$archive" --expected "$approved_sha"
selected="$archive/$approved_sha.json"
```

Approval replays the acquisition and model receipts, compares the result with the candidate and validates the addition against the parent. Keep all approved ancestors in the same private directory. Publication creates a file with the approved digest as its name. A second publication cannot overwrite it. **Approval leaves the active dataset unchanged.**

### Inspect, activate or roll back

The following comparison is database-free. It makes no requests to Steam or a hosted model. Each command selects an edition for that invocation only.

```sh
env -u FUNATLAS_UPDATE funatlas-studio --expanded stats
FUNATLAS_UPDATE="$selected" funatlas-studio --expanded stats
```

Verify that the second `dataset` equals the reviewed checksum and that the counts changed as expected. For search or consultation, install the matching edition in the intended database schema. The following commands **change the active expanded index in that schema**. Coordinate the switch with running services. Use the same update path when starting each new reader.

```sh
export FUNATLAS_UPDATE="$selected"
funatlas-studio --expanded install
FUNATLAS_EDITION=v04 funatlas-mcp
```

The normal install uses the existing pinned encoder. For a lexical-only installation, use `install --lexical` and expect semantic search to be unavailable. A reader checks that its selected pack and active SQL edition match. An environment change cannot repin an already running process.

To roll back, point `FUNATLAS_UPDATE` at the earlier approved file, or unset it for the bundled edition. Reinstall with the original encoder setting and restart readers with that selection. The newer file remains available. For controlled comparisons use the original study edition, leave updates and project observations disabled and verify the edition digest.

## What the archive verifies

The [update layer](../../src/funatlas/studio/updates.py) validates a canonical UTF-8 document and its SHA-256. The digest covers the format, original base, direct parent, cutoffs, source metadata, evidence spans, paraphrases and any transition. A proposal holds at most 2,000 observations and 8 MiB. Loading a child checks every digest back to the selected base before using the chain. The loader accepts owner-only regular files in a private directory. It rejects links, unrecognized fields and unexpected names. There is no automatic choice of a newest file.

Source and observation keys must match their game, document and span. Document reuse, copied fragments, missing topics and unpublished annotation states are rejected. Disjoint observations from one new announcement can travel together in one update. Older announcements cannot gain additional excerpts through this path.

The checksum detects changed bytes relative to an operator-selected value. It cannot authenticate Steam or a model, establish that a paraphrase is accurate, or prove who approved a file. The trusted operator controls the archive, staging area and process environment. Replaying the editorial decisions requires the private evidence and receipts. Approved files contain source digests and spans without the original passages or reviewer IDs.

## Reproduce the offline checks

```sh
pytest -q --full tests/studio/test_v4_updates.py tests/studio/test_v4_refresh.py
```

On 2026-12-15 the focused run passed 28 tests in 3.45 seconds. Ruff checked the update module and both test files, and strict mypy passed on the module.

The [update tests](../../tests/studio/test_v4_updates.py) exercise separate stream clocks, catalog-only promotion, replay, changed ancestors, concurrent publication and an index change inside a rolled-back transaction in a disposable test schema. The [refresh tests](../../tests/studio/test_v4_refresh.py) normalize synthetic Steam pages, exercise scope and edit checks, simulate screening and run the CLI through inactive approval, selection and rollback. They require no API calls. They do not assess the quality of live annotations.

## A real addition, kept outside the benchmark

On December 15, 2026, we sampled 12 existing games between midnight UTC and 15:40 UTC. Pages returned 3,051 entries, including older and repeated material. Forty-five new windows went into screening. Four reached the last model check and three came out. A separate reading of the original passages retained two. The remaining account linked moving to a legacy build with a distinct monitor setting. Combining those two issues would make a poor example of a single design decision.

| Game | What one player described | Limit for a designer |
| --- | --- | --- |
| Vampire Survivors | Equipment effects obscured the map late in a run. | Try a visibility control. The report does not establish which effect to change. |
| AdVenture Capitalist | Income and progress bars appeared frozen after prestige. | Check both accrued income and the displayed value. The report cannot distinguish a simulation fault from a display fault. |

The [approved example](../../eval/v04/refresh/update.json) includes the source locators, span hashes and statements. The [record of the run](../../eval/v04/refresh/study.json) identifies the parent and child editions, separate review cutoffs and 44 model receipts. Their estimated cost was CNY 0.06525, included in the original run. Accounting uses the [tariff at request start](costs.md). The private acquisition and annotation replay used stored responses. The public replay contacts neither Steam nor a model.

```sh
uv run --frozen python -m scripts.studio.v4_activation
# Optional. Use a disposable schema with the bundled vector edition already installed.
uv run --frozen python -m scripts.studio.v4_activation --database
```

The default check copies the exact reviewed bytes to a private temporary archive. It verifies the digest, cutoffs, citations, usage and the two additional observations. The optional run indexes a child inside a PostgreSQL transaction, looks for both passages by keyword and vector, and rolls back. It checks the active parent and the absence of the child edition afterward. Only two new vectors are needed. PostgreSQL still writes the full child projection inside that transaction. Other clients cannot see the temporary switch.

The probes use the known games and phrases from the two additions. They test propagation through the index. They give no estimate of retrieval quality on unseen questions. Neither addition enters the fixed edition or the blind game-making comparison.
