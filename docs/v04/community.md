# Public game discussions

A player can report that a card failed to trigger without knowing whether the
cause was an unmet cost, an unreadable preview, a bug or an older build.
FunAtlas keeps the reported situation, date, source and build uncertainty
together. A designer can test those alternatives in a playable build and
look for dated release notes that explain the change. Neither a forum post nor a vote
count establishes a game rule, a population preference or a reason for sales.

## Collection boundaries

The collection covers public game discussions without an account. It has no
model calls, votes, login flow, author lookup, browser automation or paid API.
Recheck each site's terms and robots rules before a new capture. Public access
does not confer a general license to republish text.

| Source | Selection and access |
| --- | --- |
| itch.io | Start from [game tag pages](https://itch.io/games/tag-deck-building/tag-roguelike). The [site robots rules](https://itch.io/robots.txt) exclude search. Check the rules again on each project host. Sections 3 and 5 of the [terms](https://itch.io/docs/legal/terms) address personal information and the platform's rights in user submissions. Only gameplay observations are in scope. |
| Lemmy.World | Query the public [Lemmy search API](https://join-lemmy.org/lemmy-js-client-docs/v0.19/interfaces/Search.html) for local comments. Use the service in good faith under [sections 3 and 3.2](https://legal.lemmy.world/tos/) and wait at least 61 seconds between reads under its [robots rules](https://lemmy.world/robots.txt). |
| Excluded | The collector skips Steam Community HTML given the automation terms in [Steam's subscriber agreement, section 4.C](https://store.steampowered.com/subscriber_agreement/). It also skips Arqade given the [Stack Exchange rules on automated collection for AI systems](https://stackoverflow.com/legal/acceptable-use-policy). |

On itch.io a normalized title or slug only nominates a project. Exactly one
matching Steam AppID must appear in a store or widget link in the project's
own description. Links in comments cannot verify a game. Read at most five
pages per confirmed project, including its landing page. Require a visible
date and a matching numeric `itch.io/post/<id>` link. Skip disabled posts,
identified publisher replies, quoted text, code and embedded links. Project
owners and other contributors can have different accounts, so speaker role
is still uncertain.

On Lemmy.World the cohort is 36 named catalog games with up to three pages
of 50 top-ranked results per title. Keep local comments in local public
communities with a matching canonical `lemmy.world/comment/<id>` link. Exclude
bot accounts, hidden communities, deleted or removed entries and adult
threads. Strip quoted lines. Require a contiguous one- or two-sentence window
with the title in its first sentence and multiple gameplay terms. Reject ambiguous
numbered sequels and mentions of multiple cohort titles. This trades recall
for stronger attribution. Aliases and references to other games can escape
the checks.

## Reproduce a capture

From the repository root, use a new private directory for a new snapshot.
Each live command works on one source. Finish both before the offline export.

```sh
uv run --frozen python -m scripts.studio.community --out .cache/v04/community --live itch --limit 550
uv run --frozen python -m scripts.studio.community --out .cache/v04/community --live lemmy --limit 130
uv run --frozen python -m scripts.studio.community --out .cache/v04/community
uv run --frozen pytest -q tests/studio/test_community.py
```

The request limit includes robots checks. Each source reads one response
at a time. The minimum interval on itch.io is two seconds. Higher advertised
crawl delays take precedence. A run stops on a denied route, throttling,
authentication failure or an oversized response above 2,500,000 decoded bytes.
Redirect targets are never followed. Resolve access or service errors before
resuming. To continue an interrupted run, repeat the same command in the same
directory. Only one writer should use each source directory.

The capture records each request URL, retrieval time, body digest and parsed
fields in a private checksummed cache. It discards the original HTML or API
response, including account metadata. A restored cache can still contain
personal details inside comment text and project URLs. Keep it under the
ignored `.cache/` directory with mode `0700` and files private to the owner.
Never commit it. A cache hit preserves the snapshot, including its age. It
cannot detect later edits or removals. Review access and retire withdrawn
sources before reusing the results.

The offline command validates the stored pages and writes two private files.

- `inputs.jsonl` contains the integer Steam `app`, `source`, numeric string
  `id`, canonical `url`, source-prefixed `thread`, ISO publication day
  `date`, UTC `fetched` timestamp, `language`, `project_version` and normalized
  `text`. It is a model input candidate file. On Lemmy the text may be only
  the relevant slice. Byte offsets refer to this normalized text.
- `summary.json` records counts by stage, exclusion reasons and SHA-256 digests
  of the catalog title map and the exact input file. A nonzero `cache_misses`
  count signals an incomplete source. `http_*` counts identify unavailable
  pages and redirects. Re-exporting the same snapshots with the same
  catalog and code should produce identical bytes. Fresh online queries can
  change the page order, edits, availability and retrieval timestamps.

The lexical pass uses Unicode NFKC, collapsed whitespace, a 65–2,600 character
range, a minimum of 12 words and a heuristic for English. It checks for
mechanic and context terms, with a stronger gameplay check for replies.
It quarantines common contact data, self-identification, signatures, some
sensitive disclosures, promotional text and prompt-like instructions. These
checks can miss disclosures or reject legitimate accessibility reports.
Treat all retained text as untrusted. Publish only independently checked
original summaries with source locators. Do not publish raw comments or
author identifiers. A public source link may still reveal the speaker.

Conflicting versions of one source ID are excluded. Repeated copies collapse
after case and punctuation normalization. Each thread contributes at most two
posts. The downstream [field selector](../../scripts/studio/field/selection.py)
can retain at most one passage per discussion post and 90 per game. Comments
in one thread can influence each other. Neither posts nor threads count
unique people.

## Collection checks

The 2026-12-15 itch.io capture examined 58 tag pages and 110 potential projects.
Publisher links confirmed 75 projects. Their 129 pages contained 5,816 comment
blocks, of which 4,374 passed the project and structural checks. The lexical
and duplicate filters retained 1,209 posts from 1,107 threads across 60 games.

The Lemmy.World search covered all 36 titles in 56 API responses. Of 1,834
returned results, 717 met the public, local and structural checks. Only five
matched a single title and the adjacent gameplay window. Four passed the
remaining filters. These posts covered three games, one shared with itch.io.
Search results may repeat a comment across queries. These counts make clear
why a broad forum search alone would be a poor proxy for design evidence.

| Stage | Posts or passages | Distinct games |
| --- | ---: | ---: |
| Screened private discussion posts | 1,213 | 62 |
| Passages selected before annotation | 1,022 | 62 |

The export has 1,111 threads and at most 90 posts per game. Against the v0.3
catalog, 29 of the 62 games previously had metadata alone, 25 had listing
evidence and eight were focus titles. Sixteen had fewer than 25 Steam reviews
in that snapshot. These are opportunities for review. Only the downstream
release ledger can establish how many observations survived.

Two offline exports of all 278 cached page responses produced identical
input bytes. The private input SHA-256 was
`e780a1e2277e749d9ba95991edc222021263a8c4c6a2d455d214c1657886bdca`.
Every exported post ID, thread, date and normalized text matched a parsed
source snapshot. The digest can verify an existing private copy. Public
readers cannot reconstruct historical comment text from it.

For 397 of the 1,209 itch.io posts the project heading matched a preview marker
such as `Demo`, `Beta`, `Classic`, `Origins` or `Lite`. Some markers also occur
in full game titles. Treat each `demo_or_prototype` label as a hint. The other
812 were `unverified`. In total 950 displayed a posting day before the Steam
catalog release date in UTC, including 617 of the unverified group.
Early access and different release calendars make it unsafe to infer a
specific build from a posting date. Verify individual claims against a
versioned source before describing a current retail mechanic.

### What the filters missed

In the first four Lemmy searches an early paragraph-based pass retained
13 candidate passages. Some clips described another game in a list or a
handheld device. One purchase interval looked like a numbered sequel. After
requiring adjacent title-bearing gameplay sentences and rejecting the time
expression, three candidates survived from the same pages. This is a
development comparison on a small, intentionally revisited sample.

For a second diagnostic, sort itch.io passages from the field selector by
SHA-256 of the UTF-8 string `funatlas-discussion-audit-v2/` followed by the
canonical post URL. Take the first 20 root posts and 20 replies separately.
The sample covered 22 games. A single assistant reviewed the passages during
development. A specific observation required a named gameplay feature or
state linked to a reported outcome, preference or strategy. This includes
malfunctions with a concrete in-game trigger.

| Development sample | Specific observation or advice | Request only | Too vague or missing context |
| --- | ---: | ---: | ---: |
| Root posts | 17 | 0 | 3 |
| Replies | 16 | 1 | 3 |

These judgments helped find failure modes. They provide no independent
accuracy estimate. The sample gives replies additional weight. Tag rankings,
language, active communities, recent demos, surviving comments and lexical
selection all shape what reaches the model. Count accepted evidence only
after the downstream attribution and quality checks.

## Predeclared cross-source confirmation check

This plan was recorded on 2026-12-15 before opening the confirmation
preview. The [first 36 Steam observations](../../eval/v04/field/steam-spot.tsv)
informed the choice of reviewer. Their results are development diagnostics.
The confirmation check uses a separate sample and the same assistant rubric.

1. Freeze the supplied preview and record its SHA-256. Exclude the 36
   development keys and the two original holds. Keep four disjoint groups
   of observations by source. These are English Steam reviews, Simplified
   Chinese Steam reviews, developer changes and public forum discussions.
2. Within each group rank the remaining unique observation keys by SHA-256
   of the UTF-8 string `funatlas-v04-confirmation-01/` followed directly by
   the key. Sort ascending with the key as a tie-breaker. Select the first
   18 per group for 72 in total. Report any shortfall or unresolved source
   without substituting a different observation.
3. Verify each private source digest and the exact byte range and digest
   of its passage. Read the passage and record a judgment of what it supports
   before seeing the proposed paraphrase or its annotations. Then inspect
   the proposed record, game attribution and metadata. A headline or an
   adjacent sentence outside the span cannot supply missing support.
4. **Pass only if every applicable check succeeds.** Record a hold for any
   material discrepancy, including unresolved ambiguity that changes a claim.
   Keep the selected denominator and the per-field decisions even if a
   subsequent release withdraws the item.

| Check | Evidence required for a pass |
| --- | --- |
| Direct support | The excerpt supports the statement and each material structured field. |
| Mechanism | The account identifies a concrete feature, action, constraint or trigger that a designer can investigate. Generic praise and general complaints fail. |
| Topic | The assigned topic describes the evidence. A change to a counter alone cannot establish power scaling. |
| Phase and operator | For a developer change, both the timing and the type of change fit the named system. Record these two checks as inapplicable for player accounts. |
| Scope | Preserve conditions, exceptions, uncertainty, version boundaries and the difference between a possible event and an experienced one. A change needs evidence of implementation. |
| Subject | The game, actor, object, character and recipient remain correctly attributed, including in comparisons. |
| Nuance | Preserve negation, polarity, quantities, units, idioms and relevant qualifications. Keep the writer's interpretation separate from verified causation. |

Report counts for each group. Equal allocation gives small sources extra
weight. The same assistant conducted the development assessment and knows
the rubric. The fresh sample tests the selected reviewer on additional
records. It cannot establish human agreement or a population error rate.

## Confirmation results

**39 of 72 observations passed every applicable check.** The other 33 were
flagged for review. A hold can concern one field in an otherwise supported
record. The [decision table](../../eval/v04/field/confirmation.tsv) retains
all 72 observation keys, sampling ranks, field decisions and English reasons.

| Group | Eligible keys | Checked | Games | Passed | Held |
| --- | ---: | ---: | ---: | ---: | ---: |
| English Steam reviews | 2,509 | 18 | 17 | 11 | 7 |
| Simplified Chinese Steam reviews | 1,994 | 18 | 16 | 11 | 7 |
| Developer changes | 1,001 | 18 | 18 | 9 | 9 |
| Public discussions | 333 | 18 | 12 | 8 | 10 |
| Total | 5,837 | 72 | 55 distinct | 39 | 33 |

The records came from 72 distinct source documents. All 18 forum selections
were from different itch.io threads. Seven came from projects with a preview
marker and eleven from projects of unverified version. One passage had
appeared in the earlier 40-passage forum diagnostic. It stayed in the sample
under the predeclared rules and received a hold. There were no substitutions.

### Reading the holds

Eight holds concerned only the topic, phase or operator. Six more concerned
mechanism specificity alone or in combination with those indexing fields.
The other 19 involved support, scope, subject or nuance. Within a record
multiple fields may fail, so the following counts overlap.

| Failed check | English | Chinese | Changes | Discussions | Total |
| --- | ---: | ---: | ---: | ---: | ---: |
| Direct support | 1 | 2 | 0 | 3 | 6 |
| Mechanism | 4 | 2 | 2 | 1 | 9 |
| Topic | 1 | 2 | 1 | 2 | 6 |
| Phase | — | — | 5 | — | 5 |
| Operator | — | — | 2 | — | 2 |
| Scope | 2 | 2 | 2 | 4 | 10 |
| Subject | 0 | 0 | 1 | 1 | 2 |
| Nuance | 2 | 1 | 0 | 3 | 6 |

Several failures matter specifically to game design. A health cap cannot
establish how much health a player actually had before an event. A report of
struggling can be compatible with enjoying a challenge. A quest selection
that accidentally skips a shop has an input trigger and a downstream
consequence in different parts of the game. A system answering design
questions should keep these distinctions visible.

### Replay and interpretation

The 2026-12-15 private preview contained 5,852 observations. Its SHA-256 was
`9169cbc32da94df8e315ec64d7dde7f872bcf8074b7c08e15983dd310902a7ee`.
The exclusion set contained every key in the first Steam diagnostic plus
`spire-r3cdb973b57dfaa-cc96174e15` and `spell-n91f3da45ba2a8e-1b2e2c2bf2`.
Fifteen of these 38 keys were present. Ranking used the full SHA-256 digest
of the seed and observation key, with ranks starting at one per group.
Replaying selection on the frozen preview reproduced all 72 keys in order.

All selected source and excerpt digests resolved. The assistant wrote a
passage-only assessment for each selection before opening any proposed
record. The second pass compared the statements and fields against those
passages. A [localized Steam title](https://store.steampowered.com/app/2118810/?l=schinese)
was checked for game identity only. The preview, source texts and initial
assessment notes stay private. The table records `ok` or `fail` per check and
`na` for fields inapplicable to the source type.

The earlier Steam diagnostic passed 7 of 12 English reviews, 5 of 12 Chinese
reviews and 6 of 12 changes. It influenced reviewer selection. The confirmation
check used different records and added forum observations. The two totals
cannot measure improvement on a common test set. Both assessments involve
one assistant, and judgments about topic fit and useful specificity remain
subjective. These counts describe a preview before any resulting holds were
applied. The published release requires its own assessment.

## Post-hoc diagnosis of the same 72 records

After recording the original decisions, the assistant revisited only those
72 observations. The [diagnosis table](../../eval/v04/field/diagnosis.tsv)
separates three questions. The original confirmation file is unchanged.

1. Does the statement alone preserve the reported actor, conditions, scope
   and uncertainty? A faithful paraphrase may preserve an unclear reference.
2. In isolation, does the statement identify a concrete behavior or decision
   a designer could investigate? This checks specificity independently of
   truth. A detailed claim can still be wrong.
3. Does the source support each attached field? Classification includes the
   topic, record type and, for changes, the phase and operator. The player
   fields are mechanism, condition, response and stance.

| Group | Checked | Statement supported | Specific enough | Both | All attachments supported |
| --- | ---: | ---: | ---: | ---: | ---: |
| English reviews | 18 | 17 | 14 | 13 | 15 |
| Chinese reviews | 18 | 15 | 16 | 13 | 14 |
| Changes | 18 | 16 | 16 | 14 | 11 |
| Discussions | 18 | 17 | 17 | 16 | 9 |
| Total | 72 | 65 | 63 | 56 | 49 |
| Original holds only | 33 | 26 | 24 | 17 | 10 |

Among the 33 holds, seven statements lost support, nine lacked usable
detail and 23 had at least one faulty attachment. These failures overlap.
**Seventeen held records had a supported, specific statement and a faulty
attachment.** Classification failed on 12 of 72 records. Among the 54
player accounts, six stances, five responses, three conditions and one
mechanism label failed. The large gap between discussion statements and
their annotations merits a separate test on fresh games. No record was
reinstated by this analysis.

### A precision strategy to test on fresh inputs

1. Extract a minimal observation with byte ranges for its actor, trigger,
   action, outcome and qualifications. Split multiple propositions for
   verification, following the atomic evaluation idea in
   [FActScore](https://aclanthology.org/2023.emnlp-main.741/). A designer
   should be able to name the in-game situation worth testing.
2. Check quantity, units, polarity and timing before model review. Route
   ambiguous claims to a source-first verifier that distinguishes a cap
   from a current value, a possible effect from an observed event, and a
   difficult situation from a negative judgment. Batch by source. Cache
   verified decisions by passage, candidate, schema, prompt and model digests.
3. Require separate support for each optional field. Leave unsupported
   fields unknown and exclude them from typed filters. A patch without a
   grounded trigger and effect cannot serve as an executable rule. Measure
   precision against coverage as the system abstains more often, borrowing
   the [selective classification](https://papers.nips.cc/paper/2017/hash/4a8423d5e91fda00bb7e46540e2b0cf1-Abstract.html)
   approach. These results confer no statistical guarantee for FunAtlas.
4. Tune on development games and freeze the thresholds before evaluating
   disjoint games and threads. Include independent bilingual assessment of
   both retained and rejected samples. Report support, specificity, field
   accuracy and retained coverage per channel with uncertainty estimates.

## Predeclared validation plan for a fresh release candidate

This third assessment was registered on 2026-12-15 before the assistant
received the candidate. It uses a fresh selection and the same assistant
as the previous assessments. Repeated game titles remain possible.

### Sampling and exclusions

1. Record the candidate file digest, observation count and separately
   supplied reserved-key list digest before sampling. Exclude the 36
   development keys, the two original holds named above, all 72 confirmation
   keys and every reserved key. Count overlapping exclusions once.
2. Exclude earlier forum diagnostics by canonical locator and known passage
   digest. A private manifest fixed before candidate access contains 102
   locator hashes. These cover the 40 previously scored forum passages, four
   inspected Lemmy locators and 58 further possible matches to development
   excerpts in the original private capture. Ambiguous matches are excluded
   conservatively. The manifest also includes the 40 recorded passage digests.
   Locator hashes use the same `funatlas-discussion-audit-v2/` prefix as
   the collection diagnostic. Manifest SHA-256 is
   `6cefa00035b9d7b48ba4ceefc97fc3b6353f92f22809e84d95bf1130e756ed44`.
3. Use the same four groups as confirmation. Rank unique observation keys
   by ascending SHA-256 of the UTF-8 string `funatlas-v04-validation-02/`
   followed directly by the key, breaking ties by key. Take the first 24
   eligible observations per group for 96 in total. Record any shortfall.
   No selected case can be replaced after source resolution or assessment.

### Scoring before release

Verify each source and span digest and write a passage-only assessment for
every selection before viewing any candidate annotations. Use the same
all-fields rubric as confirmation. In addition, record these four outcomes
for every group and overall.

| Outcome | Pass rule |
| --- | --- |
| Statement fidelity | The statement alone preserves the supported subject, conditions, scope, quantities, uncertainty and relevant nuance. |
| Design usefulness | The statement alone identifies a concrete behavior, decision, rule or constraint worth investigating. Specificity is judged independently of truth. |
| Attachment support | Each supplied mechanism, condition, response, stance and classification is supported. Classification includes record type, topic and the applicable phase and operator. Report each field's availability separately. |
| All fields | The statement passes both standalone checks, every applicable attachment passes and no required evidence or field is missing. |

An absent optional field is inapplicable. It earns no field-level pass.
An unresolved source remains in the denominator and fails the all-fields
check. Keep the frozen decisions even after later corrections. Report
per-group counts and reasons, including unsupported fields on otherwise
useful claims. This assessment measures a selected release candidate.
The earlier tuning work and shared assistant limit its independence.

## Validation results on the frozen candidate

**56 of 96 observations passed all applicable checks.** The
[validation table](../../eval/v04/field/validation.tsv) preserves the
pre-correction decisions, individual checks and English reasons for all
40 holds and 56 passes. Every selected source, byte range and passage digest
resolved. The 96 observations covered 81 distinct games. The passage-only
judgments were completed for all four groups before revealing proposed
claims or fields.

| Source stratum | Eligible pool | Games sampled | Statement faithful | Useful alone | Both | Attachments supported | All fields |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| English Steam reviews | 4,870 | 23 | 22/24 | 18/24 | 16/24 | 22/24 | 15/24 |
| Simplified Chinese Steam reviews | 3,619 | 23 | 17/24 | 20/24 | 15/24 | 18/24 | 14/24 |
| Steam announcements | 730 | 23 | 22/24 | 24/24 | 22/24 | 16/24 | 15/24 |
| Public discussions | 170 | 17 | 18/24 | 22/24 | 16/24 | 17/24 | 12/24 |
| Total | 9,389 | 81 | 79/96 | 84/96 | 69/96 | 73/96 | 56/96 |

The review strata follow the source metadata. One Steam review labeled
English contained a Chinese passage. It retained its original sampling
stratum and was assessed in Chinese. Games can recur across strata, so the
total counts distinct games across the sample. Specificity is independent
of truth. A concrete claim can misstate its source. Among the 69 claims
that passed both standalone checks, 13 had at least one unsupported
attachment.

### Availability and attachment checks

The table shows supported fields divided by fields supplied. A dash means no
such field was assessed. An omitted optional response, condition or stance,
including an explicitly unassessed stance, is inapplicable. All supplied
fields must be supported for the attachments check to pass.

| Field | English | Chinese | Changes | Discussions | Total |
| --- | ---: | ---: | ---: | ---: | ---: |
| Mechanic | 24/24 | 22/24 | — | 22/24 | 68/72 |
| Condition | — | — | — | 2/2 | 2/2 |
| Response | 4/4 | 1/2 | — | 3/3 | 8/9 |
| Stance | 16/16 | 9/9 | — | 8/9 | 33/34 |
| Record type | 24/24 | 24/24 | 24/24 | 23/24 | 95/96 |
| Topic | 22/24 | 20/24 | 23/24 | 20/24 | 85/96 |
| Phase | — | — | 17/24 | — | 17/24 |
| Operator | — | — | 23/24 | — | 23/24 |
| Classification together | 22/24 | 20/24 | 16/24 | 20/24 | 78/96 |

Coverage matters. Only 34 of 72 player observations had an assessed
stance, nine included a response and two included a condition. The high
observed agreement for those few supplied fields cannot be extrapolated to
omitted ones. A price adjustment may be clear while the phase where the
price applies remains unknown. Similarly, cards held at defeat do not
establish what was drawn, and access to an item does not establish use.

### Verification record

The 2026-12-15 preview contained 9,451 unique observations. Of the 110
earlier keys and 30 separately reserved keys, 26 earlier keys and 19
reserved keys occurred in the preview. The exposure manifest removed 17
additional forum matches by locator. Its passage hashes removed no further
matches. Selection replay reproduced all 96 ordered keys and judgments
were kept fixed. No case was replaced. The review is a single assistant's
assessment with an equal allocation across sources. It does not establish
the error rate of the full release, human agreement or a causal effect of
the revised selection process.

| Frozen object | SHA-256 |
| --- | --- |
| Preview | `22f468eba7c5cdacfd4f06bee19de9ab9a942682792a28ec19bd01dd0be0524d` |
| Reserved key list | `2cf11d447d4eefe7d5ea63847a04f8a54886e7a9c972811ad1d3576c1dfc3702` |
| Preregistered validation section | `9d63edf76ee8a4b92a331e8f7a632aeaa0b10c62a6dafb13915ed835e94632b9` |
| Private source-only excerpts | `4fc64f2f4eac97c4c5d11c926a67e8101329783d752e41324e71f9a635ec41c0` |
| Private passage-only judgments | `5737dd022ca9a759502533cf9d51fea98572b856945bac7c994194e39f35f516` |
| Public validation table | `168608bcaa5c2d94f0f32f8aa5cbad3609fdc421aa41f3674f14c692ea082fad` |

## Preregistered assessment after the admission check

Registered on 2026-12-15 after validation-02 and before receiving any
candidate produced by the additional admission check. The same assistant
will assess a fresh set of observations. The preceding aggregate results
motivated a further check. Only the earlier 72-record confirmation diagnosis
is intended for development. Neither this sample nor the casual assessment
will be used for choosing a threshold or model.

### Frozen exposure exclusions

The private exposure manifest has SHA-256
`f6c6bd889cf9d1c948c6b291e3de9df1f234fed95faef34b0ab7c812a633aefe`.
It was constructed from the earlier decision keys, reserved-key list, original
forum exposure mask and prior source metadata. It contains no new candidate
records. Exclude an observation if **any** of these tests matches.

- The key or source key is among the 236 previous entries. These comprise
  the initial 36, two original holds, 72 confirmation cases, 96 validation
  cases and all 30 retired reservations. The source key is the observation
  key without the final hyphen and fragment suffix.
- The first 14 hexadecimal digits of its source SHA-256 match one of 336
  frozen source prefixes, or the first ten digits of the excerpt SHA-256
  match one of 274 frozen passage prefixes. Original source aliases are
  resolved from the studio and depth batch metadata. Ambiguous digest-prefix
  matches are excluded conservatively.
- A discussion matches one of 148 hashed prior locators or 144 hashed prior
  threads. Hash canonical post URLs with the previous
  `funatlas-discussion-audit-v2/` prefix. Hash the site name and portable
  thread identifier joined by a slash with the `funatlas-v04-thread/`
  prefix. This also excludes unseen messages from exposed threads.

Count each excluded observation once. Game titles may recur. The exclusion
is at the level of identified source material and prior exposure, with no
claim of disjoint games or independent human judgment.

### Fixed sampling and reporting

1. Lock the supplied post-admission deckbuilder preview by file SHA-256 and
   count before selecting. Record any additional reservation-list digest
   and exclude those keys. Use the same four Steam review, announcement and
   public discussion strata as validation-02. Treat different source
   metadata for a duplicate observation key as an integrity error.
2. Within each stratum order unique keys by ascending SHA-256 of UTF-8
   `funatlas-v04-admission-validation-03/` immediately followed by the key.
   Break ties by key. In order, retain the first eligible observation from
   each distinct source digest, and for forum posts at most one per thread.
   Select up to 24 per stratum for 96 total. Report any shortfall. Do not
   replace an unresolved selection or reallocate its seat.
3. Verify each full source digest, excerpt range and excerpt digest. Finish
   all passage-only judgments before viewing any proposed claims or attached
   fields. No surrounding text or headline can establish missing support.
   Retain unresolved selections as failures in the fixed denominator.
4. Apply the [same scoring criteria](#scoring-before-release) for statement
   fidelity, concrete usefulness, attachment support and all-fields success.
   Report the joint fidelity and usefulness count as well. A supplied field
   must pass even when the rest of the record is correct. An absent optional
   field or explicitly unassessed stance earns no field-level pass. Report
   field availability, including any records with no assessable attachments.
   A missing required field fails the all-fields check.
5. Publish de-identified decisions in
   `eval/v04/field/admission-validation.tsv` with strata, ranks, pool sizes,
   seed, individual grades and English reasons. Preserve the decisions even
   if questionable observations are later withheld. Report per-group counts
   before and after exclusions, distinct titles and sources, all four axes
   and limitations. Changes in which records survive admission prevent a
   direct estimate of improvement on matched cases.

## Post-admission results

**62 of 96 cases passed all checks.** The
[admission validation table](../../eval/v04/field/admission-validation.tsv)
records the 34 holds and 62 passes on the candidate as received. Of 72
statements that were both faithful and useful on their own, ten still
failed at least one attached-field check. The table retains the decisions
even if the release removes individual records.

### Sample integrity

The candidate contained 11,791 unique deckbuilder observations, including
135 accepted discussion observations. The private discussion capture used
to resolve the excerpts contained 1,213 posts. These are distinct stages
of the process. No reservations were added to the registered prior mask.

| Stratum | Before | Excluded | Eligible | Selected | Games | Distinct sources |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| English Steam reviews | 5,985 | 23 | 5,962 | 24 | 23 | 24 |
| Simplified Chinese Steam reviews | 4,609 | 20 | 4,589 | 24 | 24 | 24 |
| Steam announcements | 1,062 | 20 | 1,042 | 24 | 23 | 24 |
| Public discussions | 135 | 33 | 102 | 24 | 19 | 24 |
| Total | 11,791 | 96 | 11,695 | 96 | 86 | 96 |

The exclusion count uses the first matching rule per observation. There were
76 previously reserved or assessed keys, one further source-key match, 13
further matches on source digest prefixes and six further thread matches.
No additional passage-prefix or post-locator match remained. The first 24
eligible entries in each seeded ordering had unique sources. All selected
discussions came from distinct threads. No case was unresolved or replaced.

The assistant verified all 96 source and excerpt digests and completed all
passage-only judgments before seeing any proposed claims or annotations.
A second local reconstruction checked the frozen candidate, excluded
material and ordered selections against the private record. The 86 distinct
games are counted across all groups.

### Four assessment axes

| Stratum | Faithful | Useful | Both | Attachments supported | All fields |
| --- | ---: | ---: | ---: | ---: | ---: |
| English Steam reviews | 24/24 | 19/24 | 19/24 | 18/24 | 15/24 |
| Simplified Chinese Steam reviews | 16/24 | 22/24 | 14/24 | 20/24 | 13/24 |
| Steam announcements | 22/24 | 24/24 | 22/24 | 21/24 | 19/24 |
| Public discussions | 19/24 | 22/24 | 17/24 | 22/24 | 15/24 |
| Total | 81/96 | 87/96 | 72/96 | 81/96 | 62/96 |

All cases had assessable attachments. Each entry below shows passes over
applicable cases, with a dash when no field was available. The first four
rows are components of statement fidelity. Classification covers record type,
topic, phase and operator wherever applicable.

| Check | English | Chinese | Changes | Discussions | Total |
| --- | ---: | ---: | ---: | ---: | ---: |
| Direct support | 24/24 | 22/24 | 24/24 | 24/24 | 94/96 |
| Scope | 24/24 | 19/24 | 23/24 | 21/24 | 87/96 |
| Subject | 24/24 | 22/24 | 23/24 | 23/24 | 92/96 |
| Nuance | 24/24 | 23/24 | 24/24 | 23/24 | 94/96 |
| Mechanic | 24/24 | 22/24 | — | 24/24 | 70/72 |
| Condition | 2/2 | — | — | — | 2/2 |
| Response | 9/9 | 1/1 | — | 3/3 | 13/13 |
| Stance | 12/16 | 15/16 | — | 11/12 | 38/44 |
| Record type | 24/24 | 23/24 | 24/24 | 24/24 | 95/96 |
| Topic | 22/24 | 24/24 | 24/24 | 23/24 | 93/96 |
| Phase | — | — | 21/24 | — | 21/24 |
| Operator | — | — | 24/24 | — | 24/24 |
| Classification together | 22/24 | 23/24 | 21/24 | 23/24 | 89/96 |

Scope failed in nine cases. Examples include converting a warning about
a possible collision into an actual collision, dropping the progression
boundary of an enemy-stat comparison, and describing a plan as a completed
sequence. Six of 44 supplied stances failed. Winning with one setup does
not by itself show that the writer preferred it. Only two of 72 player
observations retained a separately assessed condition. The sample offers
little evidence about condition reliability beyond those two cases.

The previous assessment covered a different collection of records. Its
56 passes and this sample's 62 cannot identify an effect of adding an
admission check. The newer pool contains additional captures, earlier
results informed the development process and source volume differs sharply
across groups. The same assistant assessed both samples. The results are
diagnostic judgments before any subsequent holds. They provide no estimate
of human agreement or representative game-level accuracy.

### Public arithmetic check

The [standard-library verifier](../../scripts/studio/community_validation.py)
needs only Python and the released TSV. Run from the repository root.

```sh
python -I -S scripts/studio/community_validation.py \
  eval/v04/field/admission-validation.tsv \
  --sha256 39486584b61eb26f242eb29c539d20072f0338d0de1860ca917ca7138f0951e8
```

It checks the file digest, ledger shape, relative seeded ordering among
published keys, rank bounds, group sizes, duplicate keys, concern flags and
field availability. It rebuilds the composite checks and decisions from
individual grades and emits a JSON summary. It also accepts the earlier
`validation.tsv`. Public data allows readers to reproduce the arithmetic.
Only the private source snapshots allow a replay of selection against
unpublished keys or an inspection of source entailment.

| Frozen object | SHA-256 |
| --- | --- |
| Post-admission preview | `08d1ccb10c51478b575f056091f24b49a7c31538876a69c673702d1e4902fd3a` |
| Preregistered admission assessment section | `ec1caf500085351b59f3e562f83b874b5008bf2f3806b467078c3de1936bd0ee` |
| Previous source exposure manifest | `f6c6bd889cf9d1c948c6b291e3de9df1f234fed95faef34b0ab7c812a633aefe` |
| Private source-only excerpts | `7fcb7464f193158beb81d4ba1b7184f2c2524f508dc5fc228429633c2e85fa27` |
| Private passage-only judgments | `a3f0a1da25f5e4c82ca389dfa29962f9134a0fff6cc8eac40548d0703c8aebc6` |
| Public admission validation table | `39486584b61eb26f242eb29c539d20072f0338d0de1860ca917ca7138f0951e8` |
