# Extending the private review draw

The private extension selected **187,204 reviews across 6,121 games**. It reaches 1,274 games absent from the [first draw](coverage-draw.md), including 757 with no retained Steam review in the [frozen v0.4 parent](metrics.md). Combined, the two draws cover 6,206 games and 240,565 distinct review bodies. These counts describe candidates awaiting assessment. They do not measure growth in the published edition.

## Where does the extension add coverage?

Read the extension in file order. **New games** counts titles absent from the entire first draw. **Zero** and **One** refer to games with that many retained reviews in the frozen parent. **New with zero** counts games meeting both conditions.

| First rows | Games | New games | Zero | One | New with zero | Most rows per game |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1,000 | 1,000 | 649 | 1,000 | 0 | 649 | 1 |
| 10,000 | 5,233 | 1,238 | 2,310 | 1,794 | 757 | 3 |
| 20,000 | 5,962 | 1,272 | 2,310 | 1,794 | 757 | 5 |
| 40,000 | 6,121 | 1,274 | 2,310 | 1,794 | 757 | 10 |
| 100,000 | 6,121 | 1,274 | 2,310 | 1,794 | 757 | 32 |
| 187,204 | 6,121 | 1,274 | 2,310 | 1,794 | 757 | 387 |

The first 10,000 rows include 5,778 from games with zero retained reviews and 3,093 from games with one. All 757 newly reached titles with zero retained reviews appear by that point. By 40,000 rows every game in the extension has appeared. Subsequent rows increase depth within games.

| Cohort | Reviews | Games | New games | Zero | New with zero |
| --- | ---: | ---: | ---: | ---: | ---: |
| Deckbuilder | 16,725 | 738 | 213 | 103 | 67 |
| Puzzle | 52,167 | 1,237 | 59 | 398 | 27 |
| Management | 41,245 | 1,046 | 234 | 449 | 161 |
| Idle | 40,556 | 1,218 | 121 | 460 | 72 |
| Arcade | 22,975 | 1,135 | 329 | 507 | 203 |
| Tabletop | 13,536 | 747 | 318 | 393 | 227 |
| All games | 187,204 | 6,121 | 1,274 | 2,310 | 757 |

The extension includes 131,113 English reviews and 56,091 Simplified Chinese reviews. The original Steam votes were positive for 147,428 reviews and negative for 39,776. Across the extension, 3,058 games appear in both languages, 3,753 have both votes and 2,636 contribute more than 20 reviews. One author can contribute more than one review. The selected mix cannot estimate player prevalence.

Across the two draws, 2,369 games had zero retained reviews in the parent and 1,812 had one. An independent read of the extension checked that all 187,204 passages were distinct after normalization, with no normalized passage shared with the first draw or the exact archived spans behind the 88 legacy notes.

## How the extension selects reviews

The first draw used interaction cues and a limit of 20 reviews per game. The [extension](../../../scripts/studio/field/coverage_extension.py) removes both constraints. It can recover reviews overlooked by the vocabulary and reviews beyond the per-game limit. It also admits general opinions that may have little design value.

The [archive](../passage-depth.md) covers 7,300 released Steam games. The [index](../passage-index.md) contains 2,001,901 overlapping windows from 334,091 unchanged English and Simplified Chinese reviews. The extension reuses the original exclusions for all 113,151 historical selections, earlier source aliases, retained reviews, maker follow-up selections, exploratory supplements and complete development and prospective candidate pools.

It also excludes every source and span from the 53,361-row first draw and the 720-item study. Only the full source and span digests in the private mapping enter the study exclusion. The mapping overlaps the first draw in 360 pairs. The sampler checked the resulting 53,721 distinct pairs against the index. No judgments, model scores or design questions determine eligibility.

Of the indexed documents, 145,217 matched a blocked digest, including copies from earlier games in this pass. Another 255 had duplicate normalized bodies. In 1,113 documents no safe passage remained, and in 302 every safe passage duplicated an earlier source or passage. The other 187,204 supplied exactly one row each.

For each remaining document, the extension examines the longest indexed passage first. Length counts Unicode code points. Equal lengths use the earliest original UTF-8 byte offset. Both the [window safety rules](../../../scripts/studio/field/selection.py) and the [sensitive text filter](../../../scripts/studio/field/release.py) apply. If the longest passage fails or repeats earlier text, the next eligible passage can still qualify. Each accepted document contributes one contiguous passage.

The sampler checks source and passage hashes in both directions because a short review can be a passage in a longer review. It inherits the conservative source and passage digest prefix exclusions of 14 and 10 hexadecimal digits respectively. A first pass also records normalized hashes of earlier captured bodies and matching windows, including eligible windows from edited historical reviews. Normalization uses Unicode NFKC, case folding, and removal of punctuation, spacing and underscores. Across games, the first eligible occurrence in fixed cohort, app and archive order takes precedence. Raw bytes stay unchanged in the selected passage.

Every row has a zero score. Within each game, diminishing bonuses favor less represented languages and Steam votes. Full body hashes break ties. The same [coverage ordering](coverage-draw.md#how-the-queue-is-ranked) gives earlier positions to games with fewer retained reviews or a smaller candidate supply. Ranks start at one within each game and priorities start at one across the file. The Steam vote describes the whole game.

## Verify the private file

Use the original local archive, index, private lead files, first draw and study mapping. Both commands run offline from the repository root. The second replays the selection and compares every byte without modifying the file. The tests use invented examples.

```sh
umask 077
env -i PATH=/usr/bin:/bin LANG=C.UTF-8 .venv/bin/python -B -m scripts.studio.field.coverage_extension
env -i PATH=/usr/bin:/bin LANG=C.UTF-8 .venv/bin/python -B -m scripts.studio.field.coverage_extension --verify
.venv/bin/python -m pytest -q tests/studio/test_coverage_extension.py
```

The sampler checks release status, archive and index hashes, capture membership, matching creation and update times, language, vote and the exact UTF-8 slice of each selected passage. It rechecks the original window boundaries against archived text. Keep the output under `.cache/v05-data/raw/extension.jsonl` with owner-only access. Never publish the passages or include the file in a release bundle.

The private file is 142,150,563 bytes with SHA-256 `e45c7b41865bba5d14e4acad30ff8559acecfce77e78c639123f5109574c99ba`. Iterate the file by LF-delimited lines, for example with `path.open("rb")`. Four original Unicode line separators occur inside JSON strings. Calling `str.splitlines()` on the entire decoded file would split those strings. A single-process run took about 231 seconds with peak resident memory of 683 MiB.
