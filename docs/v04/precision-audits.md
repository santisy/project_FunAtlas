# Source-first assessments for the precision study

The [registered plan](precision-plan.md) separates calibration from a later
test on fresh records. This page reports the assistant's reading of the
passages and proposed annotations. Policy comparisons are outside the
assessment. These judgments do not establish human agreement, factual truth
beyond the cited passage or an effect on player experience.

## Calibration

**86 of 120 observations passed every check.** Of the 34 held, 18 failed
statement fidelity and another six lacked concrete design information.
Ten had faithful, useful statements with at least one unsupported attached
field. Six of these ten came from updates.

### What was checked

The [frozen manifest](../../eval/v04/field/precision-calibration.json)
identifies both input snapshots, the selection code and 120 ordered keys.
The sample was locked on 2026-12-15 at 16:11 UTC. The starting population
combined 11,791 deckbuilder observations and 2,716 from five other groups.
After the registered exclusions the 19 cells contained 14,201 eligible
keys. The 306-key difference includes earlier exposure and pilot exclusions.

Every selected key matched its place in the manifest. All source bytes
and excerpt digests resolved from the private captures. The assistant
independently checked the absence of previous exposures, distinct sources,
the five separate discussion threads and the seeded relative order within
each cell. Twelve titles occurred in two channels and 96 appeared once.
No title repeated within a cell. No observations were replaced.

