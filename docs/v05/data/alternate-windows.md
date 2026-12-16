# Can an earlier review supply a different passage?

**Yes. Of 24,070 original Steam passages marked `skipped`, 7,387 came from reviews with a different eligible passage (30.7%).** Across all 35,774 reviews filtered at extraction, including those skips, the selector found **10,448 alternatives in 3,680 games**. Every candidate passed the offline source checks. The count measures available text. It cannot predict how many passages will support a useful observation.

## Read-only preview with 1,500 older streams

This preview excludes the complete original inventories and the 130,464 rows in the first 1,500 of 2,650 [older streams](pagination-frame.md). The other 1,150 streams can introduce more exclusions. The preview did not save a queue, publish any observations or change the serving index.

Of the **3,218 games with no retained Steam review** in the [v0.4 parent](metrics.md), 1,404 supplied 2,022 alternatives. Among them, 770 games supplied at least one passage with a lexical signal. The new passages reach 192 games missing from the earlier private queues, including 138 with zero retained reviews.

**Scored** counts passages meeting the lexical threshold. **Zero before** counts represented games without a retained Steam review in v0.4 after both historical updates. **New games** counts represented games absent from the fresh, recovery, extension and 1,500-stream older queues. **New with zero** counts games meeting both conditions.

| Cohort | Historical draws | Edited | Alternatives | Scored | Games | Zero before | New games | New with zero |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Arcade | 9,649 | 1,821 | 978 | 432 | 641 | 284 | 19 | 10 |
| Deckbuilder | 65,802 | 14,280 | 5,933 | 2,254 | 731 | 159 | 75 | 56 |
| Idle | 10,529 | 1,910 | 980 | 501 | 656 | 258 | 5 | 4 |
| Management | 9,715 | 1,750 | 928 | 463 | 594 | 264 | 35 | 25 |
| Puzzle | 10,458 | 2,392 | 887 | 410 | 606 | 207 | 0 | 0 |
| Tabletop | 6,998 | 1,329 | 742 | 305 | 452 | 232 | 58 | 43 |
| All | 113,151 | 23,482 | 10,448 | 4,365 | 3,680 | 1,404 | 192 | 138 |

The 4,365 scored passages cover 2,273 games. Another 6,083 passages qualified only as fallbacks. The total includes 8,250 English and 2,198 Simplified Chinese passages. Uneven original sampling and conservative exclusions limit comparisons across genres. One review body can supply at most one candidate.

## Which reviews qualify?

The [historical sample](../passage-depth.md) contains 113,151 review draws. The selector withholds all 23,482 edited reviews. Of the 105,686 original draws, it also withholds all 69,912 with an initial pass, including ones that failed later checks. All 7,465 selections from the two later historical experiments are withheld. Edits overlap these groups.

The [selector](../../../research/data_recovery/alternate_windows.py) resolves the original game and source aliases against the frozen catalog, public ledgers and archived pages. It recomputes 16,008 first-draw batch keys and submission hashes from the exact passage bytes and titles and compares them with the [sealed records](../../../research/label_recovery/seal.json). This digest check runs locally. The capture and index must agree on unchanged sampled documents. The selector uses no model, question or evaluation score to rank text.

Before selecting any new passage it reserves the following sources and excerpts.

* The frozen parent with both historical updates, earlier source aliases, study rosters and all listed review supplements.
* All inputs to the fresh, recovery and extension draws, including rows screened out before queuing, all 252,836 [queued inputs](../../../research/data_recovery/inventory.json), the study masks and 8,280 trial exclusions. The unresolved source file alone contains 17,195 rows.
* The 60 maker trace slots, 120 maker prospect slots, ten follow-up selections and all 1,797 development and prospective evidence-loop slots. Slots overlap. Even a rejected lead reserves its whole document.
* Every row in the specified older-page queue and all raw review identities and bodies on those pages.

A repeated capture of the same Steam recommendation blocks both occurrences, even when its text is unchanged. A copy of a body in another game also blocks selection. Repeated captures include overlaps between recent and vote-filtered pages. These rules deliberately narrow the available pool.

## How the selector chooses

The selector discards original duplicate-ID and language or safety flags and checks the entire remaining review against both existing safety filters. Each excerpt must be an intact one- or two-sentence [window](../../../scripts/studio/field/selection.py). Its start and end refer to byte offsets in the unmodified UTF-8 body. A new window may touch the earlier boundary but may share no bytes. Both the original and replacement must have a unique location after normalization.

Exact and normalized SHA-256 checks run across games, between passages and whole bodies in both directions, and against earlier selections. Normalization applies Unicode NFKC, case folding and removal of punctuation, spacing and underscores. The strongest [bilingual lexical signal](coverage-draw.md#how-the-queue-is-ranked) wins. Ties take the first window in archive order. If no remaining passage reaches the threshold, the longest safe one gets score zero.

Each round visits every game with another eligible passage, in increasing order of the game's retained Steam review count in the parent, then decreasing lexical score. Within a game the strongest score comes first. Full body hashes break ties. Ranks and queue positions start at one. The final [source replay](../../../research/data_recovery/source_validation.py) reopens every selected review and checks the game, canonical source, language, vote, byte slice, eligibility and parent depth.

## Reproduce offline

From the repository root, use the frozen private Steam capture, index, lead pools, study files, raw draws and sealed queues. The snapshot command prints aggregate counts and hashes only. The tests use invented text.

```sh
umask 077
nice -n 12 .venv/bin/python -B -m research.data_recovery.alternate_windows --through 1500
nice -n 12 .venv/bin/python -B -m pytest -q -p no:cacheprovider tests/studio/test_alternate_windows.py
```

The preview produced 8,361,898 bytes in memory with SHA-256 `8b57b688453a30d9269dff66fabfa60f6171764514d044bc15e3e27b4cad0497`. Its older queue receipt had SHA-256 `23ea4273f70a635da4c689bfbc9f697f90f8f9b8aa6d3f024ca61c13412ec82a`. The SHA-256 of the ordered historical source and window bindings was `8ebbcdfa84d3bfcabdc5a825d3947c14f8e62ce663d19119c8427b5aa0c52c7e`. Use `--direct` with the preview to compare historical index positions with a fresh pass over the captured text.

After all 2,650 streams and their queue are sealed, run the following commands to create and independently verify the full draw. Verification includes the direct comparison. Existing files must match byte for byte.

```sh
nice -n 12 .venv/bin/python -B -m research.data_recovery.alternate_windows --write
nice -n 12 .venv/bin/python -B -m research.data_recovery.alternate_windows --verify
```

The full run keeps `.cache/v05-data/private/alternate.jsonl` and its `alternate.json` receipt owner-only with mode `0600`. Only aggregate counts and hashes go into `research/data_recovery/expansion/alternate-windows.json`. The selector leaves all routing and publication decisions for later work.