The first pass used only the original excerpts under ordinal labels.
The assistant wrote and sealed all 120 passage summaries before opening the
proposed annotations. It then compared each statement and attached field
with its cited excerpt under the [four-axis rubric](community.md#scoring-before-release).
The assistant did not see any candidate screening decisions during this
process. All holds remain in the [assessment ledger](../../eval/v04/field/precision-calibration.tsv)
with reasons. The same assistant also assessed the earlier datasets using
different passages. The judgments are independent of the screening models,
and there is no second assessor.

### Counts before withholding any errors

The eligible column counts observations. Each genre contributes 20 checks.
Both means the statement alone was faithful and specific enough to suggest
a design investigation. Attachments requires all supplied labels and
structured fields to pass. All fields requires both checks on the statement
and every applicable attachment.

| Genre | Eligible | Titles checked | Faithful | Useful | Both | Attachments | All fields |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Deckbuilder | 11,587 | 20 | 18 | 18 | 16 | 17 | 14 |
| Puzzle | 595 | 19 | 16 | 19 | 15 | 16 | 12 |
| Management | 586 | 19 | 15 | 20 | 15 | 16 | 14 |
| Idle | 571 | 17 | 15 | 18 | 13 | 17 | 10 |
| Arcade | 472 | 16 | 19 | 19 | 18 | 19 | 18 |
| Tabletop | 390 | 17 | 19 | 20 | 19 | 19 | 18 |
| Total | 14,201 | 108 | 102 | 114 | 96 | 104 | 86 |

| Source | Eligible | Checked | Faithful | Useful | Both | Attachments | All fields |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| English reviews | 7,527 | 45 | 38 | 42 | 35 | 38 | 32 |
| Simplified Chinese reviews | 5,448 | 45 | 39 | 43 | 37 | 42 | 36 |
| Updates | 1,148 | 25 | 22 | 25 | 22 | 19 | 16 |
| Discussions | 78 | 5 | 3 | 4 | 2 | 5 | 2 |

The following table gives all-fields passes over checks. Discussions were
sampled only for deckbuilders.

| Genre | English | Simplified Chinese | Updates | Discussions |
| --- | ---: | ---: | ---: | ---: |
| Deckbuilder | 4/5 | 5/5 | 3/5 | 2/5 |
| Puzzle | 5/8 | 5/8 | 2/4 | — |
| Management | 5/8 | 5/8 | 4/4 | — |
| Idle | 4/8 | 5/8 | 1/4 | — |
| Arcade | 7/8 | 8/8 | 3/4 | — |
| Tabletop | 7/8 | 8/8 | 3/4 | — |

### Failure patterns and field availability

The first four rows together determine statement fidelity. A failure of
scope, subject or nuance can invalidate a statement even when its basic
premise is supported. An omitted optional field or unassessed stance earns
no credit and is excluded from its field denominator. A dash means no
applicable value. Failure counts across fields can overlap.

| Check | English | Simplified Chinese | Updates | Discussions | Combined |
| --- | ---: | ---: | ---: | ---: | ---: |
| Direct support | 45/45 | 45/45 | 25/25 | 5/5 | 120/120 |
| Scope | 41/45 | 42/45 | 23/25 | 4/5 | 110/120 |
| Subject | 44/45 | 45/45 | 24/25 | 4/5 | 117/120 |
| Nuance | 43/45 | 42/45 | 25/25 | 5/5 | 115/120 |
| Mechanic | 41/45 | 45/45 | — | 5/5 | 91/95 |
| Condition | 6/6 | 2/2 | — | 1/1 | 9/9 |
| Response | 14/15 | 4/4 | — | 1/1 | 19/20 |
| Stance | 28/31 | 25/27 | — | 4/4 | 57/62 |
| Record type | 45/45 | 45/45 | 25/25 | 5/5 | 120/120 |
| Topic | 45/45 | 44/45 | 25/25 | 5/5 | 119/120 |
| Phase | — | — | 22/25 | — | 22/25 |
| Operator | — | — | 22/25 | — | 22/25 |
| Classification | 45/45 | 44/45 | 19/25 | 5/5 | 113/120 |

Ten claims lost scope. Examples include attributing a purchase to someone
discussing a hypothetical payment and dropping the required sequence of
summons for a merge. A separate nuance error conflated the currency to
unlock a future purchase with the cost of buying the upgrade itself.
Update labels sometimes described the old trigger as the new one or
classified an input shortcut as a reward. Five supplied stances lacked
support. A report of a malfunction can identify a concrete problem without
expressing a judgment about the relevant feature.

The observations were selected for calibration. The same 120 decisions
must not be treated as a fresh estimate of the chosen policy's accuracy.
The discussion cell contains only five checks and the number of available
conditions is small. The even genre quotas, differences in source volume
and repeated titles preclude extrapolating the pooled fraction to the
full collection.

### Public verification of the calibration table

Run from the repository root using Python 3.10 or later. This check uses
only the manifest and assessment ledger. It verifies the frozen file hashes,
the order and identity of all keys and the composite decision arithmetic.
The raw passages and first-pass notes remain private.

```sh
python -I -S - <<'PY'
import csv
import hashlib
import json
from collections import Counter
from pathlib import Path

base = Path("eval/v04/field/precision-calibration")
manifest = base.with_suffix(".json").read_bytes()
ledger = base.with_suffix(".tsv").read_bytes()
assert hashlib.sha256(manifest).hexdigest() == "035a37fc1584162d8a963b699ef9cd0b0b8c1a6afb7134e00f6a9bd89143025d"
assert hashlib.sha256(ledger).hexdigest() == "0c1e0f26dbc393a7b7309a395c4db4a302c36634385349597eae19b297669948"
items = json.loads(manifest)["items"]
rows = list(csv.DictReader(ledger.decode().splitlines(), delimiter="\t"))
assert len(rows) == len({row["key"] for row in rows}) == 120
parts = {
    "statement": "support scope subject nuance",
    "classification": "kind topic phase operator",
    "attachments": "mechanic condition response stance classification",
}
for item, row in zip(items, rows, strict=True):
    assert all(row[k] == str(v).lower() if k == "repeated" else row[k] == str(v)
               for k, v in item.items())
    for field, checks in parts.items():
        failed = any(row[c] == "fail" for c in checks.split())
        assert row[field] == ("fail" if failed else "ok")
    passed = all(row[k] == "ok" for k in ("statement", "useful", "attachments"))
    assert row["decision"] == ("pass" if passed else "hold")
print(Counter(row["decision"] for row in rows))
for field in ("statement", "useful", "attachments"):
    print(field, sum(row[field] == "ok" for row in rows))
PY
```

| Private record | SHA-256 |
| --- | --- |
| Source metadata and spans | `93924418644fdabe1e6b9dfcbb2f0f274dadc35db13546f62ee348ba84e6d6cd` |
| Original excerpts under ordinal labels | `bf0abc12f75196de274d25b259afb466de2c323eef00996666c17c5fe434d9e3` |
| Sealed passage-only assessments | `16ad049680a00782d427f2bf1298456e0e43f767fc3b1e2b01dc5c1aa40cd50d` |
| Proposed observations | `f5d9b57cd63b4eaf5c484f13613014983c822a6c56aa7e3d17aae98a1b85a111` |

## Final test

**132 of 180 observations passed every check (73.3%).** The 48 holds
include 21 statements that lost fidelity, 16 that lacked concrete design
information and 11 that passed both statement checks but had unsupported
attachments. All 180 observations remain in the [test ledger](../../eval/v04/field/precision-test.tsv).
The denominator describes the frozen sample before any removals.

### Sample and blinding

The [test manifest](../../eval/v04/field/precision-test.json) was locked
on 2026-12-15 at 21:50 UTC. It lists 14,168 proposals from the selected
policy and 13,751 eligible observations across 19 sampling cells after the
registered exclusions. The assistant verified the file hashes and the order
of keys in both private files before displaying any passages. This first
check exposed only file identities and whether the keys matched.

Every selected source and excerpt matched its digest. All 180 source records
were distinct, including eight discussions in separate threads. The assistant
checked the selected keys, source and excerpt identities and discussion
threads against past exposures, including calibration. The sample covers
177 games. Three games appeared in two channels and 174 appeared once.
No title repeated within a cell. All cells reached their quotas, with no
substitutions for missing evidence.

The assistant assessed all 180 passages under ordinal labels, sealed the
resulting notes, then revealed the proposed annotations and applied the
[same scoring rules](community.md#scoring-before-release) as in calibration.
No upstream screening decisions were shown to the assessor. The source
strata use Steam language labels. One passage assigned to the Simplified
Chinese arcade cell was written in English. It stayed in its assigned cell
and is included in all counts. The assessment does not use human labels.

### Test results by genre and source

Each genre contributes 30 checks. Both counts statements that were faithful
and specific enough to guide a design investigation. Attachments covers
every supplied structured field and label. All fields requires both
statement checks and all applicable attachments.

| Genre | Eligible | Titles checked | Faithful | Useful | Both | Attachments | All fields |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Deckbuilder | 7,195 | 30 | 24 | 28 | 22 | 25 | 19 |
| Puzzle | 1,714 | 28 | 29 | 27 | 26 | 28 | 24 |
| Management | 1,287 | 29 | 24 | 30 | 24 | 29 | 23 |
| Idle | 1,483 | 30 | 28 | 28 | 26 | 29 | 25 |
| Arcade | 1,263 | 30 | 27 | 23 | 20 | 27 | 18 |
| Tabletop | 809 | 30 | 27 | 28 | 25 | 26 | 23 |
| Total | 13,751 | 177 | 159 | 164 | 143 | 164 | 132 |

| Source | Eligible | Checked | Faithful | Useful | Both | Attachments | All fields |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| English reviews | 8,453 | 68 | 62 | 58 | 52 | 63 | 47 |
| Simplified Chinese reviews | 4,470 | 68 | 61 | 62 | 55 | 63 | 53 |
| Updates | 787 | 36 | 31 | 36 | 31 | 32 | 28 |
| Discussions | 41 | 8 | 5 | 8 | 5 | 6 | 4 |

These fractions give all-fields passes over the number checked in each
cell. The plan allocated discussion checks only to deckbuilders.

| Genre | English | Simplified Chinese | Updates | Discussions |
| --- | ---: | ---: | ---: | ---: |
| Deckbuilder | 6/8 | 7/8 | 2/6 | 4/8 |
| Puzzle | 9/12 | 9/12 | 6/6 | — |
| Management | 8/12 | 10/12 | 5/6 | — |
| Idle | 10/12 | 11/12 | 4/6 | — |
| Arcade | 6/12 | 7/12 | 5/6 | — |
| Tabletop | 8/12 | 9/12 | 6/6 | — |

### Test results by field

The first four rows jointly determine fidelity. Field denominators include
only assessed values. A dash marks fields with no applicable values.
Optional fields missing from a record, including unassessed stance, earn
no individual credit. A single record can fail several fields.

| Check | English | Simplified Chinese | Updates | Discussions | Combined |
| --- | ---: | ---: | ---: | ---: | ---: |
| Direct support | 68/68 | 68/68 | 35/36 | 8/8 | 179/180 |
| Scope | 65/68 | 64/68 | 34/36 | 7/8 | 170/180 |
| Subject | 67/68 | 66/68 | 36/36 | 6/8 | 175/180 |
| Nuance | 66/68 | 67/68 | 34/36 | 8/8 | 175/180 |
| Mechanic | 68/68 | 66/68 | — | 7/8 | 141/144 |
| Condition | 4/4 | 7/8 | — | — | 11/12 |
| Response | 16/16 | 11/11 | — | 1/1 | 28/28 |
| Stance | 48/52 | 44/46 | — | 4/5 | 96/103 |
| Record type | 68/68 | 68/68 | 36/36 | 8/8 | 180/180 |
| Topic | 67/68 | 67/68 | 36/36 | 8/8 | 178/180 |
| Phase | — | — | 36/36 | — | 36/36 |
| Operator | — | — | 32/36 | — | 32/36 |
| Classification | 67/68 | 67/68 | 32/36 | 8/8 | 174/180 |

Seven of the 16 specificity failures came from arcade games. Examples
include reporting an engaging difficulty curve without identifying a change
to the puzzle and criticizing collision detection without describing the
contact that failed. Scope errors included losing the distinction between
automating whole challenges and automating individual levels. Another
claim converted a visual analogy into a literal game operation.

Seven of 103 supplied stances failed. A player can dislike difficulty
progression without specifically objecting to the goal they were asked to
meet. Update errors included a newly available control classified as an
award. Only 12 of the 144 player observations supplied a condition and
28 supplied a response. Agreement among those few records gives limited
evidence about the annotation of context across the collection.

This test measures a fresh sample of survivors under the selected policy.
It cannot measure missed evidence in rejected material. Calibration and
test cover different games and channel mixes. Comparing their pooled
fractions does not isolate a policy effect. Repeated titles, small cells,
equal genre quotas and a single assistant assessor also limit extrapolation.
The results cannot establish how often an experience occurs or whether a
design change would increase enjoyment.

### Public verification of the test table

The following check uses the public manifest and ledger. It verifies the
two hashes, all ordered metadata, relative seeded order, cell sizes and
composite decisions. It prints each genre's and channel's counts.
Rechecking the original passages and the full candidate selection requires
the private inputs.

```sh
python -I -S - <<'PY'
import csv
import hashlib
import json
from collections import defaultdict
from pathlib import Path

base = Path("eval/v04/field/precision-test")
manifest = base.with_suffix(".json").read_bytes()
ledger = base.with_suffix(".tsv").read_bytes()
assert hashlib.sha256(manifest).hexdigest() == "37e9c4397d98e8058feb4ef5de995db82e0291a37660f6c806a055d8c2c36afb"
assert hashlib.sha256(ledger).hexdigest() == "68b6c6828e003bc5f913946268b0775156ab4faa496c660afe6c3a6cb298408d"
items = json.loads(manifest)["items"]
rows = list(csv.DictReader(ledger.decode().splitlines(), delimiter="\t"))
assert len(rows) == len({r["key"] for r in rows}) == 180
assert len({r["app"] for r in rows}) == 177
checks = {
    "statement": "support scope subject nuance",
    "classification": "kind topic phase operator",
    "attachments": "classification mechanic condition response stance",
}
cells = defaultdict(list)
for item, row in zip(items, rows, strict=True):
    for key, value in item.items():
        assert row[key] == (str(value).lower() if key == "repeated" else str(value))
    assert row["reason"].strip()
    for field, parts in checks.items():
        failed = any(row[k] == "fail" for k in parts.split())
        assert row[field] == ("fail" if failed else "ok")
    passed = all(row[k] == "ok" for k in ("statement", "useful", "attachments"))
    assert row["decision"] == ("pass" if passed else "hold")
    cells[row["genre"], row["stratum"]].append(row)
assert len(cells) == 19
assert sum(int(cell[0]["pool"]) for cell in cells.values()) == 13751
for cell in cells.values():
    assert len(cell) == int(cell[0]["target"]) == len({r["app"] for r in cell})
    seed = "funatlas-precision-1/test/"
    keys = [r["key"] for r in cell]
    assert keys == sorted(keys, key=lambda k: (hashlib.sha256((seed + k).encode()).digest(), k))
    ranks = [int(r["rank"]) for r in cell]
    assert ranks == sorted(set(ranks)) and 0 < ranks[0] <= ranks[-1] <= int(cell[0]["pool"])
for label in ("genre", "stratum"):
    for group in [*dict.fromkeys(r[label] for r in rows), "total"]:
        sample = [r for r in rows if group == "total" or r[label] == group]
        counts = [sum(r[f] == "ok" for r in sample) for f in ("statement", "useful", "attachments")]
        both = sum(r["statement"] == r["useful"] == "ok" for r in sample)
        passed = sum(r["decision"] == "pass" for r in sample)
        print(group, len(sample), "faithful, useful, attachments", counts, "both", both, "pass", passed)
PY
```

| Private record | SHA-256 |
| --- | --- |
| Source metadata and spans | `5c807c1d6d7883eaab4bbbf06de9ee974cd0f7ce474727579715d00af3666ce3` |
| Original excerpts under ordinal labels | `6312769cee92bdc9a43806781d39a11c19e801e1275d9e66a3d51729ca6e3907` |
| Sealed passage-only assessments | `89689c1e65ca89a79d2e949dea3c6836a804d695d64c724de4d3655a0cbafa48` |
| Proposed observations | `100dfa29efbc845a261f9aaa00aea65308405caf16f789ecd676c9bf30667652` |
